"""EQ table schemas and validated patches, independent of Streamlit/state IO."""
from __future__ import annotations

from dataclasses import dataclass
import math
from utils.display_rounding import FREQUENCY_DISPLAY_DIGITS, FREQUENCY_FIELDS

from phase_fir_designer.config import IIR_PEQ_Q_MIN, IIR_PEQ_Q_MAX, iir_q_bounds, quantize_iir_q
from phase_fir_designer.iir import IIR_CROSSOVER_ORDERS, IIR_LINKWITZ_RILEY_ORDERS


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    default: object
    minimum: float | None = None
    maximum: float | None = None
    options: tuple = ()
    step: float = 0.1


ON = Field('enabled', 'ON', True)
FC = Field('fc', 'Hz', 1000., 0., None, step=1.)
Q = Field('q', 'Q', 1., 0.01, 100.)
GAIN = Field('gain_db', 'dB', 0., -120., 120.)
PHASE = Field('phase_deg', 'Phase °', 0., -3600., 3600., step=0.1)
START = Field('f_start', 'Start Hz', 100., 0., None, step=1.)
END = Field('f_end', 'End Hz', 20000., 0., None, step=1.)
SMOOTH = Field('smoothing_fraction', 'Smoothing 1/oct (0=OFF)', 3.,
               options=(0., 1., 2., 3., 6., 12., 24.))
IIR_TYPE_LABELS = {'peq': 'PEQ', 'high_shelf': 'High Shelf', 'low_shelf': 'Low Shelf',
                   'high_pass': 'HP', 'low_pass': 'LP', 'allpass': 'AP'}


def display_decimals(field_name):
    """Display precision only; do not quantize registry or design values."""
    if field_name in FREQUENCY_FIELDS:
        return FREQUENCY_DISPLAY_DIGITS
    return 2 if field_name in {
        'gain_db', 'slope_db_per_oct',
        'max_boost_db', 'max_cut_db', 'ripple_db', 'stop_db', 'lobe_height_db',
    } else None


def schema(group):
    """Group by parameter meaning, not by the number of parameters alone."""
    common = (ON, FC, Q)
    groups = {
        'gain': (*common, GAIN),
        'phase': (*common, PHASE),
        'phase_ap': (*common, Field('polarity', 'Phase', 'positive', options=('positive', 'negative'))),
        'gain_tilt': (ON, START, END, Field('slope_db_per_oct', 'dB/oct', 0., -120., 120.)),
        'phase_tilt': (ON, START, END, Field('slope_deg_per_oct', '°/oct', 0., -3600., 3600., step=0.1)),
        'gain_pass': (ON, FC, Field('response', 'Response', 'linear_phase_lr2',
                     options=('lr2', 'linear_phase_lr2', 'linear_phase_lr4', 'iir_lr2', 'iir_lr4'))),
        'iir_gain': (ON, Field('fc', 'Hz', 1000., 1., None, step=1.),
                     Field('q', 'Q', 0.7, IIR_PEQ_Q_MIN, IIR_PEQ_Q_MAX), Field('gain_db', 'dB', 0., -30., 20.)),
        'iir_pass': (ON, Field('fc', 'Hz', 1000., 1., None, step=1.),
                     Field('family', 'Family', 'butterworth', options=('butterworth', 'bessel', 'linkwitz_riley', 'variable_q', 'elliptic', 'ntm4')),
                     Field('filter_order', 'Order', 2, options=(1, 2, 3, 4, 5, 6, 7, 8)), Q,
                     Field('ripple_db', 'Ripple dB', 0.1, 0.000001, 100.),
                     Field('stop_db', 'Stop dB', 80., 0.000001, 300.),
                     Field('lobe_height_db', 'Lobe dB', -36., -80., -20.)),
        'iir_ap': (ON, Field('fc', 'Hz', 1000., 1., None, step=1.),
                   Field('allpass_preset', 'Preset', 'manual', options=('manual', 'lr2_lo', 'lr2_hi', 'lr4', 'lr8', 'ntm4')),
                   Field('filter_order', 'Order', 2, options=(1, 2)),
                   Field('q', 'Q', .7, *iir_q_bounds('allpass')),
                   Field('lobe_height_db', 'Lobe dB', -36., -80., -20.)),
        'iir_coefficients': (ON,),
        'auto_gain': (ON, Field('f_min', 'Start Hz', 200., 0., None, step=1.),
                      Field('f_max', 'End Hz (0=Nyquist)', 0., 0., None, step=1.),
                      Field('smoothing_fraction', SMOOTH.label, 12., options=SMOOTH.options),
                      Field('gain_phase_mode', 'Phase', 'lin', options=('lin', 'min')),
                      Field('max_boost_db', 'Max boost dB', 6., 0., 120.),
                      Field('max_cut_db', 'Max cut dB', 12., 0., 120.)),
        'auto_phase': (ON, Field('f_min', 'Start Hz', 200., 0., None, step=1.),
                       Field('f_max', 'End Hz (0=Nyquist)', 0., 0., None, step=1.), SMOOTH),
    }
    if group.startswith('iir_pass_'):
        if group == 'iir_pass_variable_q':
            groups['iir_pass'] = tuple(Field('q', 'Q', .7071, *iir_q_bounds('low_pass', 'variable_q'))
                                      if field.name == 'q' else field for field in groups['iir_pass'])
        names = {'standard': ('enabled', 'fc', 'family', 'filter_order'),
                 'variable_q': ('enabled', 'fc', 'family', 'q'),
                 'elliptic': ('enabled', 'fc', 'family', 'filter_order', 'ripple_db', 'stop_db'),
                 'ntm4': ('enabled', 'fc', 'family', 'lobe_height_db')}[group.removeprefix('iir_pass_')]
        return (ON, Field('kind', 'Type', 'high_pass', options=('high_pass', 'low_pass', 'allpass')),
                *(field for field in groups['iir_pass'] if field.name in names and field.name != 'enabled'))
    if group.startswith('iir_ap_'):
        names = {'first': ('enabled', 'fc', 'allpass_preset', 'filter_order'),
                 'second': ('enabled', 'fc', 'allpass_preset', 'filter_order', 'q'),
                 'preset': ('enabled', 'fc', 'allpass_preset'),
                 'ntm4': ('enabled', 'fc', 'allpass_preset', 'lobe_height_db')}[group.removeprefix('iir_ap_')]
        result = tuple(field for field in groups['iir_ap'] if field.name in names and field.name != 'enabled')
        result = tuple(field for field in result if field.name != 'filter_order')
        characteristic = (() if group in {'iir_ap_preset', 'iir_ap_ntm4'} else
                          (Field('_ap_order', 'Order / polarity', '2', options=('1', 'Inv 1', '2')),))
        return (ON, Field('kind', 'Type', 'allpass', options=('high_pass', 'low_pass', 'allpass')),
                *result, *characteristic)
    if group == 'iir_gain':
        return (ON, Field('kind', 'Type', 'peq', options=('peq', 'high_shelf', 'low_shelf')),
                *groups[group][1:])
    return groups[group]


