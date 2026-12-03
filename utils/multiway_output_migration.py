"""Non-destructive import of chosen legacy channels into fixed outputs."""
from copy import deepcopy
import base64
import io
from pathlib import Path

from utils.multiway_output_channels import validate_pool, PARAMETERS


def preferred_legacy_revision(pool, system_id, revisions):
    """Prefer the adopted source revision when it is still available."""
    source = pool.get('last_import_source', {})
    previous = source.get('revision') if source.get('system_id') == system_id else None
    return previous if previous in revisions else revisions[0]


def encode_asset(name, data):
    return dict(name=Path(str(name)).name, data=base64.b64encode(bytes(data)).decode('ascii'))


def decode_asset(asset):
    return str(asset['name']), base64.b64decode(asset['data'], validate=True)


def import_channels(pool, selections):
    """Selections are explicit (number, channel, system); absence means keep."""
    from utils.multiway_output_access import require_available_outputs
    from utils.multiway_output_alignment import legacy_sections
    selections = list(selections)
    require_available_outputs(number for number, _channel, _system in selections)
    result = deepcopy(pool)
    seen = set()
    for number, channel, system in selections:
        from crossover_engine.bank import MODE_BANDS
        if channel.band not in MODE_BANDS[system.mode]:
            raise ValueError('Retired additional inputs cannot be imported as generated outputs')
        if isinstance(number, bool) or not isinstance(number, int) or not 1 <= number <= 12 or number in seen:
            raise ValueError('Import output must be unique and between 1 and 12')
        seen.add(number)
        output = result['outputs'][number - 1]
        output.pop('common_processing', None)
        settings = dict(PARAMETERS, enabled=channel.enabled, gain=channel.gain_db,
                        polarity='Normal (+)' if channel.polarity == 1 else 'Invert (-)',
                        delay=channel.delay_samples, dc_gain_normalize=channel.dc_gain_normalize,
                        auto_alignment_allpass=legacy_sections(channel.auto_alignment_allpass, system.sample_rate_hz),
                        auto_alignment_delay=channel.auto_alignment_delay_samples,
                        auto_alignment_measurement_delay_samples=channel.auto_alignment_measurement_delay_samples,
                        taps=int(system.settings.get(system.mode, {}).get('crop_lens', {}).get(channel.band, 0)),
                        memo=channel.name)
        output.update(independent=settings, common=None, phaseeq=None, assets={},
                      source=dict(system_id=system.id, revision=system.revision,
                                  mode=system.mode, system_name=system.name,
                                  channel_id=channel.channel_id, name=channel.name,
                                  band=channel.band, group=channel.group, sample_rate_hz=system.sample_rate_hz,
                                  speaker_package_id=channel.speaker_package_id),
                      measurements=deepcopy(system.settings.get('speaker_input_assignments', {}).get(channel.channel_id)))
        result['last_import_source'] = dict(system_id=system.id, revision=system.revision)
    validate_pool(result)
    return result


def attach_working_session(output, session_bytes):
    """Store editable source, never re-use the old Assignment ownership."""
    from utils.export_bundle import config_payload_from_project_zip
    from utils.design_history import validate_settings_restore
    payload = config_payload_from_project_zip(io.BytesIO(session_bytes))
    validate_settings_restore(payload)
    output['phaseeq'] = payload


def export_pool_payload(pool, revision):
    validate_pool(pool)
    return dict(format='phaseeq-output-pool-backup', version=1, revision=revision, pool=deepcopy(pool))


def attach_legacy_assets(output, system, channel, directory):
    """Copy declared file bytes; missing declared assets block adoption."""
    assets = []
    for index, name in enumerate(system.settings.get(system.mode, {}).get('eq_files', {}).get(channel.band, ())):
        if not name:
            continue
        basename = Path(str(name)).name
        if basename != name:
            raise ValueError('Invalid legacy EQ file name')
        path = Path(directory) / f'{channel.band}_eq{index + 1}_{basename}'
        if not path.is_file():
            raise ValueError(f'Legacy EQ asset is missing: {basename}')
        data = path.read_bytes()
        legacy_fir_coefficients(basename, data)
        assets.append(encode_asset(basename, data))
    output['assets']['legacy_firs'] = assets


def import_pool_payload(payload):
    if not isinstance(payload, dict) or payload.get('format') != 'phaseeq-output-pool-backup' or type(payload.get('version')) is not int or payload.get('version') != 1:
        raise ValueError('Unsupported output pool backup')
    if 'pool' not in payload:
        raise ValueError('Output pool backup is incomplete')
    return deepcopy(validate_pool(payload['pool']))


def legacy_fir_coefficients(name, data):
    """Retain the legacy TXT/CSV/BIN/WAV parser for both adoption and DSP."""
    from composite_engine.multiway_studio.utils.io import load_fir_file
    upload = io.BytesIO(data)
    upload.name = name
    return load_fir_file(upload)
