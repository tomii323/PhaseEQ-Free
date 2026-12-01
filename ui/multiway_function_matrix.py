"""Owner-bound global controls using the existing keyboard grid and callbacks."""
from copy import deepcopy
from dataclasses import dataclass
import math
from typing import Callable


@dataclass(frozen=True)
class FunctionSetting:
    key: str
    label: str
    kind: str
    value: object
    category: str
    minimum: float = 0
    maximum: float = 0
    step: float = .1
    decimals: int = 2
    disabled: bool = False
    changed: Callable[[], None] | None = None


def validated_function_updates(edits, settings):
    """Validate every changed cell before touching the canonical settings."""
    updates = {}
    for index, fields in edits.items():
        index = int(index)
        if not 0 <= index < len(settings) or set(fields) != {'value'}:
            raise ValueError('Invalid function cell')
        setting = settings[index]
        value = fields['value']
        if setting.disabled:
            if value != setting.value:
                raise ValueError('Disabled function cell')
            continue
        if setting.kind == 'checkbox':
            if not isinstance(value, bool):
                raise ValueError('Expected checkbox value')
        else:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError('Expected number')
            if not math.isfinite(value) or not setting.minimum <= value <= setting.maximum:
                raise ValueError('Number outside allowed range')
            if isinstance(setting.value, int):
                if value != int(value):
                    raise ValueError('Expected integer')
                value = int(value)
        updates[setting.key] = value
    return updates


def commit_function_matrix(state, owner, token, key, settings, cells):
    from ui.multiway_channel_matrix import _signature

    projection = state.get('_multiway_function_projection', {})
    if (state.get('_multiway_function_owner') != owner
            or state.get('_multiway_function_projection', {}).get('token') != token):
        return
    # A context switch can run before the next projection is rendered.
    if (str(state.get('composite_studio_current_system_id', owner[0])) != owner[0]
            or state.get('settings', {}).get('last_mode', owner[1]) != owner[1]
            or state.get('__sel_val_fs', owner[2]) != owner[2]):
        return
    try:
        updates = validated_function_updates(state.get(key, {}).get('edited_rows', {}), settings)
    except (ValueError, TypeError):
        state['_multiway_function_error'] = True
        state.pop('_multiway_function_projection', None)
        return
    changed = [item for item in settings if item.key in updates and state.get(item.key) != updates[item.key]]
    state.update(updates)
    for item in changed:
        if item.changed is not None:
            item.changed()
    accepted = deepcopy(projection['rows'])
    for index, item in enumerate(settings):
        accepted[index]['value'] = state.get(item.key, item.value)
    projection['expected'] = _signature(owner, [accepted, cells])
    state.pop('_multiway_function_error', None)


def render_function_matrix(settings, *, owner):
    import pandas as pd
    import streamlit as st
    from ui.eq_data_grid import data_editor
    from ui.multiway_channel_matrix import _signature
    from utils.ui_localization import display_text
    from utils.ui_index import register_ui_entry

    state = st.session_state
    state['_multiway_function_owner'] = owner
    rows = [{'function': display_text(item.label), 'value': item.value} for item in settings]
    cells = {index: {'value': dict(kind=item.kind, disabled=item.disabled,
                                  min=item.minimum, max=item.maximum,
                                  step=item.step, decimals=item.decimals)}
             for index, item in enumerate(settings)}
    signature = _signature(owner, [rows, cells])
    projection = state.get('_multiway_function_projection')
    if not projection or projection['owner'] != owner or projection['expected'] != signature:
        generation = int(state.get('_multiway_function_generation', 0)) + 1
        state['_multiway_function_generation'] = generation
        projection = dict(owner=owner, expected=signature, rows=deepcopy(rows),
                          token=f'functions_{generation}')
        state['_multiway_function_projection'] = projection
    token = projection['token']
    key = f'_multiway_{token}'


    st.subheader(display_text('機能一覧'))
    if state.get('_multiway_function_error'):
        st.warning(display_text('変更を適用できませんでした。現在の設定と入力範囲を確認してください。'))
    data_editor(pd.DataFrame(projection['rows']), key=key,
        column_config={'function': st.column_config.TextColumn(display_text('機能'), disabled=True),
                       'value': st.column_config.TextColumn(display_text('設定値'))},
        disabled=['function'], on_change=commit_function_matrix, args=(state, owner, token, key, settings, cells), cell_config=cells,
        row_ids=[item.key for item in settings], row_groups=[item.category for item in settings],
        column_widths={'function': 160, 'value': 100}, max_height=0, label=display_text('機能一覧'))
    register_ui_entry(kind='function_matrix', label='機能一覧', settings_key='settings', widget_key=key)
