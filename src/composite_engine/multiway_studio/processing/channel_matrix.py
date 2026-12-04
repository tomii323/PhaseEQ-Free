"""Channel matrix projection and validated edits; no UI or coefficient generation."""
from dataclasses import dataclass, replace
import math

from crossover_engine.bank import MODE_BANDS
from crossover_engine.reset import boundary_frequency_keys
from fir_design_common.kaiser import KAISER_CYCLES_MIN, KAISER_CYCLES_MAX, KAISER_BETA_MIN, KAISER_BETA_MAX
from .crossover_controls import method_state_key, target_state_key, acoustic_target_allowed


@dataclass(frozen=True)
class CellTarget:
    key: str
    kind: str
    value: object
    boundary: int | None = None
    options: tuple = ()
    minimum: float | None = None
    maximum: float | None = None
    integer: bool = False
    polarity_checkbox: bool = False
    disabled: bool = False
    allow_empty: bool = False


def cell_value(state, target):
    """Project legacy stored polarity into a checkbox without changing storage."""
    value = state.get(target.key, target.value)
    return value == 'Invert (-)' if target.polarity_checkbox and isinstance(value, str) else value


def shared_cell_groups(bindings):
    """Give the editor explicit aliases of one setting, without exposing keys."""
    groups = {}
    for (row, column), target in bindings.items():
        groups.setdefault(target.key, []).append((row, column))
    return [cells for cells in groups.values() if len(cells) > 1]


