"""Pure, versioned topology-to-output presets; output settings stay physical."""
from copy import deepcopy

from crossover_engine.bank import MODE_BANDS
from utils.multiway_output_channels import route_key, validate_routes

PRESET_VERSION = 1
ROLE_FIRST_OUTPUT = {'Hi':1, 'MidHi':3, 'MidLow':5, 'Low':7, 'SUB':9, 'Mid':11}
# Current topology names are DSP identities, separate from stable storage roles.
MODE_ROLES = {
    'Fullrange': {'Fullrange':'MidLow'},
    '2Way': {'High':'Hi', 'Low':'MidLow'},
    '3Way': {'High':'Hi', 'Mid':'MidHi', 'Low':'MidLow'},
    '4Way': {'High':'Hi', 'High-Mid':'MidHi', 'Low-Mid':'MidLow', 'Low':'Low'},
}


def band_roles(mode):
    base = mode.removesuffix('+SUB')
    roles = dict(MODE_ROLES[base])
    if mode.endswith('+SUB'):
        roles['SUB'] = 'SUB'
    if set(roles) != set(MODE_BANDS[mode]):
        raise ValueError('Incomplete topology role preset')
    return roles


def preset_routes(mode, channel_specs, available):
    roles = band_roles(mode)
    routes = {}
    for band, group in channel_specs:
        if band not in roles or group not in ('Left', 'Right', 'Main', 'Sub') or group == 'Sub' and band != 'SUB':
            raise ValueError('Unsupported preset channel role')
        routes[route_key(group, band)] = ROLE_FIRST_OUTPUT[roles[band]] + (group == 'Right')
    if len(routes) != len(channel_specs):
        raise ValueError('Duplicate preset channel role')
    validate_routes(routes, [route_key(group, band) for band, group in channel_specs])
    if any(number not in available for number in routes.values()):
        raise ValueError('Preset exceeds the available outputs')
    return routes


def apply_preset(settings, mode, channel_specs, available):
    """Return a copy, retaining the first legacy routing before replacement."""
    versions = settings.get('output_route_preset_versions', {})
    if not isinstance(versions, dict):
        raise ValueError('Invalid output routing preset versions')
    version = versions.get(mode, 0)
    if type(version) is not int or not 0 <= version <= PRESET_VERSION:
        raise ValueError('Unsupported output routing preset version')
    routes = preset_routes(mode, channel_specs, available)
    result = dict(settings)
    stored = dict(settings.get('output_routes', {}))
    result['output_routes'] = stored
    previous = stored.get(mode)
    if version == 0 and previous and previous != routes:
        legacy = dict(settings.get('output_route_legacy', {}))
        legacy.setdefault(mode, deepcopy(previous))
        result['output_route_legacy'] = legacy
    stored[mode] = routes
    result['output_route_preset_versions'] = dict(versions, **{mode: PRESET_VERSION})
    return result, routes


def topology_specs(mode, *, shared_sub=False):
    return [(band, group) for band in reversed(MODE_BANDS[mode])
            for group in (('Sub',) if shared_sub and band == 'SUB' else ('Left', 'Right'))]


def migration_selections(system, routes):
    """Match legacy roles to active preset slots, keeping unmatched slots intact."""
    roles = band_roles(system.mode)
    candidates = {}
    for channel in system.channels:
        if channel.band not in roles:
            continue
        identity = (roles[channel.band], channel.group)
        if identity in candidates:
            raise ValueError('Ambiguous legacy channel role')
        candidates[identity] = channel
    selections = []
    for destination, number in routes.items():
        group, _band = destination.split(':', 1)
        role = next(role for role, first in ROLE_FIRST_OUTPUT.items() if number in (first, first + 1))
        channel = candidates.get((role, group))
        if channel is None:
            channel = candidates.get((role, 'Sub' if role == 'SUB' else 'Main'))
        if channel is None and role == 'SUB':
            channel = candidates.get((role, 'Main'))
        if channel is None and group in ('Main', 'Sub'):
            channel = candidates.get((role, 'Left'))
        if channel is not None:
            selections.append((number, channel, system))
    return selections
