"""One HP/LP/AP table: row applicability and edits, without UI or DSP ownership."""
from copy import deepcopy
from dataclasses import replace

from utils.eq_table_model import Field, ON, FC, Q, group_for, schema, validate_patch
from utils.fir_eq_catalog import Kind
from phase_fir_designer.iir import IIR_CROSSOVER_ORDERS, IIR_LINKWITZ_RILEY_ORDERS
from phase_fir_designer.config import iir_q_bounds

TAB = 'HP / LP / AP'
TABS = {TAB: (
    Kind('HP', 'iir_filter', 'iir_pass_standard', 'Gain', (('kind', 'high_pass'),)),
    Kind('LP', 'iir_filter', 'iir_pass_standard', 'Gain', (('kind', 'low_pass'),)),
    Kind('AP', 'iir_filter', 'iir_ap_second', 'Phase', (('kind', 'allpass'),)),
)}
_FIELDS = (ON, FC,
    Field('_method', 'Family / preset', 'butterworth', options=('butterworth', 'bessel', 'linkwitz_riley', 'variable_q', 'elliptic', 'ntm4', 'manual', 'lr2_lo', 'lr4', 'lr8')),
    Field('_order', 'Order / polarity', '2', options=tuple(map(str, range(1, 9))) + ('Inv 1',)),
    Q, *[field for field in schema('iir_pass') if field.name in {'ripple_db', 'stop_db', 'lobe_height_db'}],
    Field('_origin', 'Origin', 'Manual', options=('Manual', 'Auto')))
readonly_fields = frozenset({'_origin'})


def kind_for(prefix, item):
    return next(kind for kind in TABS[TAB] if dict(kind.overrides)['kind'] == item.get('kind', 'high_pass'))


def fields_for_tab(tab):
    return _FIELDS


def optional_fields(tab):
    return {'q', 'ripple_db', 'stop_db', 'lobe_height_db'}


def _orders(item):
    if item.get('kind') == 'allpass':
        return ('1', 'Inv 1', '2')
    family = item.get('family', 'butterworth')
    return tuple(map(str, {'linkwitz_riley': IIR_LINKWITZ_RILEY_ORDERS,
        'variable_q': (2,), 'ntm4': (4,), 'elliptic': tuple(range(1, 9))}.get(family, IIR_CROSSOVER_ORDERS)))


def project_row(prefix, item, tab):
    applicable = {field.name: field for field in schema(group_for(prefix, item))}
    row = {field.name: item.get(field.name, applicable[field.name].default) if field.name in applicable else None
           for field in _FIELDS}
    ap = item.get('kind') == 'allpass'
    preset = item.get('allpass_preset', 'manual')
    manual = preset in {'manual', 'lr2_hi'}
    row.update(_method=('manual' if manual else preset) if ap else item.get('family', 'butterworth'),
        _order=('Inv 1' if preset == 'lr2_hi' else str(item.get('filter_order', 2))) if ap and manual else
            str({'lr2_lo': 1, 'lr4': 2, 'lr8': 4, 'ntm4': 2}.get(preset, 2)) if ap else
            str(2 if item.get('family') == 'variable_q' else item.get('filter_order', 2)),
        _origin='Auto' if item.get('origin') == 'auto' else 'Manual')
    return {'_kind': kind_for(prefix, item).label, **row}


def cell_config(prefix, item, tab, nyquist=None):
    ap = item.get('kind') == 'allpass'
    options = ['manual', 'lr2_lo', 'lr4', 'lr8', 'ntm4'] if ap else ['butterworth', 'bessel', 'linkwitz_riley', 'variable_q', 'elliptic', 'ntm4']
    if prefix.startswith('target_') and 'ntm4' in options and project_row(prefix, item, tab)['_method'] != 'ntm4':
        options.remove('ntm4')
    result = {'_method': {'options': options}, '_order': {'options': list(_orders(item)),
        'disabled': ap and item.get('allpass_preset', 'manual') not in {'manual', 'lr2_hi'} or
                    not ap and item.get('family') in {'variable_q', 'ntm4'}},
        '_origin': {'disabled': True}}
    if nyquist is not None:
        result['fc'] = {'min': 1., 'max': max(1., nyquist - 1.)}
    lower,upper = iir_q_bounds(item.get('kind','high_pass'),item.get('family','butterworth'))
    result['q'] = {'min':lower, 'max':upper}
    return result


def validated_edit(prefix, item, changes, tab, defaults, nyquist):
    before = project_row(prefix, item, tab)
    kind = next((kind for kind in TABS[TAB] if kind.label == changes.get('_kind', before['_kind'])), None)
    if kind is None:
        raise ValueError('Unsupported IIR type')
    destination_kind = dict(kind.overrides)['kind']
    converting = destination_kind != item.get('kind', 'high_pass')
    values = deepcopy(item)
    if converting:
        values.update(kind=destination_kind, origin='manual')
        if destination_kind == 'allpass':
            values.update(allpass_preset='manual', filter_order=2)
        elif item.get('kind') == 'allpass':
            values.update(family='linkwitz_riley', filter_order=4)
    method_changed = '_method' in changes and changes['_method'] != before['_method']
    if method_changed:
        options = cell_config(prefix, values, tab)['_method']['options']
        if changes['_method'] not in options:
            # A cumulative method edit from the source type is not a destination value.
            if not converting:
                raise ValueError('Invalid IIR family / preset')
        elif destination_kind == 'allpass':
            values['allpass_preset'] = changes['_method']
        else:
            values['family'] = changes['_method']
    if destination_kind != 'allpass':
        allowed = _orders(values)
        if str(values.get('filter_order', 2)) not in allowed:
            values['filter_order'] = 4 if values.get('family') in {'linkwitz_riley', 'ntm4'} else 2
    fields = schema(group_for(prefix, values))
    names = {field.name for field in fields}
    edits = {key: value for key, value in changes.items() if key in names and key not in {'kind', '_ap_order'}}
    extra = set(changes) - names - {'_kind', '_method', '_order', '_origin'}
    if not converting and not method_changed and any(changes[key] not in (None, '---') for key in extra):
        raise ValueError('This field is not used by the selected filter type')
    if '_origin' in changes:
        raise ValueError('Origin is read-only')
    if '_order' in changes and changes['_order'] != before['_order']:
        order = changes['_order']
        metadata = cell_config(prefix, values, tab)['_order']
        if metadata['disabled'] or order not in metadata['options']:
            raise ValueError('Invalid IIR order / polarity')
        if destination_kind == 'allpass':
            edits['_ap_order'] = order
        else:
            edits['filter_order'] = int(order)
    # Feed the existing schema validator once, including current destination values.
    requested = ({field.name: values.get(field.name, field.default) for field in fields
                  if field.name not in {'kind', '_ap_order'}} if converting or method_changed else {})
    requested.update(edits)
    values.update(validate_patch(values, requested, fields, nyquist, iir=True))
    return replace(kind, prefix=prefix), values, converting or method_changed or bool({'_ap_order', 'filter_order'} & edits.keys())
