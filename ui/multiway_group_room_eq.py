"""Reuse the Room EQ builder in an explicit physical-group editing dialog."""
from copy import deepcopy

from utils.multiway_group_room_eq import GROUPS, group_room, set_group_room
from utils.multiway_pair_policy import enabled
from utils.ui_localization import display_text as tr, localized_formatter

LABELS = {'Left': 'Left', 'Right': 'Right', 'Sub': '共通SUB専用'}


def _select_group(state):
    from ui.room_eq import restore_room_eq
    old = state.get('_group_room_loaded')
    if old:
        state.setdefault('_group_room_edits', {})[old] = deepcopy(state.get('room_eq'))
    group = state['_group_room_choice']
    value = state.get('_group_room_edits', {}).get(group, group_room(state['_output_pool_draft'], group))
    restore_room_eq(state, value)
    state['_group_room_loaded'] = group


def render_group_room_button(state):
    import streamlit as st
    pool = state.get('_output_pool_draft')
    if not enabled(pool):
        return
    with st.sidebar:
        if not st.button(tr('左右・共通SUBのルームEQ'), key='_group_room_open', width='stretch'):
            return
    state['_group_room_edits'] = {}
    state.pop('_group_room_loaded', None)
    state['_group_room_choice'] = state.get('_group_room_choice', 'Left')
    _select_group(state)

    @st.dialog(tr('グループ別 室内音響補正（ルームEQ）'), width='large')
    def editor():
        st.selectbox(tr('補正対象グループ'), GROUPS, key='_group_room_choice',
            format_func=localized_formatter(lambda group: LABELS[group]), on_change=_select_group, args=(state,))
        st.caption(tr('メインターゲットは保持します。共通SUBは左右のカーブを使用せず、専用の測定と補正を管理します。'))
        from ui.room_eq import render_room_eq
        render_room_eq(chart_renderer=_room_preview_chart)
        if st.button(tr('編集したグループの補正を反映'), key='_group_room_apply', type='primary'):
            drafts = deepcopy(state.get('_group_room_edits', {}))
            drafts[state['_group_room_loaded']] = deepcopy(state['room_eq'])
            candidate = state['_output_pool_draft']
            for group, room in drafts.items():
                candidate = set_group_room(candidate, group, room)
            from utils.multiway_output_channels import validate_pool
            validate_pool(candidate)
            state['_output_pool_draft'] = candidate
            from ui.multiway_pair_controls import invalidate
            invalidate(state)
            st.rerun()
        st.caption(tr('反映後、共通出力の「保存して有効にする」で保存します。ターゲット変更後はEQを更新・出力し、同じ位置で再測定してください。'))
    editor()


def _room_preview_chart(data, *, chart_key, series_roles):
    """Reuse response styles and completed figures without recalculating DSP."""
    import streamlit as st
    from utils.ui_localization import current_language
    from utils.ui_work_cache import prepared_value
    from utils.response_visual_style import STYLE_REVISION, phaseeq_response_styles
    from utils.ui_semantic_colors import semantic_chart_colors
    theme = str(st.context.theme.type or 'light')
    mode = st.session_state.get('graph_mode', 'Light')

    def prepare():
        import numpy as np
        import pandas as pd
        from response_display import sample_series
        from ui.response_presentation import response_series_layers, localized_response_figure
        styles = phaseeq_response_styles(series_roles, theme=theme, roles=series_roles)
        frames = []
        for name in series_roles:
            x, y = sample_series(np.asarray(data['frequency']), np.asarray(data[name]), 2048)
            frames.append(pd.DataFrame(dict(frequency=x, value=y, series=name, segment=0, line_group=name)))
        frame = pd.concat(frames, ignore_index=True)
        domain = [float(frame.frequency.min()), float(frame.frequency.max())]
        ticks = [f for f in (10,20,50,100,200,500,1000,2000,5000,10000,20000,50000,100000)
                 if domain[0] <= f <= domain[1]]
        if mode == 'Interactive':
            from response_display.plotly_charts import series_figure
            low, high = frame.value.min(), frame.value.max()
            pad = max(1., float(high-low)*.08)
            palette = semantic_chart_colors(theme)
            plot_colors = dict(palette, border=palette['spine'], chart_grid=palette['grid'],
                               muted=palette['reference'], series_delta=palette['delta'])
            figure = series_figure(frame, x_name='frequency', x_domain=[float(frame.frequency.min()),float(frame.frequency.max())],
                y_domain=[float(low-pad),float(high+pad)], colors=plot_colors,
                series_colors={n:s.color for n,s in styles.items()},
                styles={n:(s.vega_dash,s.width) for n,s in styles.items()}, height=260)
            figure.update_xaxes(tickmode='array', tickvals=ticks, ticktext=[f'{f:,}' for f in ticks],
                                minor=dict(showgrid=False))
            return localized_response_figure(figure, styles=styles)
        import altair as alt
        layers = response_series_layers(frame, styles=styles,
            x=alt.X('frequency:Q', scale=alt.Scale(type='log', domain=domain, nice=False),
                    axis=alt.Axis(values=ticks, format=',.0f', labelFontSize=14), title=tr('Frequency (Hz)')),
            y=alt.Y('value:Q', scale=alt.Scale(zero=False), title=tr('Gain (dB)')),
            legend=alt.Legend(orient='bottom', columns=1, labelLimit=0, labelFontSize=14))
        return alt.layer(*layers).properties(height=260)

    figure = prepared_value(st.session_state, '_group_room_preview_figures',
        ('room-preview-v3', STYLE_REVISION, data, series_roles, theme, mode, current_language()), prepare)
    if mode == 'Interactive':
        from response_display.plotly_charts import PLOTLY_CONFIG
        st.plotly_chart(figure, config=PLOTLY_CONFIG, width='stretch', key=chart_key)
    else:
        st.altair_chart(figure, width='stretch', key=chart_key)
