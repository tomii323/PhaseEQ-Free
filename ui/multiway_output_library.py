"""Global output library UI; legacy candidates are never written on selection."""
from copy import deepcopy
import io
import json
from pathlib import Path
import sqlite3

import pandas as pd
import streamlit as st

from ui.eq_data_grid import data_editor
from utils.ui_localization import display_text
from utils.multiway_output_channels import new_pool
from utils.multiway_output_db import active_revision, list_revisions, save_revision, select_revision
from utils.multiway_output_state import load_draft
from utils.multiway_output_labels import system_label, source_label, current_route_label, effective_source_number


def _adopt(state, record):
    state['_output_pool_draft'] = deepcopy(record.payload)
    state['_output_pool_revision'] = record.revision
    state.pop('_output_pool_projected', None)
    state.pop('_multiway_channel_file_edit', None)
    state['results_stale'] = True
    state.pop('last_conf_signature', None)


def render_output_library(path, system_path, exchange_root, *, initial=False, current_mode=None):
    state = st.session_state
    try:
        record = active_revision(path) if initial else state.pop('_output_pool_active_record_for_render', None)
        if not initial and record is None:
            record = active_revision(path)
    except (ValueError, OSError, sqlite3.Error) as exc:
        st.error(str(exc))
        return False
    load_draft(state, record)
    from ui.multiway_output_migration_notice import render_storage_notice
    if initial:
        state['_output_pool_active_record_for_render'] = record
        if state.pop('_output_storage_notice_requested', False):
            render_storage_notice()
        else:
            render_storage_notice(automatic=True)
    pool = state.setdefault('_output_pool_draft', new_pool())
    from utils.multiway_output_recovery import requires_legacy_review
    from utils.multiway_system_db import list_multiway_systems
    try:
        review_required = requires_legacy_review(pool, [item.system for item in
            list_multiway_systems(system_path, include_archived=True)])
    except (ValueError, OSError, sqlite3.Error) as exc:
        st.error(str(exc))
        return False
    state['_output_pool_legacy_review_required'] = review_required
    if initial and record is not None and not review_required:
        return True
    if review_required:
        st.warning(display_text('旧設定のEQ・入力が残っています。引き継ぎ確認が済むまで計算・入力の書き戻しを停止します。「旧設定の選択・移行一覧を開く」で採用元を選んでください。'))
    st.caption(display_text('共通出力の変更は全Systemへ反映します。未使用枠も設定を保持します。'))
    from utils.multiway_output_access import available_output_numbers, maximum_active_outputs
    available = _editable_outputs(state, current_mode)
    revision = int(state.get('_output_pool_revision', 0))
    if record is not None and record.revision != revision:
        st.warning(display_text('別の操作で共通出力が更新されています。保存前に有効設定を読み直してください。'))
    with st.expander(display_text('共通12出力・保存と移行'), expanded=record is None or review_required):
        def request_notice():
            state['_output_storage_notice_requested'] = True
        st.button(display_text('保存方法の変更について'), key='_output_storage_notice_open', on_click=request_notice)
        if maximum_active_outputs() == 4:
            st.caption(display_text('Free版は選択中の構成の出力を使用します（同時に4出力まで）。未使用の設定も内部12出力に保持します。'))
        _render_shared_sub_sources(state, pool)
        if '_output_pool_import_candidate' in state:
            st.info(display_text('再開ZIPの共通12出力は候補として保持しています。採用前に現在の設定をバックアップしてください。'))
            if st.button(display_text('再開ZIPの共通12出力を編集候補にする'), key='_output_pool_resume_candidate'):
                state['_output_pool_draft'] = state.pop('_output_pool_import_candidate')
                state.pop('_output_pool_projected', None)
                st.rerun()
        if not initial:
            rows = [dict(output=f'CH {output["number"]:02}', memo=output['independent']['memo'],
                         source=output['source'].get('name', '') or '---') for output in pool['outputs'] if output['number'] in available]
            key = f'_output_pool_summary_{revision}_{available}'

            def commit():
                edited = deepcopy(state['_output_pool_draft'])
                for row, changes in state.get(key, {}).get('edited_rows', {}).items():
                    if int(row) in range(len(available)) and 'memo' in changes and isinstance(changes['memo'], str):
                        edited['outputs'][available[int(row)] - 1]['independent']['memo'] = changes['memo']
                state['_output_pool_draft'] = edited

            data_editor(pd.DataFrame(rows), key=key, label=display_text('使用中の共通出力'), max_height=0,
                        column_config={'output': st.column_config.TextColumn(display_text('出力')),
                                       'memo': st.column_config.TextColumn(display_text('メモ（左右独立）')),
                                       'source': st.column_config.TextColumn(display_text('採用元'))},
                        disabled=['output', 'source'], on_change=commit, args=())
        col_save, col_select = st.columns(2)
        start_new = st.checkbox(display_text('旧設定を引き継がず、新規設定として開始する'),
                                key='_output_pool_start_new') if review_required else False
        if col_save.button(display_text('保存して有効にする'), key='_output_pool_save_active',
                           disabled=review_required and not start_new, width='stretch'):
            try:
                candidate = deepcopy(pool)
                if start_new:
                    candidate['legacy_review_completed'] = True
                saved = save_revision(path, candidate, expected_active=revision)
                _adopt(state, saved)
                st.rerun()
            except (OSError, ValueError, sqlite3.Error) as exc:
                st.error(str(exc))
        if col_select.button(display_text('有効設定を読み直す'), key='_output_pool_reload', disabled=record is None, width='stretch'):
            _adopt(state, record)
            st.rerun()
        records = list_revisions(path)
        if records:
            from utils.multiway_output_labels import revision_label
            labels = {record.revision: revision_label(record) for record in records}
            chosen = st.selectbox(display_text('保存済み共通出力Revision'), [r.revision for r in records],
                                  format_func=labels.__getitem__,
                                  key='_output_pool_revision_choice', index=next((i for i,r in enumerate(records) if r.revision == revision), 0))
            if st.button(display_text('選択したRevisionを有効にする'), key='_output_pool_choose'):
                try:
                    _adopt(state, select_revision(path, chosen, expected_active=revision))
                    st.rerun()
                except (OSError, ValueError, sqlite3.Error) as exc:
                    st.error(str(exc))
        from utils.multiway_output_migration import export_pool_payload, import_pool_payload
        st.download_button(display_text('共通12出力のバックアップ'),
                           json.dumps(export_pool_payload(pool, revision), ensure_ascii=False, indent=2),
                           file_name='PhaseEQ-output-pool.json', mime='application/json', key='_output_pool_download')
        uploaded = st.file_uploader(display_text('共通12出力バックアップを候補として開く'), type=['json'], key='_output_pool_upload')
        if uploaded is not None and st.button(display_text('バックアップを編集候補にする'), key='_output_pool_import_backup'):
            try:
                state['_output_pool_draft'] = import_pool_payload(json.loads(uploaded.getvalue()))
                state.pop('_output_pool_projected', None)
                st.rerun()
            except (ValueError, OSError) as exc:
                st.error(str(exc))
        if st.button(display_text('旧設定の選択・移行一覧を開く'), key='_output_pool_migration_open', width='stretch'):
            @st.dialog(display_text('旧設定から共通12出力へ移行'), width='large')
            def migration():
                _render_legacy_candidates(path, system_path, exchange_root, pool, revision, current_mode)
            migration()
    return record is not None and not review_required


