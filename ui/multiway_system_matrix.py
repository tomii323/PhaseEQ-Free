"""Compact System identity view using the same editor as EQ lists."""
import pandas as pd
import streamlit as st

from ui.eq_data_grid import data_editor
from utils.ui_localization import display_text


def render_system_matrix(system, management_no, pool_revision):
    state = st.session_state
    state.setdefault('composite_studio_system_name', system.name if system else 'System')
    token = (system.id, system.revision) if system else ('new', 0)
    key = f'_output_system_matrix_{token}'
    rows = [dict(item=display_text('System名'), value=state['composite_studio_system_name']),
            dict(item=display_text('管理番号'), value=management_no or '---'),
            dict(item=display_text('System Revision'), value=str(system.revision) if system else display_text('未保存')),
            dict(item=display_text('共通出力Revision'), value=str(pool_revision) if pool_revision else display_text('未選択'))]
    settings = state.get('settings', {})
    dirty = system is None or state['composite_studio_system_name'] != system.name
    if system is not None:
        dirty = dirty or any(settings.get(key) != system.settings.get(key)
                            for key in ('output_routes', 'output_link_mode', 'last_mode'))
        dirty = dirty or settings.get(system.mode) != system.settings.get(system.mode)
    active = state.get('_output_pool_active_record_for_render')
    if active is not None and state.get('_output_pool_draft') != active.payload:
        rows[-1]['value'] += ' · ' + display_text('編集中')
    rows.append(dict(item=display_text('System編集状態'), value=display_text('編集中' if dirty else '保存済み')))

    def commit():
        edits = state.get(key, {}).get('edited_rows', {})
        value = edits.get('0', edits.get(0, {})).get('value')
        if isinstance(value, str) and value.strip():
            state['composite_studio_system_name'] = value.strip()

    data_editor(pd.DataFrame(rows), key=key, column_config={
        'item': st.column_config.TextColumn(display_text('項目')),
        'value': st.column_config.TextColumn(display_text('設定'))},
        disabled=['item'], cell_config={i: {'value': {'disabled': i != 0}} for i in range(len(rows))},
        label=display_text('System情報'), max_height=0,
        column_widths={'item': 125, 'value': 150}, on_change=commit, args=())
