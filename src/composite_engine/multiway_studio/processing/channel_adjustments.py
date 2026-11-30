"""Channel-owned structural AP requests and shared boundary adjustment keys."""
from copy import deepcopy

STRUCTURAL_CHANNELS = 'structural_phase_channels'


def overlap_state_key(mode, index):
    legacy = {
        '2Way': ('kaiser_overlap_oct',),
        '3Way': ('kaiser_overlap_low_mid_oct', 'kaiser_overlap_mid_high_oct'),
        '3Way+SUB': ('kaiser_overlap_sub_low_oct', 'kaiser_overlap_low_mid_oct', 'kaiser_overlap_mid_high_oct'),
    }
    return legacy[mode][index] if mode in legacy else f'boundary_overlap_{mode}_{index}'


def boundary_shape_keys(mode, index):
    """Reuse the original per-boundary cycles/beta owners in every mode."""
    suffixes = {'2Way': ('',), '3Way': ('_low', '_high'),
                '3Way+SUB': ('_sub_low', '_low_mid', '_mid_high')}
    if mode in suffixes:
        suffix = suffixes[mode][index]
        return f'cycles{suffix}', f'beta{suffix}'
    return f'boundary_cycles_{mode}_{index}', f'boundary_beta_{mode}_{index}'


def structural_state_key(prefix):
    return f'_multiway_structural_request_{prefix}'


def normalize_structural_channels(value):
    if not isinstance(value, dict):
        raise ValueError('Structural AP channel settings must be an object')
    if any(not isinstance(key, str) or not isinstance(enabled, bool) for key, enabled in value.items()):
        raise ValueError('Structural AP channel settings must contain boolean values')
    return dict(value)


def structural_enabled(settings, mode, prefix):
    values = normalize_structural_channels(settings.get(mode, {}).get(STRUCTURAL_CHANNELS, {}))
    return values.get(prefix, bool(settings.get('phase_alignment_auto_structure', False)))


def commit_structural_channels(state, mode, updates):
    """Persist explicit requests without changing the legacy default for other channels."""
    requests = {key.removeprefix('_multiway_structural_request_'): value
                for key, value in updates.items() if key.startswith('_multiway_structural_request_')}
    if not requests:
        return
    settings = deepcopy(state.get('settings', {}))
    conf = settings.setdefault(mode, {})
    values = normalize_structural_channels(conf.get(STRUCTURAL_CHANNELS, {}))
    values.update(requests)
    conf[STRUCTURAL_CHANNELS] = values
    state['settings'] = settings
    state['_alignment_refresh_requested'] = True