def _render_shared_sub_sources(state, pool):
    settings = state.get('settings', {})
    if not settings.get('shared_sub'):
        return
    mode = settings.get('last_mode')
    number = settings.get('output_routes', {}).get(mode, {}).get('Sub:SUB')
    if not number:
        return
    output = pool['outputs'][number - 1]
    if output.get('shared_sub') is None:
        return
    labels = {'independent': display_text('従来の左右独立SUB'), 'common': display_text('従来の左右共通SUB')}
    origin = labels[output['shared_sub_origin']]
    st.caption(display_text('共通SUBは左右モードを切り替えても設定を保持します。') + f' CH {number:02} · {origin}')
    options = [kind for kind in labels if output.get(kind) is not None]
    for index, _snapshot in enumerate(output.get('shared_sub_history', [])):
        key = str(index)
        options.append(key)
        labels[key] = display_text('以前の共通SUB') + f' {index + 1}'
    chosen = st.selectbox(display_text('共通SUBの設定元を選び直す'), options,
                          format_func=labels.__getitem__, key='_output_pool_sub_source')
    if st.button(display_text('選択した設定を共通SUBへ読み込む'), key='_output_pool_sub_restore'):
        from utils.multiway_channel_ownership import restore_shared_sub
        candidate = deepcopy(pool)
        restore_shared_sub(candidate['outputs'][number - 1], chosen)
        state['_output_pool_draft'] = candidate
        state.pop('_output_pool_projected', None)
        st.rerun()


