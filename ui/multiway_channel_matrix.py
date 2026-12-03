"""Owner-bound matrix editor reusing the EQ keyboard grid."""
from hashlib import sha256
from copy import deepcopy
from dataclasses import replace
import json

import pandas as pd
import streamlit as st

from composite_engine.multiway_studio.processing.channel_matrix import cell_value, project_matrix, shared_cell_groups, validated_updates, validate_channel_identities
from composite_engine.multiway_studio.processing.crossover_controls import (
    method_state_key, target_state_key, acoustic_target_allowed,
)
from crossover_engine.reset import boundary_frequency_keys
from utils.display_rounding import FREQUENCY_DISPLAY_DIGITS, format_frequency
from composite_engine.multiway_studio.processing.channel_adjustments import (
    commit_structural_channels, structural_enabled, structural_state_key, overlap_state_key,
    boundary_shape_keys,
)
from composite_engine.distance_timing import NOMINAL_SOUND_SPEED_M_S
from ui.eq_data_grid import data_editor
from utils.band_split_capability import studio_method_options
from utils.ui_localization import display_text
from utils.ui_index import register_ui_entry
from utils.ui_semantic_colors import channel_matrix_group_colors


LABELS = {
    'memo': 'メモ',
    'name': 'チャンネル名', 'group': 'Compositeグループ', 'dc_gain_normalize': 'FIR DCゲイン正規化',
    'enabled': '有効', 'gain': 'ゲイン (dB)', 'polarity': '極性反転',
    'delay': 'ディレー\n(samples)',
    'hp_frequency': 'HP境界 (Hz)', 'hp_method': 'HP方式',
    'hp_target': 'HP音響目標',
    'lp_frequency': 'LP境界 (Hz)', 'lp_method': 'LP方式',
    'lp_target': 'LP音響目標',
    'delay_ms': 'ディレー (ms)', 'delay_cm': '距離換算 (cm)',
    'lr2_polarity': 'LR2極性保証',
    'hp_overlap': 'FIR HP重ね合せ (oct)', 'lp_overlap': 'FIR LP重ね合せ (oct)',
    'taps': '割当タップ数', 'ap_enabled': 'AP位相整合',
    'ap_low': '下側AP (Hz)', 'ap_high': '上側AP (Hz)',
    'hp_cycles': 'HP FIR周期数', 'hp_beta': 'HP窓β',
    'lp_cycles': 'LP FIR周期数', 'lp_beta': 'LP窓β',
    'auto_crop': '自動クロップ',
    'measurement_source': '測定入力', 'Multiway Assignment': '測定データ',
    'iir_link': 'IIR EQリンク', 'fir_link': 'FIR EQリンク',
    'IIR EQ': 'IIR EQ', 'iir_summary': '出力分割',
    'FIR EQ': 'FIR EQ', 'file:additional_fir': '追加FIR応答',
}


# Presentation only: coefficient generation and persisted field order stay unchanged.
CHANNEL_DISPLAY_GROUPS = (
    ('identity', ('memo', 'enabled', 'measurement_source', 'Multiway Assignment')),
    ('iir', ('IIR EQ', 'iir_link')),
    ('fir', ('FIR EQ', 'fir_link', 'taps')),
    ('split', ('iir_summary',)),
    ('lp', ('lp_frequency', 'lp_method', 'lp_target', 'lp_cycles', 'lp_beta')),
    ('hp', ('hp_frequency', 'hp_method', 'hp_target', 'hp_cycles', 'hp_beta')),
    ('ap', ('ap_enabled', 'ap_low', 'ap_high')),
    ('level', ('gain', 'polarity')),
    ('delay', ('delay', 'delay_ms', 'delay_cm')),
    ('additional', ('file:additional_fir',)),
    ('overlap', ('lp_overlap', 'hp_overlap')),
    ('normalization', ('dc_gain_normalize',)),
)


