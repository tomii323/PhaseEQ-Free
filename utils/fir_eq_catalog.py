"""FIR editor catalog and row conversion, independent of UI and persistence."""
from copy import deepcopy
from dataclasses import dataclass

from utils.eq_table_model import schema, validate_patch


@dataclass(frozen=True)
class Kind:
    label: str
    prefix: str
    group: str
    task: str
    overrides: tuple = ()


TABS = {
    'PEQ / Shelf': (
        Kind('Gain · PEQ', 'gain_peq', 'gain', 'Gain'),
        Kind('Gain · High Shelf', 'gain_shelf', 'gain', 'Gain', (('mode', 'high'),)),
        Kind('Gain · Low Shelf', 'gain_shelf', 'gain', 'Gain', (('mode', 'low'),)),
        Kind('Phase · PEQ', 'phase_peq', 'phase', 'Phase'),
        Kind('Phase · High Shelf', 'phase_shelf', 'phase', 'Phase', (('mode', 'high'),)),
        Kind('Phase · Low Shelf', 'phase_shelf', 'phase', 'Phase', (('mode', 'low'),))),
    'HP / LP / AP': (
        Kind('Gain · High Pass', 'gain_linear', 'gain_pass', 'Gain', (('mode', 'hp'),)),
        Kind('Gain · Low Pass', 'gain_linear', 'gain_pass', 'Gain', (('mode', 'lp'),)),
        Kind('Phase · All Pass', 'phase_allpass', 'phase_ap', 'Phase')),
    'Tilt': (
        Kind('Gain · High Tilt', 'gain_tilt', 'gain_tilt', 'Gain', (('mode', 'high'),)),
        Kind('Gain · Low Tilt', 'gain_lo_tilt', 'gain_tilt', 'Gain', (('mode', 'low'),)),
        Kind('Phase · Tilt', 'phase_tilt', 'phase_tilt', 'Phase')),
    'Auto EQ': (
        Kind('Auto Gain · Section', 'auto_gain_section', 'auto_gain', 'Auto Gain'),
        Kind('Auto Phase · Section', 'auto_phase_section', 'auto_phase', 'Auto Phase')),
}


def kind_for(prefix, item, *, tabs=TABS):
    return next(kind for kinds in tabs.values() for kind in kinds
                if kind.prefix == prefix and all(item.get(key, value) == value
                                                 for key, value in kind.overrides))


def tab_for_task(task):
    return 'Auto EQ' if task.startswith('Auto ') else 'PEQ / Shelf'


def fields_for_tab(tab, *, tabs=TABS):
    fields = {}
    for kind in tabs[tab]:
        for field in schema(kind.group):
            fields.setdefault(field.name, field)
    return tuple(fields.values())


def optional_fields(tab, *, tabs=TABS):
    """Columns unused by at least one type in this tab."""
    return {field.name for field in fields_for_tab(tab, tabs=tabs)
            if any(field.name not in {entry.name for entry in schema(kind.group)}
                   for kind in tabs[tab])}


def project_row(prefix, item, tab, *, tabs=TABS):
    kind = kind_for(prefix, item, tabs=tabs)
    applicable = {field.name: field for field in schema(kind.group)}
    return {'_kind': kind.label, **{
        field.name: item.get(field.name, applicable[field.name].default) if field.name in applicable else None
        for field in fields_for_tab(tab, tabs=tabs)}}


def plan_edit(prefix, item, changes, tab, defaults, *, tabs=TABS):
    """Convert only within the selected tab; never convert dB to degrees."""
    before = kind_for(prefix, item, tabs=tabs)
    destination = next((kind for kind in tabs[tab]
                        if kind.label == changes.get('_kind', before.label)), None)
    if destination is None:
        raise ValueError('Unsupported filter type in this tab')
    converting = before != destination
    if converting:
        values = deepcopy(defaults[destination.prefix])
        shared = {field.name for field in schema(before.group)} & {
            field.name for field in schema(destination.group)}
        values.update({name: item[name] for name in shared if name in item})
        # IDs are stable across list migration; index ownership belongs to the
        # destination registry and is assigned by the persistence adapter.
        values.update({key: item[key] for key in ('id', 'enabled', 'order') if key in item})
        values.update(dict(destination.overrides))
    else:
        values = deepcopy(item)
    allowed = {field.name for field in schema(destination.group)}
    edits = {key: value for key, value in changes.items() if key != '_kind'}
    if converting:
        source_only = {field.name for field in schema(before.group)} - allowed
        # Native editors submit cumulative changes. Earlier dB edits must not
        # block a later Gain-to-Phase conversion or become degrees.
        edits = {key: value for key, value in edits.items() if key not in source_only}
    if any(key not in allowed and value not in (None, '---') for key, value in edits.items()):
        raise ValueError('This field is not used by the selected filter type')
    return destination, values, {key: value for key, value in edits.items() if key in allowed}, converting


def validated_edit(prefix, item, changes, tab, defaults, nyquist, *, tabs=TABS):
    destination, values, edits, converting = plan_edit(prefix, item, changes, tab, defaults, tabs=tabs)
    fields = schema(destination.group)
    # Validate inherited values too: a type change must not introduce a value
    # that the destination schema cannot accept.
    requested = {field.name: values.get(field.name, field.default) for field in fields}
    requested.update(edits)
    values.update(validate_patch(values, requested, fields, nyquist))
    return destination, values, converting
