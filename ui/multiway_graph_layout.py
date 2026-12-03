"""Stable graph slots grouped by purpose; switching tabs stays in the browser."""
import streamlit as st
from utils.ui_localization import display_text, ui_message


def create_graph_layout(host):
    slots = []
    with host:
        response, time_response, crossover = st.tabs(
            [display_text('周波数・位相'), display_text('時間応答'), display_text('帯域分割')],
            key='_multiway_response_tabs')
        with response:
            st.caption(display_text('リバースヌルは隣接Wayを交互に反転した合成ゲインです。破線で常時表示し、編集極性・DSP出力は変更しません。'))
            slots.append(('system_gain_phase', st.container()))
        with time_response:
            definitions = (
                ('band_impulse', 'ui.e0d37186efff20'),
                ('band_step', 'ui.ceb9132f645569'),
                ('relative_group_delay', 'ui.59017b5299f697'),
                ('system_impulse', 'ui.bda762804bef52'),
            )
            tabs = st.tabs([ui_message(title) for _, title in definitions], key='_multiway_time_tabs')
            for tab, (chart_id, _) in zip(tabs, definitions):
                with tab:
                    slots.append((chart_id, st.container()))
        with crossover:
            slots.append(('crossover_design', st.container()))
            with st.expander(display_text('クロス付近の評価')):
                metrics = st.container()
    return tuple(slots), metrics


def create_graph_controls_layout():
    """Reserve compact controls without moving widgets across rerun owners."""
    with st.container(key="multiway_graph_controls", gap="small"):
        st.markdown(display_text("**グラフ表示設定**"))
        mode, automatic, refresh = st.columns([2, 1, 1], vertical_alignment="center")
        note = st.container()
    return automatic, mode, refresh, note