def _row_category(field):
    """Keep presentation grouping independent of translated labels and settings."""
    for category, fields in CHANNEL_DISPLAY_GROUPS:
        if field in fields:
            return category
    return {
        'name': 'identity', 'group': 'identity', 'memo': 'identity', 'dc_gain_normalize': 'normalization',
        'enabled': 'level', 'gain': 'level', 'polarity': 'level',
        'delay': 'delay', 'delay_ms': 'delay', 'delay_cm': 'delay',
        'hp_frequency': 'hp', 'hp_method': 'hp', 'hp_target': 'hp',
        'hp_cycles': 'hp', 'hp_beta': 'hp',
        'lp_frequency': 'lp', 'lp_method': 'lp', 'lp_target': 'lp',
        'lp_cycles': 'lp', 'lp_beta': 'lp',
        'lr2_polarity': 'lr2', 'ap_enabled': 'ap', 'ap_low': 'ap', 'ap_high': 'ap',
        'hp_overlap': 'overlap', 'lp_overlap': 'overlap', 'taps': 'taps',
        'auto_crop': 'taps',
    }[field]


METHOD_LABELS = {'Kaiser FIR': 'FIR Kaiser', 'Linear-phase LR2 FIR': 'FIR LR2',
                 'Linear-phase LR4 FIR': 'FIR LR4', 'LR2': 'IIR LR2',
                 'LR4': 'IIR LR4', 'NTM4': 'IIR NTM4', 'Through': 'Through'}


def _signature(owner, rows):
    def canonical(value):
        if isinstance(value, dict):
            return {key: canonical(item) for key, item in value.items()}
        if isinstance(value, (tuple, list)):
            return [canonical(item) for item in value]
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
        return value
    return sha256(json.dumps(canonical([owner, rows]), sort_keys=True, default=str).encode()).hexdigest()


def commit_matrix(state, owner, token, key, bindings, mode, frequencies, on_boundary_change,
                  projection_key='_multiway_matrix_projection', token_key='_multiway_matrix_token', on_adjustment_change=None):
    projection = state.get(projection_key)
    if (not projection or projection['token'] != token
            or state.get('_multiway_channel_editor_owner') != owner
            or state.get(token_key) != token):
        return
    try:
        updates = validated_updates(state.get(key, {}).get('edited_rows', {}), bindings,
            state=state, frequencies=frequencies, frequency_keys=boundary_frequency_keys(mode, len(frequencies)))
        validate_channel_identities(state, updates, bindings)
    except (ValueError, TypeError) as exc:
        state['_multiway_matrix_error'] = True
        state['_multiway_matrix_identity_error'] = str(exc) == 'identity'
        state.pop(projection_key, None)
        return
    boundary_keys = set(boundary_frequency_keys(mode, len(frequencies)))
    boundary_keys.update(method_state_key(mode, i) for i in range(len(frequencies)))
    boundary_keys.update(target_state_key(mode, i) for i in range(len(frequencies)))
    for index in range(len(frequencies)):
        method_key = method_state_key(mode, index)
        if method_key in updates:
            updates[target_state_key(mode, index)] = acoustic_target_allowed(updates[method_key])
    try:
        from ui.multiway_pair_controls import collect_link_changes
        collect_link_changes(state, updates)
    except (ValueError, OSError) as exc:
        state['_multiway_pair_error'] = str(exc)
        state['_multiway_matrix_error'] = True
        state.pop(projection_key, None)
        return
    from utils.multiway_output_state import collect_changes
    # Persist channel-owned values before widget writes can yield to a newer
    # rerun. Reprojection must recover the accepted candidate, not old values.
    collect_changes(state, updates)
    state.update(updates)
    commit_structural_channels(state, mode, updates)
    state.pop('_multiway_pair_error', None)
    state.pop('_multiway_matrix_error', None)
    state.pop('_multiway_matrix_identity_error', None)
    if boundary_keys.intersection(updates):
        state.pop(projection_key, None)
        on_boundary_change()
        return
    elif updates and any(key.endswith('_crop') or key.endswith('_lr2_auto_polarity')
            or key.startswith('_multiway_structural_request_')
            or key == 'auto_crop'
            or key in {shape_key for i in range(len(frequencies)) for shape_key in boundary_shape_keys(mode, i)}
            or key in {overlap_state_key(mode, i) for i in range(len(frequencies))} for key in updates):
        if on_adjustment_change is not None:
            on_adjustment_change()
    if updates:
        if projection_key not in state:
            return
        projection = state[projection_key]
        accepted = deepcopy(projection['rows'])
        for (row, column), target in tuple(bindings.items()):
            value = cell_value(state, target)
            accepted[row][column] = value
            bindings[(row, column)] = replace(target, value=value)
        projection['expected'] = _signature(owner, accepted)


