"""Display-only group targets and errors; never modify DSP or saved settings."""
from dataclasses import replace

import numpy as np

from response_display import sample_series, phase_segment_ids
from response_math import interpolate_values, interpolate_phase
from utils.response_visual_style import response_style
from utils.ui_work_cache import prepared_value
from utils.ui_localization import ui_message


def _series(group, name, quantity, x, y, *, error=False, design=False, max_points=2048):
    from composite_engine.multiway_studio.components.studio_charts import ChartSeries
    x, y = sample_series(x, y, max_points, wrapped_phase=quantity == 'phase')
    x, y = np.array(x, copy=True), np.array(y, copy=True)
    role = f'{quantity}_error' if error else 'target'
    style = response_style(role, quantity)
    segments = phase_segment_ids(y)[0] if quantity == 'phase' else None
    return ChartSeries(
        series_id=f'{role}:{group}:{quantity}', label_key_or_text=name,
        role=role.upper(), axis_id=('design_' if design else '') + quantity,
        x=x, y=y, style_token=role, dash=style.dash,
        width=style.width, opacity=style.opacity, segment_id=segments,
        source_scope='ERROR' if error else 'TARGET', visual_role=role, source_id=group)


def _build_presentation(bundle, definitions, source, max_points, phase_mask_db):
    from target_engine.realization import realize_target_definition
    from composite_engine.multiway_studio.components.studio_charts import AxisSpec, StudioChart
    # Realize each effective target once for both graph tabs and the errors.
    targets = {group: realize_target_definition(value, int(source.get('sample_rate_hz', 96000)))
               for group, value in definitions.items()}
    additions = {}
    for chart_id in ('system_gain_phase', 'crossover_design'):
        chart = bundle.chart(chart_id)
        series = []
        for group, target in targets.items():
            frequency = np.asarray(target.frequency, dtype=float)
            low, high = chart.x_axis.domain
            valid = (frequency > 0) & (frequency >= low) & (frequency <= high)
            for quantity, values in (('gain', target.gain_db), ('phase', target.phase_deg)):
                values = np.asarray(values, dtype=float)
                if quantity == 'phase':
                    values = (values + 180.) % 360. - 180.
                mask = valid & np.isfinite(frequency) & np.isfinite(values)
                if mask.any():
                    series.append(_series(group, ui_message('ui.d15cfd524c8d4c', group=group, name=definitions[group].get('name', 'Target')),
                                          quantity, frequency[mask], values[mask],
                                          design=chart_id == 'crossover_design', max_points=max_points))
        additions[chart_id] = tuple(series)

    errors = []
    frequency = np.asarray(source.get('frequency_hz', []), dtype=float)
    responses = source.get('responses', {})
    low, high = bundle.chart('system_gain_phase').x_axis.domain
    for label, keys in source.get('sum_groups', {}).items():
        group = source.get('sum_ids', {}).get(label, label)
        target = targets.get(group)
        values = [np.asarray(responses[key]) for key in keys if key in responses]
        if target is None or not values or any(value.shape != frequency.shape for value in values):
            continue
        summed = np.sum(values, axis=0)
        tf = np.asarray(target.frequency, dtype=float)
        valid = (frequency > 0) & (frequency >= max(low, tf[0])) & (frequency <= min(high, tf[-1]))
        x = frequency[valid]
        if not x.size:
            continue
        gain = 20 * np.log10(np.maximum(np.abs(summed[valid]), 1e-12))
        target_gain = interpolate_values(tf, target.gain_db, x, axis='log')
        target_phase = interpolate_phase(tf, np.rad2deg(np.unwrap(np.deg2rad(target.phase_deg))), x)
        phase = (np.rad2deg(np.angle(summed[valid])) - target_phase + 180.) % 360. - 180.
        phase = np.where((gain >= phase_mask_db) & (target_gain >= phase_mask_db), phase, np.nan)
        for quantity, y in (('gain', gain - target_gain), ('phase', phase)):
            errors.append(_series(group, ui_message('ui.30af80d84954ba', group=group), quantity, x, y,
                                  error=True, max_points=max_points))
    finite = [np.abs(item.y[np.isfinite(item.y)]) for item in errors if item.axis_id == 'gain']
    span = max(3., max((float(values.max()) for values in finite if values.size), default=0.) * 1.05)
    reference = bundle.chart('system_gain_phase')
    error_chart = StudioChart('target_error', 'ui.627c3f6c10d0f2', reference.x_axis,
                             (AxisSpec('gain', 'linear', (-span, span), 'ui.45ece643bb9a0b', 'left'),
                              AxisSpec('phase', 'linear', (-180., 180.), 'ui.70b76ae2d7c663', 'right')),
                             tuple(errors), (), 'both')
    return additions, error_chart


def selected_target_presentation(state, bundle, selector, scope_for_group):
    """Reuse Assignment's effective target, including per-group enabled Room EQ."""
    from utils.ui_language import current_language
    from utils.response_visual_style import STYLE_REVISION
    source = state.get('studio_chart_source', {})
    sample_rate = int(source.get('sample_rate_hz', 96000))
    groups = tuple(dict.fromkeys(source.get('sum_ids', {}).values()))
    definitions = {}
    for group in groups:
        scope = scope_for_group(group)
        if state.get(f'composite_studio_show_group_target_{scope}', True):
            definition = selector(group, sample_rate)
            if definition is not None:
                definitions[group] = definition
    points = min(4096, max(2, int(state.get('graph_max_points', 2048))))
    mask = float(state.get('phase_gain_mask_db', -60.))
    # Retain only added series, not a second copy of all six numerical graphs.
    additions, error = prepared_value(state, '_studio_target_overlay_cache',
        ('target-overlay-v2', STYLE_REVISION, current_language(), bundle.source_revision, bundle.projection_revision,
         definitions, sample_rate, points, mask),
        lambda: _build_presentation(bundle, definitions, source, points, mask), max_entries=4)
    for item in [item for series in additions.values() for item in series] + list(error.series):
        item.x.setflags(write=False)
        item.y.setflags(write=False)
        if item.segment_id is not None:
            item.segment_id.setflags(write=False)
    charts = tuple(replace(chart, series=tuple(item for item in chart.series if item.source_scope != 'TARGET')
                           + additions[chart.chart_id]) if chart.chart_id in additions else chart
                   for chart in bundle.charts)
    return replace(bundle, charts=charts), error


def render_target_chart(state, chart, *, mode, theme):
    """Cache the finished display figure; keep native UI delivery in the renderer."""
    from composite_engine.multiway_studio.components.studio_charts import (
        render_studio_chart, plotly_studio_spec, altair_studio_chart)
    from utils.response_visual_style import STYLE_REVISION
    from utils.ui_language import current_language
    build = plotly_studio_spec if mode == 'Interactive' else altair_studio_chart
    prepared = prepared_value(state, '_studio_target_figures',
        ('target-figures-v1', STYLE_REVISION, current_language(), mode, theme, chart),
        lambda: build(chart, theme=theme), max_entries=6)
    render_studio_chart(chart, mode=mode, theme=theme, prepared=prepared)
