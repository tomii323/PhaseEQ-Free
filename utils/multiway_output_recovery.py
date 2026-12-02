"""Non-destructive boundary between legacy sources and fixed-output projection."""
from copy import deepcopy

from utils.exchange_io import locked_exchange
from utils.multiway_measurements import read_measurement_inputs, restore_measurement_inputs


def cleared_legacy_candidate(pool):
    """Reset all 12 editing owners, retaining stable output identities."""
    from datetime import datetime, timezone
    import uuid
    from utils.multiway_output_channels import new_pool, validate_pool
    validate_pool(pool)
    candidate = new_pool()
    for output, previous in zip(candidate['outputs'], pool['outputs']):
        output['output_id'] = previous['output_id']
        output['measurements'] = dict(state='empty', request_id=uuid.uuid4().hex,
            name='未設定（Unity）', measurement_id='', response=None,
            updated_at=datetime.now(timezone.utc).isoformat())
    return candidate


@locked_exchange
def restore_output_measurements(root, workspace, updates, *, known_channel_ids):
    """Patch registered outputs only; absence never means release all inputs."""
    if not updates:
        return
    channels = deepcopy(read_measurement_inputs(root, workspace))
    channels.update(deepcopy(updates))
    restore_measurement_inputs(root, workspace, channels, known_channel_ids=known_channel_ids)


def requires_legacy_review(pool, systems):
    """A blank revision is insufficient evidence of completed legacy adoption."""
    if pool.get('legacy_review_completed'):
        return False
    for output in pool['outputs']:
        for source in (output, output.get('common_processing'), output.get('shared_sub_processing')):
            if source and (source.get('phaseeq') is not None or any(source.get('assets', {}).values())):
                return False
        if output.get('source') or output.get('measurements') is not None:
            return False
    return any('output_pool_reference' not in system.settings and (
        any(channel.latest_assignment_id or channel.speaker_package_id for channel in system.channels)
        or bool(system.settings.get('speaker_input_assignments'))
        or any(system.settings.get(system.mode, {}).get('eq_files', {}).values())
    ) for system in systems)


def legacy_measurements(root, system, *, historical=False):
    """Use an exact saved snapshot/roster; never guess by name or file mtime."""
    from utils.multiway_measurements import _validate_channels
    if 'speaker_input_assignments' in system.settings:
        channels = deepcopy(system.settings['speaker_input_assignments'])
    elif historical:
        raise ValueError('旧Revisionの測定入力を保存時点と照合できません。保存時点の作業ZIPを確認してください。')
    else:
        channels = read_measurement_inputs(root, dict(system_id=system.id,
            sample_rate_hz=system.sample_rate_hz,
            channel_ids=[channel.channel_id for channel in system.channels]))
    _validate_channels(channels)
    if set(channels) - {channel.channel_id for channel in system.channels}:
        raise ValueError('採用元の測定入力とチャンネル構成が一致しません。')
    return channels


def attach_legacy_processing(pool, selections, root, asset_directory, *, historical=False,
                             shared_sub_outputs=(), clear_existing=False):
    """Validate every chosen source before returning a complete editing candidate."""
    from utils.composite_exchange import assignment_working_session_path, read_composite_assignment
    from utils.multiway_output_migration import import_channels, attach_legacy_assets, attach_working_session
    selections = list(selections)
    shared_sub_outputs = set(shared_sub_outputs)
    selected = {number: channel for number, channel, _system in selections}
    if any(number not in selected or selected[number].band != 'SUB' for number in shared_sub_outputs):
        raise ValueError('Shared SUB adoption requires a selected SUB output')
    baseline = cleared_legacy_candidate(pool) if clear_existing else pool
    cleared_inputs = {output['number']: deepcopy(output.get('measurements')) for output in baseline['outputs']}
    candidate = import_channels(baseline, selections)
    snapshots = {}
    for number, channel, system in selections:
        identity = (system.id, system.revision)
        if identity not in snapshots:
            snapshots[identity] = legacy_measurements(root, system, historical=historical)
        output = candidate['outputs'][number - 1]
        output['measurements'] = deepcopy(snapshots[identity].get(channel.channel_id))
        if clear_existing and output['measurements'] is None:
            output['measurements'] = cleared_inputs[number]
        attach_legacy_assets(output, system, channel, asset_directory)
        if not channel.latest_assignment_id:
            continue
        if historical:
            raise ValueError('旧RevisionのEQ編集元を保存時点と照合できません。保存時点の作業ZIPを確認してください。')
        assignment = read_composite_assignment(root, channel.latest_assignment_id)
        if assignment is None or (assignment.channel_id, assignment.system_id, assignment.sample_rate_hz,
                                  assignment.multiway_mode, assignment.way, assignment.group) != (
                channel.channel_id, system.id, system.sample_rate_hz, system.mode, channel.way, channel.group):
            raise ValueError('採用元のEQとSystem・チャンネル・構成が一致しません。旧設定を選び直してください。')
        previous = assignment_working_session_path(root, channel.latest_assignment_id)
        if previous is None:
            raise ValueError('採用元のEQ編集データが見つかりません。保存時点の作業ZIPを確認してください。')
        attach_working_session(output, previous.read_bytes())
    from utils.multiway_channel_ownership import adopt_imported_shared_sub
    for number in shared_sub_outputs:
        adopt_imported_shared_sub(candidate['outputs'][number - 1], pool['outputs'][number - 1])
    from utils.multiway_output_channels import validate_pool
    validate_pool(candidate)
    candidate['legacy_review_completed'] = True
    return candidate