def group_for(prefix, item):
    name = prefix.removeprefix('target_')
    if name == 'iir_filter':
        if item.get('kind') in {'high_pass', 'low_pass'}:
            family = item.get('family', 'butterworth')
            return 'iir_pass_' + (family if family in {'variable_q', 'elliptic', 'ntm4'} else 'standard')
        if item.get('kind') == 'allpass':
            preset = item.get('allpass_preset', 'manual')
            if preset == 'lr2_hi':
                return 'iir_ap_first'
            if preset == 'manual':
                return 'iir_ap_first' if item.get('filter_order', 2) == 1 else 'iir_ap_second'
            return 'iir_ap_ntm4' if preset == 'ntm4' else 'iir_ap_preset'
        return {'high_pass': 'iir_pass', 'low_pass': 'iir_pass',
                'allpass': 'iir_ap', 'biquad': 'iir_coefficients'}.get(item.get('kind'), 'iir_gain')
    return {
        'gain_peq': 'gain', 'gain_shelf': 'gain', 'phase_peq': 'phase',
        'phase_shelf': 'phase', 'phase_allpass': 'phase_ap',
        'gain_tilt': 'gain_tilt', 'gain_lo_tilt': 'gain_tilt',
        'phase_tilt': 'phase_tilt', 'gain_linear': 'gain_pass',
        'auto_gain_section': 'auto_gain', 'auto_phase_section': 'auto_phase',
    }[name]


def row_values(item, fields):
    result = {field.name: item.get(field.name, field.default) for field in fields}
    if '_ap_order' in result:
        result['_ap_order'] = ('Inv 1' if item.get('allpass_preset') == 'lr2_hi' else
                               '1' if item.get('filter_order', 2) == 1 else '2')
    return result


