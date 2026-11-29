"""Target-only catalog; registry owners and target response collection stay unchanged."""
from copy import deepcopy
from dataclasses import replace

from utils import fir_eq_catalog as shared
from utils import iir_eq_catalog as iir
from utils.eq_table_model import schema

Kind = shared.Kind
TABS = {
    'PEQ / Shelf': tuple(replace(kind, prefix='target_' + kind.prefix) for kind in shared.TABS['PEQ / Shelf']),
    'HP / LP / AP': (
        Kind('Linear · High Pass', 'target_gain_linear', 'gain_pass', 'Gain', (('mode', 'hp'),)),
        Kind('Linear · Low Pass', 'target_gain_linear', 'gain_pass', 'Gain', (('mode', 'lp'),)),
        Kind('IIR · High Pass', 'target_iir_filter', 'iir_pass_standard', 'Gain', (('kind', 'high_pass'),)),
        Kind('IIR · Low Pass', 'target_iir_filter', 'iir_pass_standard', 'Gain', (('kind', 'low_pass'),)),
        Kind('IIR · All Pass', 'target_iir_filter', 'iir_ap_second', 'Phase', (('kind', 'allpass'),)),
        # Existing saved PhaseAllPass targets remain visible and editable.
        Kind('Phase · All Pass', 'target_phase_allpass', 'phase_ap', 'Phase')),
    'Tilt': tuple(replace(kind, prefix='target_' + kind.prefix) for kind in shared.TABS['Tilt']),
}
readonly_fields = iir.readonly_fields


def kind_for(prefix, item):
    return shared.kind_for(prefix, item, tabs=TABS)


def _fields(kind):
    if kind.prefix == 'target_iir_filter':
        return iir.fields_for_tab(iir.TAB)
    if kind.prefix == 'target_gain_linear':
        return tuple(replace(field, options=('lr2',)) if field.name == 'response' else field
                     for field in schema(kind.group))
    return schema(kind.group)


def fields_for_tab(tab):
    fields = {}
    for kind in TABS[tab]:
        for field in _fields(kind):
            fields.setdefault(field.name, field)
    return tuple(fields.values())


def optional_fields(tab):
    return {field.name for field in fields_for_tab(tab)
            if any(field.name not in {entry.name for entry in _fields(kind)} for kind in TABS[tab])}


def project_row(prefix, item, tab):
    kind = kind_for(prefix, item)
    if prefix == 'target_iir_filter':
        result = iir.project_row(prefix, item, iir.TAB)
    else:
        result = {field.name: item.get(field.name, field.default) for field in _fields(kind)}
        if prefix == 'target_gain_linear':
            result['response'] = 'lr2'  # Matches the existing target collector.
    return {'_kind': kind.label, **{field.name: result.get(field.name) for field in fields_for_tab(tab)}}


def cell_config(prefix, item, tab, nyquist=None):
    if prefix == 'target_iir_filter':
        return iir.cell_config(prefix, item, iir.TAB, nyquist)
    return {'response': {'disabled': True}} if prefix == 'target_gain_linear' else {}


def validated_edit(prefix, item, changes, tab, defaults, nyquist):
    before = kind_for(prefix, item)
    destination = next((kind for kind in TABS[tab] if kind.label == changes.get('_kind', before.label)), None)
    if destination is None:
        raise ValueError('Unsupported target filter type')
    converting = before != destination
    if destination.prefix == 'target_iir_filter':
        if prefix == destination.prefix:
            translated = dict(changes)
            translated['_kind'] = {'high_pass': 'HP', 'low_pass': 'LP', 'allpass': 'AP'}[dict(destination.overrides)['kind']]
            _, values, changed = iir.validated_edit(prefix, item, translated, iir.TAB, defaults, nyquist)
            return destination, values, changed
        values = deepcopy(defaults[destination.prefix])
        values.update({key: item[key] for key in ('id', 'order', 'enabled', 'fc') if key in item})
        values.update(dict(destination.overrides), origin='manual')
        if values['kind'] == 'allpass':
            values.update(allpass_preset='manual', filter_order=2)
            if 'q' in item:
                values['q'] = item['q']
        translated = {key: value for key, value in changes.items() if key in {'enabled', 'fc'}}
        _, values, _ = iir.validated_edit(destination.prefix, values, translated, iir.TAB, defaults, nyquist)
        return destination, values, True
    if prefix == 'target_iir_filter':
        values = deepcopy(defaults[destination.prefix])
        values.update({key: item[key] for key in ('id', 'order', 'enabled', 'fc') if key in item})
        values.update(dict(destination.overrides))
        if any(field.name == 'q' for field in _fields(destination)) and 'q' in item:
            values['q'] = item['q']
        edits = {key: value for key, value in changes.items() if key in {'enabled', 'fc'}}
        _, values, _ = shared.validated_edit(destination.prefix, values, edits, tab, defaults, nyquist, tabs=TABS)
        if destination.prefix == 'target_gain_linear':
            values['response'] = 'lr2'
        return destination, values, True
    if destination.prefix == 'target_gain_linear' and changes.get('response', 'lr2') != 'lr2':
        raise ValueError('Target Linear HP/LP uses LR2')
    destination, values, converting = shared.validated_edit(prefix, item, changes, tab, defaults, nyquist, tabs=TABS)
    if destination.prefix == 'target_gain_linear':
        values['response'] = 'lr2'
    return destination, values, converting
