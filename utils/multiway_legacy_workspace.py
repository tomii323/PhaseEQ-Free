"""Recover pre-System-ID editing sources using their saved Exchange roster."""
from datetime import datetime
import hashlib
import io
import json
import sqlite3
from pathlib import Path

import numpy as np

from utils.composite_exchange import (
    _multiway_workspace_path, assignment_working_session_path,
    read_assignment_status, read_composite_assignment,
)
from utils.export_bundle import config_payload_from_project_zip
from utils.multiway_system_db import MultiwaySystem, MultiwayChannelReference


def _signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _editing_payload(data):
    from utils.design_history import validate_settings_restore
    payload = config_payload_from_project_zip(io.BytesIO(data))
    # This compatibility flag has a documented False default for absent fields.
    # All other missing/unknown DSP fields still pass the strict restore gate.
    payload['config'].setdefault('legacy_input_shaping_order', False)
    validate_settings_restore(payload)
    return payload


def _source(root, workspace, measurement_db=None):
    """Require an unambiguous mono roster and a complete published set at one Fs."""
    from crossover_engine.bank import MODE_BANDS
    if workspace.get('format') != 'phaseeq-multiway-workspace' or workspace.get('format_version') != 1 or workspace.get('system_id') != '':
        raise ValueError('System ID導入前の保存構成ではありません。')
    fs = workspace['sample_rate_hz']
    rows = workspace['channels']
    ids = [row['channel_id'] for row in rows]
    if len(set(ids)) != len(ids) or set(ids) != set(workspace['channel_ids']) or any(row['group'] != 'Main' for row in rows):
        raise ValueError('旧モノラルのチャンネル構成を照合できません。')
    modes = [mode for mode, bands in MODE_BANDS.items()
             if len(rows) == len(bands) and {row['way'] for row in rows} == set(bands)]
    if len(modes) != 1:
        raise ValueError('旧モノラルの帯域役割を一意に識別できません。')
    mode = modes[0]
    published = {identifier: [] for identifier in ids}
    for path in (Path(root) / 'assignments').glob('*/assignment.json'):
        header = json.loads(path.read_text(encoding='utf-8'))
        if header.get('channel_id') not in published or header.get('system_id', (header.get('system') or {}).get('system_id', '')) != '':
            continue
        assignment = read_composite_assignment(root, path.parent.name)
        if assignment is None or assignment.channel_id not in published:
            continue
        row = next(row for row in rows if row['channel_id'] == assignment.channel_id)
        if (assignment.system_id, assignment.sample_rate_hz, assignment.multiway_mode, assignment.group, assignment.way) != ('', fs, mode, 'Main', row['way']):
            continue
        status = read_assignment_status(root, assignment.assignment_id)
        if (status is None or status.state not in {'Ready', 'Editing'} or not status.published_at
                or (status.assignment_id, status.channel_id) != (assignment.assignment_id, assignment.channel_id)):
            continue
        session = assignment_working_session_path(root, assignment.assignment_id)
        if session is not None:
            published[assignment.channel_id].append((datetime.fromisoformat(status.published_at.replace('Z', '+00:00')), assignment, session))
    channels, sessions, inputs, dates, publications = [], {}, {}, [], {}
    for row in rows:
        if not published[row['channel_id']]:
            raise ValueError('旧構成と同じ周波数の公開済み作業ZIPが不足しています。')
        options = sorted(published[row['channel_id']], key=lambda item: item[0], reverse=True)
        if len(options) > 1 and options[0][0] == options[1][0]:
            raise ValueError('旧作業ZIPの保存日時が重複しています。採用元を照合できません。')
        date, assignment, session = options[0]
        data = session.read_bytes()
        payload = _editing_payload(data)
        if payload['config']['sample_rate'] != fs:
            raise ValueError('旧作業ZIPと保存構成の周波数が一致しません。')
        raw = payload.get('io', {}).get('speaker_response_raw')
        if not isinstance(raw, dict):
            raise ValueError('旧作業ZIPに原入力応答がありません。')
        from utils.settings_io import speaker_response_from_payload
        if speaker_response_from_payload(raw) is None:
            raise ValueError('旧作業ZIPの原入力応答を読み込めません。')
        columns = [np.asarray(raw[key], dtype=float) for key in ('frequency', 'gain_db')]
        if raw.get('phase_deg') is not None:
            columns.append(np.asarray(raw['phase_deg'], dtype=float))
        if (any(values.ndim != 1 or not len(values) or not np.all(np.isfinite(values)) for values in columns)
                or len({len(values) for values in columns}) != 1
                or np.any(columns[0] < 0) or np.any(np.diff(columns[0]) <= 0)):
            raise ValueError('旧作業ZIPの原入力応答の配列が不正です。')
        from utils.measurement_handoff import legacy_measurement_input
        input_item = legacy_measurement_input(payload, row, assignment.assignment_id,
            date.isoformat(), measurement_db=measurement_db)
        inputs[row['channel_id']] = input_item
        channels.append(MultiwayChannelReference(row['channel_id'], row['name'], row['way'], 'Main', band=row['way']))
        sessions[row['channel_id']] = data
        publications[row['channel_id']] = [assignment.assignment_id, date.isoformat()]
        dates.append(date.isoformat())
    system = MultiwaySystem(id='legacy-exchange-' + _signature(workspace),
        name=workspace.get('system_name') or '旧モノラル', mode=mode, sample_rate_hz=fs,
        settings={'speaker_input_assignments': inputs}, channels=tuple(channels))
    system.validate()
    return dict(system=system, sessions=sessions, workspace=workspace, dates=dates,
                signature=_signature([workspace, publications,
                    {key: hashlib.sha256(data).hexdigest() for key, data in sessions.items()}, inputs]))