def validate_patch(item, changes, fields, nyquist, *, iir=False):
    """Validate the whole row before mutation; retain every unrelated field."""
    if iir and 'kind' in changes and changes['kind'] != item.get('kind', 'peq'):
        field = next((field for field in fields if field.name == 'kind'), None)
        if field is None or changes['kind'] not in field.options:
            raise ValueError('Invalid IIR filter type')
        changed = {'kind': changes['kind'], 'origin': 'manual'}
        if changes['kind'] == 'allpass':
            changed.update(allpass_preset='manual', filter_order=2)
        else:
            family = item.get('family', 'butterworth')
            order = item.get('filter_order', 2)
            allowed_orders = {'linkwitz_riley': IIR_LINKWITZ_RILEY_ORDERS, 'variable_q': (2,),
                              'ntm4': (4,)}.get(family, IIR_CROSSOVER_ORDERS)
            if order not in allowed_orders:
                changed['filter_order'] = 4 if family in {'linkwitz_riley', 'ntm4'} else 2
        destination = {**item, **changed}
        destination_fields = schema(group_for('iir_filter', destination))
        source_only = {field.name for field in fields} - {field.name for field in destination_fields}
        requested = {key: value for key, value in changes.items() if key != 'kind' and key not in source_only}
        for name in ('fc', 'q', 'gain_db'):
            if name in item and any(field.name == name for field in destination_fields):
                requested.setdefault(name, item[name])
        changed.update(validate_patch(destination, requested, destination_fields, nyquist, iir=True))
        return changed
    if iir and '_ap_order' in changes:
        value = changes['_ap_order']
        if value not in ('1', 'Inv 1', '2') or item.get('kind') != 'allpass':
            raise ValueError('Invalid AP order / polarity')
        effective = {'allpass_preset': 'lr2_hi' if value == 'Inv 1' else 'manual',
                     'filter_order': 2 if value == '2' else 1}
        other = {key: value for key, value in changes.items() if key != '_ap_order'}
        effective.update(validate_patch({**item, **effective}, other, fields, nyquist, iir=True))
        return {key: value for key, value in effective.items() if item.get(key) != value}
    allowed = {field.name: field for field in fields}
    result = {}
    for name, value in changes.items():
        if name not in allowed:
            raise ValueError(f'Unsupported EQ field: {name}')
        field = allowed[name]
        if isinstance(field.default, bool):
            if not isinstance(value, bool):
                raise ValueError(f'{field.label}: ON/OFF required')
        elif field.options:
            if isinstance(value, bool) or value not in field.options:
                raise ValueError(f'{field.label}: invalid choice')
        else:
            if isinstance(value, bool) or value is None:
                raise ValueError(f'{field.label}: finite number required')
            try:
                value = float(value)
            except (ValueError, TypeError):
                raise ValueError(f'{field.label}: finite number required') from None
            upper = nyquist if field.maximum is None else field.maximum
            if iir and name == 'fc':
                upper = max(1., nyquist - 1.)
            if not math.isfinite(value) or not field.minimum <= value <= upper:
                raise ValueError(f'{field.label}: {field.minimum:g}–{upper:g}')
        result[name] = value
    merged = {**row_values(item, fields), **item, **result}
    if not iir and 'response' in merged and ('fc' in result or 'response' in result):
        minimum = 0. if merged['response'] == 'lr2' else 1.
        if not minimum <= merged['fc'] <= max(1., nyquist - 1.):
            raise ValueError(f'Hz: {minimum:g}–{max(1., nyquist - 1.):g}')
    if {'f_min', 'f_max'} & result.keys():
        end = merged['f_max'] or nyquist
        if not merged['f_min'] < end:
            raise ValueError('Start Hz must be below End Hz (0=Nyquist)')
    if {'f_start', 'f_end'} & result.keys() and merged['f_start'] >= merged['f_end']:
        raise ValueError('Start Hz must be below End Hz')
    if iir:
        kind = merged.get('kind', 'peq')
        if 'q' in result:
            minimum, maximum = iir_q_bounds(kind, merged.get('family', 'butterworth'))
            if not minimum <= result['q'] <= maximum:
                raise ValueError(f'Q: {minimum:g}–{maximum:g}')
            if merged.get('family') != 'variable_q':
                result['q'] = quantize_iir_q(kind, result['q'])
        if kind in {'high_pass', 'low_pass'}:
            family = merged.get('family', 'butterworth')
            orders = {'linkwitz_riley': IIR_LINKWITZ_RILEY_ORDERS, 'variable_q': (2,),
                      'ntm4': (4,), 'elliptic': tuple(range(1, 9))}.get(family, IIR_CROSSOVER_ORDERS)
            order = merged.get('filter_order', 2)
            if order not in orders:
                if 'family' not in result:
                    raise ValueError(f'Order: {tuple(orders)}')
                result['filter_order'] = 4 if family in {'linkwitz_riley', 'ntm4'} else 2
            if family == 'elliptic' and not 0 < merged.get('ripple_db', .1) < merged.get('stop_db', 80.):
                raise ValueError('0 < Ripple dB < Stop dB required')
        if kind == 'allpass' and merged.get('allpass_preset') == 'ntm4':
            result['filter_order'] = 2
        if (kind in {'high_pass', 'low_pass'} and merged.get('family') == 'ntm4') or (
                kind == 'allpass' and merged.get('allpass_preset') == 'ntm4'):
            from crossover_engine.ntm4 import validate_lobe_db
            validate_lobe_db(merged.get('lobe_height_db', -36.))
    return {key: value for key, value in result.items() if item.get(key) != value}
