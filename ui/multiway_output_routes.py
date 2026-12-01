"""Explicit Way-to-output routing without owning audio settings."""
from copy import deepcopy

import pandas as pd
import streamlit as st

from ui.eq_data_grid import data_editor
from utils.multiway_output_channels import route_key, validate_routes, inherit_routes
from utils.ui_localization import display_text


def render_routes(mode, channel_specs, settings):
    from utils.multiway_output_access import available_output_numbers, require_available_outputs
    available = available_output_numbers()
    state = st.session_state
    stored = deepcopy(settings.get('output_routes', {}))
    required = [route_key(group, band) for band, group in channel_specs]
    routes = inherit_routes(stored, mode, required, state.get('_output_previous_route_mode'))
    stored[mode] = routes
    state['_output_previous_route_mode'] = mode
    settings['output_routes'] = stored
    options = ['---', *[f'CH {i:02}' for i in available]]
    labels = {f'channel_{i}': f'{group}\n{band}' for i,(band,group) in enumerate(channel_specs)}
    owner = (state.get('composite_studio_current_system_id', ''), mode, tuple(sorted(routes.items())))
    if state.get('_output_route_owner') != owner:
        state['_output_route_generation'] = state.get('_output_route_generation', 0) + 1
        state['_output_route_owner'] = owner
    key = f'_output_routes_editor_{mode}_{len(channel_specs)}_{state["_output_route_generation"]}'
    row = {'function': display_text('出力接続')}
    row.update({column: f'CH {routes[required[i]]:02}' if routes.get(required[i]) in available else '---' for i,column in enumerate(labels)})

    def commit():
        candidate = dict(routes)
        for fields in state.get(key, {}).get('edited_rows', {}).values():
            for column, value in fields.items():
                if column in labels and value in options:
                    candidate[required[list(labels).index(column)]] = options.index(value) or None
        nonempty = [n for n in candidate.values() if n is not None]
        if len(nonempty) != len(set(nonempty)):
            state['_output_route_error'] = True
            return
        stored[mode] = candidate
        current = dict(state.get('settings', {}))
        current['output_routes'] = stored
        state['settings'] = current
        settings['output_routes'] = stored
        state.pop('_output_pool_projected', None)
        state.pop('_output_route_error', None)

    data_editor(pd.DataFrame([row]), key=key, label=display_text('Wayと出力の接続'), max_height=0,
        column_config={'function': st.column_config.TextColumn(display_text('機能')),
                       **{column: st.column_config.SelectboxColumn(label, options=options) for column,label in labels.items()}},
        disabled=['function'], on_change=commit, args=(),
        column_widths={'function':125, **{column:105 for column in labels}})
    unavailable = [f'{name} → CH {number:02}' for name, number in routes.items() if number is not None and number not in available]
    if unavailable:
        st.warning(display_text('利用範囲外の接続は保持し、計算・送信・DSP出力を停止します。CH 01〜CH 04へ接続し直してください。') + ' / ' + '、'.join(unavailable))
    if state.get('_output_route_error'):
        st.warning(display_text('同じ出力を複数のWayへ割り当てることはできません。変更前の接続を保持しています。'))
    if not any(routes.get(key) for key in required) and st.button(display_text('表示順で接続候補を設定'), key=f'_output_routes_seed_{mode}', disabled=len(required) > len(available)):
        # Explicit operation only; never overwrite existing connections.
        stored[mode] = dict(zip(required, range(1, len(required) + 1)))
        current = dict(state.get('settings', {}))
        current['output_routes'] = stored
        state['settings'] = current
        state.pop(key, None)
        st.rerun()
    try:
        validate_routes({key:routes.get(key) for key in required}, required)
        require_available_outputs(routes[key] for key in required)
    except ValueError:
        st.info(display_text('各Wayの出力接続を選択してください。未割当の間は計算・送信・DSP出力を停止します。'))
        return None
    return {key:routes[key] for key in required}