def legacy_workspace_sources(root, *, measurement_db=None):
    """Read only; report invalid saved sources rather than importing partial data."""
    sources, errors = [], []
    for path in sorted((Path(root) / 'multiway_workspaces').glob('*.json')):
        try:
            workspace = json.loads(path.read_text(encoding='utf-8'))
            if workspace.get('system_id') != '':
                continue
            if path != _multiway_workspace_path(root, '', workspace['sample_rate_hz']):
                raise ValueError('旧構成の保存先と識別情報が一致しません。')
            sources.append(_source(root, workspace, measurement_db))
        except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
            errors.append(str(exc))
    return sources, errors


def channel_settings_system(source, controls, sample_rate_hz):
    """Join two explicitly selected owners by mono band, never by display name."""
    from dataclasses import replace
    if controls is None:
        raise ValueError('音量・ディレー等の採用元Systemを選んでください。既定値では補完しません。')
    controls.validate()
    system = source['system']
    if controls.mode != system.mode or controls.sample_rate_hz != sample_rate_hz:
        raise ValueError('音量・ディレーの採用元と現在の構成・周波数が一致しません。')
    bands = {channel.band for channel in system.channels}
    channels = [channel for channel in controls.channels if channel.band in bands]
    if (len(channels) != len(bands) or {channel.band for channel in channels} != bands
            or any(channel.group != 'Main' for channel in channels)):
        raise ValueError('音量・ディレーの採用元を旧モノラルの帯域役割と照合できません。')
    by_band = {channel.band: channel for channel in channels}
    restored = tuple(replace(by_band[channel.band], channel_id=channel.channel_id,
        name=channel.name, way=channel.way, group=channel.group, latest_assignment_id='')
        for channel in system.channels)
    settings = dict(system.settings)
    from copy import deepcopy
    conf = controls.settings.get(system.mode, {})
    settings[system.mode] = deepcopy({key: conf.get(key, {}) for key in ('crop_lens', 'eq_files')})
    return replace(system, channels=restored, settings=settings)


def recover_legacy_workspace(pool, root, source, routes, *, shared_sub_outputs=(),
                             channel_settings_source=None, sample_rate_hz=None, measurement_db=None, asset_directory=None):
    """Recheck the selected source before using the existing atomic save boundary."""
    from utils.multiway_output_recovery import cleared_legacy_candidate
    from utils.multiway_output_migration import import_channels, attach_legacy_assets
    from utils.multiway_output_presets import migration_selections
    from utils.multiway_channel_ownership import adopt_imported_shared_sub
    from utils.multiway_output_channels import validate_pool
    fresh, _errors = legacy_workspace_sources(root, measurement_db=measurement_db)
    matched = [item for item in fresh if item['signature'] == source['signature']]
    if len(matched) != 1:
        raise ValueError('旧保存データが変更されています。採用元を選び直してください。')
    source = matched[0]
    system = channel_settings_system(source, channel_settings_source, sample_rate_hz)
    selections = migration_selections(system, routes)
    candidate = import_channels(cleared_legacy_candidate(pool), selections)
    for number, channel, _system in selections:
        if any(system.settings[system.mode]['eq_files'].get(channel.band, ())):
            if asset_directory is None:
                raise ValueError('添付FIRの保存先を確認できません。旧設定は変更しません。')
            attach_legacy_assets(candidate['outputs'][number - 1], system, channel, asset_directory)
        candidate['outputs'][number - 1]['phaseeq'] = _editing_payload(source['sessions'][channel.channel_id])
        candidate['outputs'][number - 1]['source']['channel_settings_source'] = dict(
            system_id=channel_settings_source.id, system_name=channel_settings_source.name,
            revision=channel_settings_source.revision, sample_rate_hz=channel_settings_source.sample_rate_hz,
            channel_id=next(item.channel_id for item in channel_settings_source.channels if item.band == channel.band))
    selected = {number: channel for number, channel, _ in selections}
    for number in shared_sub_outputs:
        if number not in selected or selected[number].band != 'SUB':
            raise ValueError('共通SUBの復帰先が一致しません。')
        adopt_imported_shared_sub(candidate['outputs'][number - 1], pool['outputs'][number - 1])
    validate_pool(candidate)
    candidate['legacy_review_completed'] = True
    return candidate
