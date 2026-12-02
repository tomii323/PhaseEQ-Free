"""Read-only projection of the automatically selected output preset."""
import pandas as pd
import streamlit as st

from ui.eq_data_grid import data_editor
from utils.multiway_output_access import available_output_numbers, require_available_outputs
from utils.multiway_output_presets import apply_preset, band_roles
from utils.multiway_output_channels import route_key
from utils.ui_localization import display_text


def render_routes(mode, channel_specs, settings):
    state = st.session_state
    try:
        candidate, routes = apply_preset(settings, mode, channel_specs, available_output_numbers())
        require_available_outputs(routes.values())
    except (ValueError, KeyError) as exc:
        st.error(display_text('この構成の出力プリセットを適用できません。構成と利用可能な出力数を確認してください。') + ' ' + str(exc))
        return None
    changed = settings.get('output_routes', {}).get(mode) != routes
    for field in ('output_routes', 'output_route_legacy', 'output_route_preset_versions'):
        if field in candidate:
            settings[field] = candidate[field]
    state['settings'] = settings
    if changed:
        state.pop('_output_pool_projected', None)
    labels = {f'channel_{i}': f'{group}\n{band}' for i, (band, group) in enumerate(channel_specs)}
    roles = band_roles(mode)
    row = {'function': display_text('出力接続（自動）')}
    row.update({column: f'CH {routes[route_key(group, band)]:02} · {roles[band]}'
                for column, (band, group) in zip(labels, channel_specs)})
    data_editor(pd.DataFrame([row]), key=f'_output_routes_preset_{mode}_{len(channel_specs)}',
                label=display_text('Wayと出力の接続'), max_height=0,
                column_config={'function': st.column_config.TextColumn(display_text('機能')),
                               **{column: st.column_config.TextColumn(label) for column, label in labels.items()}},
                disabled=list(row), on_change=lambda: None, args=(),
                column_widths={'function':150, **{column:145 for column in labels}})
    st.caption(display_text('帯域分割の構成に合わせて出力を自動割当します。表示されたCH番号と機器の接続を照合してください。'))
    previous = candidate.get('output_route_legacy', {}).get(mode)
    if previous and previous != routes:
        st.warning(display_text('旧接続は保存したまま、自動プリセットを使用しています。EQ等の設定は元のCHに保持します。機器の配線と移行元の設定を確認してください。'))
        st.caption(display_text('旧接続') + '：' + ' / '.join(f'{name} → CH {number:02}' if type(number) is int else f'{name} → ---' for name, number in previous.items()))
    return routes