def render_channel_matrix(specs, *, mode, frequencies, controls, sample_rate, fir_enabled, on_boundary_change, section='all', on_adjustment_change=None, structural_sections=None, navigation_channels=None):
    state = st.session_state
    owner = state['_multiway_channel_editor_owner']
    for _band, prefix, _name in specs:
        state[structural_state_key(prefix)] = structural_enabled(state.get('settings', {}), mode, prefix)
    rows, bindings = project_matrix(state, specs, mode=mode, frequencies=frequencies,
        methods=controls.methods, targets=controls.acoustic_targets, sample_rate=sample_rate,
        method_options=studio_method_options(fir_enabled=fir_enabled), adjustments=True,
        fir_enabled=fir_enabled, structural_sections=structural_sections,
        include_metadata=section == 'all', fir_capabilities={prefix: (navigation_channels or {}).get(prefix, {}).get('fir_enabled', False) for _band, prefix, _name in specs})
    # Common controls share the same canonical owner, including keyboard links.
    owners = state.get('_output_pool_owners', {})
    for cell, target in tuple(bindings.items()):
        prefix = specs[int(cell[1].split('_')[-1])][1]
        output_owner = owners.get(prefix)
        if output_owner and output_owner['kind'] == 'common':
            left = next((p for p, other in owners.items() if other['number'] == output_owner['owner']), prefix)
            if target.key.startswith(prefix + '_'):
                bindings[cell] = replace(target, key=left + target.key[len(prefix):])
    display_fields = (
        ('enabled', 'gain', 'polarity', 'delay', 'delay_ms', 'delay_cm', 'lp_overlap', 'hp_overlap', 'auto_crop', 'taps')
        if section == 'levels' else
        ('lp_frequency', 'lp_method', 'lp_cycles', 'lp_beta', 'lp_target',
         'hp_frequency', 'hp_method', 'hp_cycles', 'hp_beta', 'hp_target',
         'lr2_polarity', 'ap_enabled', 'ap_low', 'ap_high')
        if section == 'boundaries' else
        ('lp_frequency', 'lp_method', 'lp_cycles', 'lp_beta', 'lp_target',
         'hp_frequency', 'hp_method', 'hp_cycles', 'hp_beta', 'hp_target', 'lr2_polarity',
         'enabled', 'gain', 'polarity', 'delay', 'delay_ms', 'delay_cm',
         'lp_overlap', 'hp_overlap', 'auto_crop', 'taps', 'ap_enabled', 'ap_low', 'ap_high')
    )
    if section == 'all':
        # Channel identity remains owned by the existing topology and restore
        # flow. It is shown in headers, never edited as an ordinary table cell.
        if navigation_channels is not None:
            for field in ('measurement_source', 'Multiway Assignment', 'IIR EQ', 'iir_summary', 'FIR EQ', 'file:additional_fir'):
                rows.append({'function': field, **{f'channel_{i}': None for i in range(len(specs))}})
        from ui.multiway_pair_controls import link_bindings
        pair_cells, pair_references = link_bindings(state, specs)
        for category in ('iir', 'fir'):
            if any(key[0] == category for key in pair_cells):
                row_index = len(rows)
                rows.append(dict(function=category + '_link', **{f'channel_{i}':
                    pair_cells[(category, i)].value if (category, i) in pair_cells else None
                    for i in range(len(specs))}))
                for i in range(len(specs)):
                    if (category, i) in pair_cells:
                        bindings[(row_index, f'channel_{i}')] = pair_cells[(category, i)]
        available_fields = {row['function'] for row in rows}
        display_fields = tuple(field for _category, fields in CHANNEL_DISPLAY_GROUPS for field in fields if field in available_fields)
    index_by_field = {row['function']: index for index, row in enumerate(rows)}
    indices = [index_by_field[field] for field in display_fields]
    # Two-Way has no structural AP stages; avoid three unused rows.
    if not any((structural_sections or {}).values()):
        indices = [index for index in indices if rows[index]['function'] not in ('ap_enabled', 'ap_low', 'ap_high')]
    rows = [rows[index] for index in indices]
    fields = [row['function'] for row in rows]
    bindings = {(row, column): target for row, original in enumerate(indices)
                for (index, column), target in bindings.items() if index == original}
    projection_key = f'_multiway_matrix_projection_{section}'
    token_key = f'_multiway_matrix_token_{section}'
    # Keep the active component and its inputs mounted through ordinary edits.
    # Restore/context and boundary topology changes start a new projection.
    # Shared numeric adjustments retain the token and synchronize linked cells.
    signature = _signature(owner, rows)
    projection = state.get(projection_key)
    if not projection or projection['owner'] != owner or projection['expected'] != signature:
        generation = int(state.get('_multiway_matrix_generation', 0)) + 1
        state['_multiway_matrix_generation'] = generation
        projection = dict(owner=owner, expected=signature, rows=deepcopy(rows),
                          bindings=bindings, token=f'{section}_{sha256(repr(owner).encode()).hexdigest()[:12]}_{generation}')
        state[projection_key] = projection
    rows = deepcopy(projection['rows'])
    bindings = projection['bindings']
    token = projection['token']
    state[token_key] = token
    key = f'_multiway_matrix_{token}'
    title = 'チャンネル調整' if section == 'levels' else '帯域分割一覧' if section == 'boundaries' else 'チャンネル設定一覧'
    st.subheader(display_text(title))
    st.caption(display_text('数値・選択は上下キー、Enterで確定します。' if section == 'levels' else '境界は左右・隣接Wayで共通です。数値・選択は上下キー、Enterで確定します。'))
    st.caption(display_text('帯域分割一覧は全行を表示します。チャンネルは横スクロールで切り替えます。' if section == 'boundaries' else '全行を表示します。チャンネルは横スクロールで切り替えます。EQボタンは各補正の区分にあります。'))
    st.caption(display_text('←はLeftと共通です。Left側で編集するとRight側にも反映します。共通SUBは左右モードを切り替えても設定を保持します。'))
    from ui.multiway_matrix_help import render_matrix_help
    if section != 'all':
        render_matrix_help(section)
    if state.get('_multiway_pair_error'):
        st.warning(display_text(state['_multiway_pair_error']))
    elif state.get('_multiway_matrix_identity_error'):
        st.warning(display_text('チャンネル名とCompositeグループを入力してください。有効なチャンネルで同じグループ・同じ名前の組合せは使用できません。変更前の設定を保持しています。'))
    elif state.get('_multiway_matrix_error'):
        st.warning(display_text('変更を適用できませんでした。周波数は10 Hz以上・ナイキスト周波数未満の昇順の整数、タップ数は範囲内の非負整数、重ね合わせは−1〜1 oct、FIR周期数・βは各欄の許容範囲内で入力してください。現在の設定を確認して再入力してください。'))
    configs = {'function': st.column_config.TextColumn(display_text('機能'), disabled=True)}
    for index, (_band, _prefix, name) in enumerate(specs):
        number = state.get(f'{_prefix}_output_number')
        configs[f'channel_{index}'] = st.column_config.TextColumn(f'CH {number:02}\n{name}' if number else name)
    cells = {}
    overrides = {}
    for index, row in enumerate(rows):
        field = row['function']
        row['function'] = display_text(LABELS[field])
        cells[index] = {}
        if field.startswith(('lp_', 'hp_')):
            side=field[:2].upper()
            help_text=(f'{side}カイザー窓β。同じ境界の左右・隣接Wayで共有します。' if field.endswith('_beta')
                       else '同じ境界の左右・隣接Wayで共有します。')
            cells[index]['function']={'help': display_text(help_text)}
        elif field == 'ap_enabled':
            cells[index]['function']={'help': display_text('AP位相整合をチャンネルごとにON／OFFします。')}
        for column_index, (band, prefix, _name) in enumerate(specs):
            column = f'channel_{column_index}'
            delay = float(state.get(f'{prefix}_delay', 0.0))
            if field == 'delay_ms':
                overrides.setdefault(index, {})[column] = f'{delay * 1000 / sample_rate:.3f}'
            elif field == 'delay_cm':
                overrides.setdefault(index, {})[column] = f'{delay * NOMINAL_SOUND_SPEED_M_S * 100 / sample_rate:.2f}'
            elif field == 'taps' and fir_enabled:
                frame = state.get('_output_pool_frames', {}).get(prefix, state.get('composite_studio_pending_band_fir_states', {}).get(band, {}))
                if not frame.get('enabled'):
                    overrides.setdefault(index, {})[column] = '---'
                elif prefix in state.get('_output_pool_owners', {}) and state.get(f'{prefix}_taps', 0):
                    overrides.setdefault(index, {})[column] = str(int(state[f'{prefix}_taps']))
                elif frame.get('tap_source') != 'manual':
                    overrides.setdefault(index, {})[column] = f'Auto({int(frame.get("tap_count") or 0)})'
            elif field in ('ap_low', 'ap_high'):
                from crossover_engine.bank import MODE_BANDS
                band_index = MODE_BANDS[mode].index(band)
                lower = frequencies[band_index - 1] if band_index else float('-inf')
                values = [section.frequency_hz for section in (structural_sections or {}).get(band, ())
                          if (section.frequency_hz < lower) == (field == 'ap_low')]
                overrides.setdefault(index, {})[column] = ' / '.join(format_frequency(value) for value in values) or '---'
        for column in configs:
            if column == 'function':
                continue
            target = bindings.get((index, column))
            cells[index][column] = ({
                'kind': target.kind, 'options': target.options,
                'disabled': target.disabled,
                'option_labels': ({'legacy': display_text('従来方式'), 'individual': display_text('個別'), 'linked': display_text('左右リンク'),
                                   'restore': display_text('リンク前に戻す')} if field.endswith('_link') else
                                  METHOD_LABELS) if field.endswith(('_method', '_link')) else {'Normal (+)': '+', 'Invert (-)': '−'},
                'min': target.minimum, 'max': target.maximum,
                'step': 1 if field.endswith('_frequency') or field in ('delay', 'taps') else .01 if field.endswith(('_overlap', '_beta')) else .1,
                'decimals': (FREQUENCY_DISPLAY_DIGITS if field.endswith('_frequency') else
                             0 if field == 'taps' else 2) if target.kind == 'number' else None,
                'required': not target.allow_empty,
            } if target else {'disabled': True})
    for category in ('iir', 'fir'):
        field = category + '_link'
        if field not in fields:
            continue
        row_index = fields.index(field)
        for (kind, i), reference in pair_references.items():
            if kind == category:
                overrides.setdefault(row_index, {})[f'channel_{i}'] = reference
                cells[row_index][f'channel_{i}'].update(kind='text', disabled=True)
    navigation_actions = {}
    from utils.multiway_channel_ownership import right_shared_cells
    for (row, column), _left in right_shared_cells(specs, bindings, owners).items():
        cells[row][column].update(kind='text', disabled=True, shared_reference=display_text('Leftと共通'))
        overrides.setdefault(row, {})[column] = '←'
    if section == 'all' and navigation_channels is not None:
        index = fields.index('iir_summary')
        row = {'function': display_text('出力分割') + '\n(Hz)'}
        cells[index] = {}
        for column_index, (_band, prefix, _name) in enumerate(specs):
            column = f'channel_{column_index}'
            row[column] = navigation_channels.get(prefix, {}).get('iir_summary', '---')
            cells[index][column] = {'disabled': True, 'lines': True}
        rows[index] = row
        for kind in ('additional_fir',):
            label = LABELS[f'file:{kind}']
            index = fields.index(f'file:{kind}')
            row = {'function': display_text(label)}
            cells[index] = {}
            for column_index, (_band, prefix, _name) in enumerate(specs):
                column = f'channel_{column_index}'
                row[column] = (navigation_channels.get(prefix, {}).get(kind) or display_text('読込み'))
                cells[index][column] = {'kind': 'navigation', 'help': row[column]}
                navigation_actions[(index, column)] = (prefix, f'file:{kind}')
            rows[index] = row
    if section in ('levels', 'all') and navigation_channels is not None:
        for page in ('IIR EQ', 'FIR EQ', 'Multiway Assignment'):
            if page == 'Multiway Assignment':
                source_index = fields.index('measurement_source') if section == 'all' else len(rows)
                source_row = {'function': display_text('測定入力')}
                cells[source_index] = {}
                for column_index, (_band, prefix, _name) in enumerate(specs):
                    column = f'channel_{column_index}'
                    source_row[column] = '---'
                    cells[source_index][column] = {'disabled': True, 'wrap': True}
                    overrides.setdefault(source_index, {})[column] = navigation_channels.get(prefix, {}).get('measurement', '---')
                if section == 'all':
                    rows[source_index] = source_row
                else:
                    rows.append(source_row)
                    fields.append('measurement_source')
            index = fields.index(page) if section == 'all' else len(rows)
            label = display_text('測定データ') if page == 'Multiway Assignment' else page
            row = {'function': label}
            cells[index] = {}
            for column_index, (_band, prefix, _name) in enumerate(specs):
                column = f'channel_{column_index}'
                destination = navigation_channels.get(prefix)
                channel = destination['channel_id'] if destination else None
                allowed = channel is not None and destination['enabled'] and (page != 'FIR EQ' or destination['fir_enabled'])
                row[column] = label
                cells[index][column] = {'kind': 'navigation', 'disabled': not allowed}
                if allowed:
                    navigation_actions[(index, column)] = (channel, page)
            if section == 'all':
                rows[index] = row
            else:
                rows.append(row)
                fields.append(page)

    def navigate():
        if state.get('_multiway_channel_editor_owner') != owner or state.get(token_key) != token:
            return
        action = state.get(key, {}).get('navigation_action', {})
        destination = navigation_actions.get((action.get('row'), action.get('field')))
        if destination:
            if destination[1].startswith('file:'):
                state['_multiway_channel_file_edit'] = (owner, destination[0], destination[1][5:])
            else:
                state['_multiway_editor_send'] = (owner, *destination)

    data_editor(pd.DataFrame(rows), key=key, column_config=configs, disabled=['function'],
        cell_config=cells, label=display_text(title), max_height=0, sticky_header=True,
        display_overrides=overrides, row_ids=fields, row_groups=[_row_category(field) if field in LABELS else 'navigation' for field in fields],
        row_group_colors=channel_matrix_group_colors(str(st.context.theme.type or 'light')),
        cell_links=shared_cell_groups(bindings),
        column_widths={name: 125 if name == 'function' else 105 for name in configs},
        on_change=commit_matrix, on_navigation=navigate,
        args=(state, owner, token, key, bindings, mode, frequencies, on_boundary_change, projection_key, token_key, on_adjustment_change))
    register_ui_entry(kind='channel_matrix', label='チャンネル設定一覧', settings_key='composite_studio_channels', widget_key=key)
