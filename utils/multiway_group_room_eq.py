"""Left/Right/shared-SUB room curves; base target definitions remain immutable."""
from copy import deepcopy
from functools import lru_cache
import json

from phase_fir_designer.room_eq import normalize_room_eq, apply_room_eq
from utils.sqlite_repository import canonical_json

GROUPS = ('Left', 'Right', 'Sub')


def group_room(pool, group):
    if group not in GROUPS:
        return normalize_room_eq()
    return normalize_room_eq((pool or {}).get('group_room_eq', {}).get(group))


def set_group_room(pool, group, value):
    if group not in GROUPS:
        raise ValueError('Unknown Room EQ group')
    result = deepcopy(pool)
    result.setdefault('group_room_eq', {})[group] = normalize_room_eq(value)
    return result


def validate_rooms(pool):
    rooms = pool.get('group_room_eq', {})
    if not isinstance(rooms, dict) or set(rooms) - set(GROUPS):
        raise ValueError('Invalid Room EQ groups')
    for value in rooms.values():
        normalize_room_eq(value)


@lru_cache(maxsize=24)
def _effective_target(encoded, room_encoded, sample_rate):
    from target_engine.realization import realize_target_definition
    from target_engine.definition import canonical_target_definition
    from utils.settings_io import speaker_response_payload
    definition = json.loads(encoded)
    response = apply_room_eq(realize_target_definition(definition, sample_rate), json.loads(room_encoded))
    return canonical_target_definition(dict(definition,
        materialized_response=speaker_response_payload(response),
        application_gain_db=0., level_db=0.))


def effective_target(definition, pool, group, sample_rate):
    room = group_room(pool, group)
    if definition is None or not room['enabled']:
        return deepcopy(definition)
    return deepcopy(_effective_target(canonical_json(definition), canonical_json(room), int(sample_rate)))


def editor_room_eq(value, *, paired, target_locked):
    """A locked paired Assignment already carries its group correction."""
    return None if paired and target_locked else value