def _render_legacy_candidates(path, system_path, exchange_root, pool, revision, current_mode):
    _render_legacy_workspace_candidates(path, system_path, exchange_root, pool, revision, current_mode)
    from utils.multiway_system_db import list_multiway_systems, list_multiway_system_revisions
    from utils.multiway_output_migration import preferred_legacy_revision
    systems = list_multiway_systems(system_path, include_archived=True)
    if not systems:
        return
    by_id = {item.system.id: item for item in systems}
    identities = {(item.system.id, item.system.revision): dict(name=item.system.name, mode=item.system.mode) for item in systems}
    for identifier in {output['source'].get('system_id') for output in pool['outputs']} - {None}:
        for saved in list_multiway_system_revisions(system_path, identifier):
            identities.setdefault((identifier, saved.revision_number),
                                  dict(name=by_id[identifier].system.name if identifier in by_id else display_text('旧System'),
                                       mode=saved.snapshot['mode']))
    current_mode = current_mode or st.session_state.get('settings', {}).get('last_mode', '---')
    from utils.multiway_output_presets import preset_routes, topology_specs
    from utils.multiway_output_access import available_output_numbers
    routes = preset_routes(current_mode, topology_specs(current_mode, shared_sub=bool(st.session_state.get('settings', {}).get('shared_sub', False))), available_output_numbers())
    common = st.session_state.get('_output_pool_link_mode', st.session_state.get('settings', {}).get('output_link_mode')) == 'common'
    st.caption(display_text('現在の構成') + f'：{current_mode}')
    st.caption(display_text('採用元は旧登録の保存時の構成です。現在の構成への切替操作とは異なります。'))
    st.caption(display_text('現在の設定元は採用時の出典です。以後の編集内容は共通出力Revisionに保存します。'))
    selected_key = '_output_legacy_system'
    preferred = pool.get('last_import_source', {}).get('system_id') or st.session_state.get('composite_studio_library_selection') or st.session_state.get('composite_studio_current_system_id')
    if selected_key not in st.session_state and preferred in by_id:
        st.session_state[selected_key] = preferred
    selected = st.selectbox(display_text('従来設定の採用元System'), [None, *by_id], key=selected_key,
                            format_func=lambda value: display_text('選択してください') if value is None else
                            system_label(by_id[value].system))
    if selected is None:
        return
    system = by_id[selected].system
    old_revisions = list_multiway_system_revisions(system_path, system.id)
    snapshots = {r.revision_number: r.snapshot for r in old_revisions}
    revisions = sorted({system.revision, *snapshots}, reverse=True)
    preferred_revision = preferred_legacy_revision(pool, system.id, revisions)
    chosen = st.selectbox(display_text('採用元Revision'), revisions, index=revisions.index(preferred_revision),
                          key=f'_output_legacy_revision_{system.id}')
    historical = chosen != system.revision
    if chosen != system.revision:
        from dataclasses import replace
        from utils.multiway_system_db import MultiwayChannelReference
        snapshot = snapshots[chosen]
        system = replace(system, mode=snapshot['mode'], settings=snapshot['settings'],
                         sample_rate_hz=snapshot['sample_rate_hz'], revision=chosen,
                         channels=tuple(MultiwayChannelReference(**item) for item in snapshot['channels']))
    st.caption(display_text('選択中の採用元') + '：' + system_label(system))
    from utils.multiway_output_presets import migration_selections
    try:
        selections = migration_selections(system, routes)
    except ValueError:
        st.error(display_text('採用元の帯域役割が重複しているため、自動割当を停止しました。採用元のチャンネル構成を確認してください。'))
        return
    selection_by_number = {number: channel for number, channel, _source in selections}
    available = _editable_outputs(st.session_state, current_mode)
    st.caption(display_text('現在の編集内容を復帰用Revisionへ退避し、内部12出力すべてを初期化してから、採用元の帯域役割と左右を照合して取り込みます。読込に失敗した場合は現在の有効設定を保持します。'))
    rows = [dict(output=f'CH {i:02}', current=current_route_label(i, current_mode, routes),
                 adopted=source_label(pool['outputs'][effective_source_number(i, routes, common) - 1]['source'], identities),
                 source=(f'{system.mode} / {selection_by_number[i].group} {selection_by_number[i].band} · {selection_by_number[i].name}'
                         if i in selection_by_number else display_text('初期化（採用元なし）'))) for i in available]
    data_editor(pd.DataFrame(rows), key=f'_output_import_preview_{system.id}_{chosen}_{current_mode}_{available}',
                label=display_text('従来設定の取込み先'), max_height=0,
                column_config={'output': st.column_config.TextColumn(display_text('出力')),
                               'current': st.column_config.TextColumn(display_text('現在の割当')),
                               'adopted': st.column_config.TextColumn(display_text('現在の設定元')),
                               'source': st.column_config.TextColumn(display_text('自動割当の取込み元'))},
                column_widths={'output':80, 'current':200, 'adopted':340, 'source':290},
                disabled=True, on_change=lambda: None, args=())
    if selections:
        st.caption(' / '.join(f'CH {number:02} ← {channel.name} · {channel.gain_db:g} dB · {channel.delay_samples:g} samples' for number,channel,_ in selections))
    if st.button(display_text('選択内容を保存して有効にする'), key='_output_import_apply', disabled=not selections):
        try:
            from utils.multiway_output_recovery import attach_legacy_processing
            candidate = attach_legacy_processing(pool, selections, exchange_root,
                Path(system_path).parent.parent / 'composite_engine/multiway_studio/uploaded_eq',
                historical=historical, clear_existing=True,
                shared_sub_outputs=[number for key, number in routes.items() if key == 'Sub:SUB'
                                    and number in selection_by_number])
            saved = save_revision(path, candidate, expected_active=revision,
                                  source=dict(system_id=system.id, revision=chosen), backup_payload=pool)
            _adopt(st.session_state, saved)
            st.rerun()
        except (OSError, ValueError, sqlite3.Error) as exc:
            st.error(str(exc))