def project_matrix(state, specs, *, mode, frequencies, methods, targets, sample_rate, method_options, adjustments=False, fir_enabled=False, structural_sections=None, include_metadata=False, fir_capabilities=None):
    """Map repeated boundary cells to one shared owner, retaining channel keys."""
    fields = ('enabled', 'gain', 'polarity', 'delay', 'hp_frequency', 'hp_method',
              'hp_target', 'lp_frequency', 'lp_method', 'lp_target')
    if adjustments:
        fields += ('delay_ms', 'delay_cm', 'lr2_polarity', 'hp_overlap', 'lp_overlap',
                   'taps', 'ap_enabled', 'ap_low', 'ap_high')
        fields += ('hp_cycles', 'hp_beta', 'lp_cycles', 'lp_beta', 'auto_crop')
    rows = [dict(function=field) for field in fields]
    if include_metadata:
        fields += ('name', 'group', 'dc_gain_normalize', 'memo')
        rows = [dict(function=field) for field in fields]
    bindings = {}
    bands = MODE_BANDS[mode]
    from .fir_state import bands_requiring_split_fir
    split_fir_required = bool(bands_requiring_split_fir(bands, [
        'Through' if targets[i] else method for i, method in enumerate(methods)
    ])) if adjustments and fir_enabled else False
    frequency_keys = boundary_frequency_keys(mode, len(frequencies))
    for column, (band, prefix, _name) in enumerate(specs):
        column_key = f'channel_{column}'
        cells = {
            'enabled': CellTarget(f'{prefix}_enabled', 'checkbox', state.get(f'{prefix}_enabled', True)),
            'gain': CellTarget(f'{prefix}_gain', 'number', state.get(f'{prefix}_gain', 0.0)),
            'polarity': CellTarget(f'{prefix}_polarity', 'checkbox', state.get(f'{prefix}_polarity', 'Normal (+)') == 'Invert (-)', polarity_checkbox=True),
            'delay': CellTarget(f'{prefix}_delay', 'number', state.get(f'{prefix}_delay', 0.0)),
        }
        if include_metadata:
            cells.update({
                'name': CellTarget(f'{prefix}_name', 'text', state.get(f'{prefix}_name', _name)),
                'group': CellTarget(f'{prefix}_group', 'text', state.get(f'{prefix}_group', 'Main')),
                'memo': CellTarget(f'{prefix}_memo', 'text', state.get(f'{prefix}_memo', ''), allow_empty=True),
                'dc_gain_normalize': CellTarget(f'{prefix}_dc_gain_normalize', 'checkbox', bool(state.get(f'{prefix}_dc_gain_normalize', False)),
                                                disabled=not (fir_capabilities or {}).get(prefix, False)),
            })
        if adjustments:
            from .channel_adjustments import structural_state_key, structural_enabled
            mode_settings = state.get('settings', {}).get(mode, {})
            if split_fir_required:
                cells['auto_crop'] = CellTarget('auto_crop', 'checkbox', bool(state.get('auto_crop', False)))
            cells['lr2_polarity'] = CellTarget(f'composite_studio_{mode}_lr2_auto_polarity',
                'checkbox', state.get(f'composite_studio_{mode}_lr2_auto_polarity', True)) if 'LR2' in methods else None
            if fir_enabled:
                from .design_response import ir_length_for_frequency_resolution
                crop_key = f'{prefix}_taps' if prefix in state.get('_output_pool_owners', {}) else f'{band}_crop'
                cells['taps'] = CellTarget(crop_key, 'number', state.get(crop_key, mode_settings.get('crop_lens', {}).get(band, 0)),
                    minimum=0, maximum=max(ir_length_for_frequency_resolution(sample_rate), 262143), integer=True)
            if (structural_sections or {}).get(band):
                value = structural_enabled(state.get('settings', {}), mode, prefix)
                cells['ap_enabled'] = CellTarget(structural_state_key(prefix), 'checkbox', value)
        band_index = bands.index(band)
        for side, index in (('hp', band_index - 1), ('lp', band_index)):
            if 0 <= index < len(frequencies):
                if adjustments and fir_enabled and methods[index] == 'Kaiser FIR':
                    from .channel_adjustments import boundary_shape_keys
                    cycles_key, beta_key = boundary_shape_keys(mode, index)
                    cells[f'{side}_cycles'] = CellTarget(cycles_key, 'number', float(state.get(cycles_key, mode_settings.get('cycles', 5.3))), index,
                        minimum=KAISER_CYCLES_MIN, maximum=KAISER_CYCLES_MAX)
                    cells[f'{side}_beta'] = CellTarget(beta_key, 'number', float(state.get(beta_key, mode_settings.get('beta', 12.0))), index,
                        minimum=KAISER_BETA_MIN, maximum=KAISER_BETA_MAX)
                if adjustments and methods[index] in ('Kaiser FIR', 'Linear-phase LR2 FIR', 'Linear-phase LR4 FIR'):
                    from .channel_adjustments import overlap_state_key
                    overlap_key = overlap_state_key(mode, index)
                    cells[f'{side}_overlap'] = CellTarget(overlap_key, 'number', float(state.get(overlap_key, 0.0)), index, minimum=-1., maximum=1.)
                cells[f'{side}_frequency'] = CellTarget(frequency_keys[index], 'number', frequencies[index], index, minimum=10, maximum=sample_rate // 2 - 1)
                cells[f'{side}_method'] = CellTarget(method_state_key(mode, index), 'selectbox', methods[index], index, tuple(method_options))
                cells[f'{side}_target'] = CellTarget(target_state_key(mode, index), 'checkbox', targets[index], index)
        for row, field in enumerate(fields):
            target = cells.get(field)
            if adjustments and field in ('delay_ms', 'delay_cm', 'ap_low', 'ap_high'):
                rows[row][column_key] = ''  # Updated independently of editable input identity.
            else:
                rows[row][column_key] = target.value if target else None
            if target is not None:
                # Unsupported target switches remain visible but cannot be enabled.
                if field.endswith('_target') and not acoustic_target_allowed(methods[target.boundary]):
                    target = replace(target, disabled=True)
                bindings[(row, column_key)] = target
    return rows, bindings


def validated_updates(edits, bindings, *, state, frequencies, frequency_keys):
    """Validate the complete event before returning updates; reject stale cells."""
    updates = {}
    new_frequencies = list(frequencies)
    for row, changes in edits.items():
        for column, value in changes.items():
            target = bindings.get((int(row), column))
            if target is None or value == target.value:
                continue
            if target.disabled:
                raise ValueError('disabled')
            # The grid emits cumulative edits. A prior event may already have
            # committed some cells while a following keystroke was in flight.
            if cell_value(state, target) == value:
                continue
            if cell_value(state, target) != target.value:
                raise ValueError('stale')
            if target.kind == 'number':
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                    raise ValueError('number')
                if target.minimum is not None and not target.minimum <= value <= target.maximum:
                    raise ValueError('frequency')
                if target.integer or target.key in frequency_keys:
                    if value != round(value):
                        raise ValueError('frequency')
                    value = int(value)
                    if target.key in frequency_keys:
                        new_frequencies[target.boundary] = value
            elif target.kind == 'checkbox':
                if not isinstance(value, bool):
                    raise ValueError('boolean')
            elif target.kind == 'text':
                if not isinstance(value, str) or (not target.allow_empty and not value.strip()):
                    raise ValueError('identity')
            elif value not in target.options:
                raise ValueError('option')
            if target.polarity_checkbox:
                value = 'Invert (-)' if value else 'Normal (+)'
            if target.key in updates and updates[target.key] != value:
                raise ValueError('conflict')
            updates[target.key] = value
    if any(a >= b for a, b in zip(new_frequencies, new_frequencies[1:])):
        raise ValueError('frequency_order')
    return updates


def validate_channel_identities(state, updates, bindings):
    """Reject duplicate identities before the parent can stop rendering editors."""
    merged = {**state, **updates}
    prefixes = {target.key[:-5] for target in bindings.values() if target.kind == 'text' and target.key.endswith('_name')}
    identities = []
    for prefix in prefixes:
        if not merged.get(f'{prefix}_enabled', True):
            continue
        name = str(merged.get(f'{prefix}_name', '')).strip()
        group = str(merged.get(f'{prefix}_group', '')).strip()
        if not name or not group:
            raise ValueError('identity')
        identities.append((group, name))
    if len(identities) != len(set(identities)):
        raise ValueError('identity')