def _render_legacy_workspace_candidates(path, system_path, exchange_root, pool, revision, current_mode):
    from utils.multiway_legacy_workspace import legacy_workspace_sources, recover_legacy_workspace, channel_settings_system
    from utils.multiway_output_presets import preset_routes, topology_specs
    from utils.multiway_output_access import available_output_numbers
    measurement_db = Path(system_path).parent / 'speaker_measurements.sqlite3'
    sources, errors = legacy_workspace_sources(exchange_root, measurement_db=measurement_db)
    for error in errors:
        st.warning(error)
    if not sources:
        return
    st.markdown('#### ' + display_text('System登録前の旧モノラル'))
    selected = st.selectbox(display_text('旧モノラルの作業ZIP採用元'), [None, *range(len(sources))],
        key='_output_legacy_workspace', format_func=lambda index: display_text('選択してください') if index is None else
        f"{sources[index]['system'].mode} · {sources[index]['system'].name} · {sources[index]['system'].sample_rate_hz:,} Hz")
    if selected is None:
        return
    source = sources[selected]
    for item in source['system'].settings['speaker_input_assignments'].values():
        for note in item.get('recovery_notes', []):
            st.warning(note)
    mode = current_mode or st.session_state.get('settings', {}).get('last_mode', '2Way')
    routes = preset_routes(mode, topology_specs(mode,
        shared_sub=bool(st.session_state.get('settings', {}).get('shared_sub', False))), available_output_numbers())
    st.caption(display_text('同じ構成・周波数・チャンネルIDの公開済み作業ZIPを使用します。各チャンネルの最新公開時点のEQと原入力を復帰します。'))
    st.caption(display_text('EQ・原入力は作業ZIPから、音量・ディレー・極性・タップ数は選択した旧Systemから復帰します。採用前の現在設定は復帰用Revisionに退避します。'))
    from utils.multiway_system_db import list_multiway_systems
    settings = st.session_state.get('settings', {})
    fs = int(settings.get(mode, {}).get('fs', 48000))
    controls = {}
    for record in list_multiway_systems(system_path, include_archived=True):
        try:
            channel_settings_system(source, record.system, fs)
        except ValueError:
            continue
        controls[record.system.id] = record.system
    chosen = st.selectbox(display_text('音量・ディレー等の採用元System'), [None, *controls],
        key=f'_output_legacy_controls_{source["signature"]}', format_func=lambda value:
        display_text('選択してください') if value is None else system_label(controls[value]))
    if chosen is None:
        st.caption(display_text('音量・ディレーの保存値を確認できる旧Systemを選んでください。未選択では復帰しません。'))
        return
    control_system = controls[chosen]
    st.caption(' / '.join(f'{channel.band}: {channel.gain_db:g} dB · {channel.delay_samples:g} samples'
                         for channel in control_system.channels if channel.group == 'Main'))
    from utils.multiway_output_presets import migration_selections
    selections = migration_selections(source['system'], routes)
    st.caption(' / '.join(f'CH {number:02} ← {channel.band}' for number, channel, _system in selections))
    for channel, date in zip(source['system'].channels, source['dates']):
        st.caption(f'{channel.band} · {date}')
    if st.button(display_text('旧モノラルのEQ・入力を復帰して保存'), key='_output_legacy_workspace_apply'):
        try:
            candidate = recover_legacy_workspace(pool, exchange_root, source, routes,
                shared_sub_outputs=[number for key, number in routes.items() if key == 'Sub:SUB'],
                channel_settings_source=_current_legacy_controls(system_path, control_system), sample_rate_hz=fs,
                measurement_db=measurement_db,
                asset_directory=Path(system_path).parent.parent / 'composite_engine/multiway_studio/uploaded_eq')
            saved = save_revision(path, candidate, expected_active=revision,
                source=dict(system_id=source['system'].id, revision=1), backup_payload=pool)
            _adopt(st.session_state, saved)
            st.rerun()
        except (OSError, ValueError, sqlite3.Error) as exc:
            st.error(str(exc))


def _current_legacy_controls(path, selected):
    from utils.multiway_system_db import get_multiway_system
    current = get_multiway_system(path, selected.id)
    if current is None or current.system != selected:
        raise ValueError('音量・ディレーの採用元が変更されています。選び直してください。')
    return current.system


def _editable_outputs(state, mode):
    from utils.multiway_output_access import available_output_numbers, maximum_active_outputs, require_available_outputs
    from utils.multiway_output_presets import preset_routes, topology_specs
    mode = mode or state.get('settings', {}).get('last_mode', '2Way')
    shared = bool(state.get('settings', {}).get('shared_sub', False))
    numbers = tuple(sorted(preset_routes(mode, topology_specs(mode, shared_sub=shared), available_output_numbers()).values()))
    require_available_outputs(numbers)
    return numbers
