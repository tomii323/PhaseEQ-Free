"""Versioned, UI-independent fixed-output settings and routing contracts."""
from copy import deepcopy
import math
import uuid

FORMAT = 'phaseeq-output-pool'
VERSION = 1
OUTPUT_COUNT = 12
PARAMETERS = dict(enabled=True, gain=0., polarity='Normal (+)', delay=0.,
                  dc_gain_normalize=False, taps=0, memo='', auto_alignment_delay=0.,
                  auto_alignment_measurement_delay_samples=None)


def new_pool():
    return dict(format=FORMAT, version=VERSION, outputs=[
        dict(number=i, output_id=str(uuid.uuid4()), independent=deepcopy(PARAMETERS),
             common=None, source={}, assets={}, phaseeq=None, measurements=None)
        for i in range(1, OUTPUT_COUNT + 1)])


def validate_pool(pool):
    if not isinstance(pool, dict):
        raise ValueError('Output pool must be an object')
    if pool.get('format') != FORMAT or type(pool.get('version')) is not int or pool.get('version') not in (VERSION, 2):
        raise ValueError('Unsupported output pool format/version')
    if 'legacy_review_completed' in pool and type(pool['legacy_review_completed']) is not bool:
        raise ValueError('Legacy review flag must be boolean')
    from utils.multiway_pair_policy import validate_policy
    from utils.multiway_group_room_eq import validate_rooms
    validate_policy(pool)
    validate_rooms(pool)
    outputs = pool.get('outputs', [])
    if not isinstance(outputs, list) or len(outputs) != OUTPUT_COUNT or any(not isinstance(o, dict) for o in outputs) or [o.get('number') for o in outputs] != list(range(1, 13)):
        raise ValueError('Exactly 12 ordered outputs are required')
    if any(type(o['number']) is not int for o in outputs):
        raise ValueError('Output numbers must be integers')
    ids = [o.get('output_id') for o in outputs]
    if any(not isinstance(value, str) or not value.strip() for value in ids) or len(set(ids)) != 12:
        raise ValueError('Output IDs must be unique')
    for output in outputs:
        if not isinstance(output.get('source'), dict) or not isinstance(output.get('assets'), dict):
            raise ValueError('Output sources and assets must be objects')
        history = output.get('shared_sub_history', [])
        if not isinstance(history, list) or any(not isinstance(item, dict) or
                not {'shared_sub', 'shared_sub_processing', 'shared_sub_origin'}.issubset(item) or
                not isinstance(item.get('shared_sub'), dict) for item in history):
            raise ValueError('Invalid shared SUB history')
        for item in [output, *history]:
            if item.get('measurements') is not None:
                from utils.multiway_measurements import _validate_channels
                _validate_channels({output['output_id']: item['measurements']})
            if 'source' in item and not isinstance(item['source'], dict):
                raise ValueError('Invalid shared SUB history source')
            if item.get('shared_sub') is not None and (item.get('shared_sub_origin') not in ('independent', 'common') or
                    not isinstance(item.get('shared_sub_processing'), dict)):
                raise ValueError('Invalid shared SUB source')
        sources = (output, output.get('common_processing'), output.get('shared_sub_processing'),
                   *(item['shared_sub_processing'] for item in history))
        for source in sources:
            if source is None:
                continue
            if not isinstance(source, dict) or not isinstance(source.get('assets'), dict):
                raise ValueError('Output processing source must contain assets')
            for kind, values in source['assets'].items():
                if kind not in ('iir', 'additional_fir', 'legacy_firs'):
                    raise ValueError('Unsupported output asset type')
                assets = values if kind == 'legacy_firs' else [values]
                if not isinstance(assets, list) or any(not isinstance(asset, dict) or not isinstance(asset.get('name'), str) or not isinstance(asset.get('data'), str) for asset in assets):
                    raise ValueError('Invalid output asset')
                import base64
                import binascii
                for asset in assets:
                    try:
                        base64.b64decode(asset['data'], validate=True)
                    except binascii.Error as exc:
                        raise ValueError('Invalid output asset data') from exc
            if source.get('phaseeq') is not None and (not isinstance(source['phaseeq'], dict) or not isinstance(source['phaseeq'].get('config'), dict)):
                raise ValueError('Invalid output EQ editing source')
        settings_entries = [(key, output.get(key)) for key in ('independent', 'common', 'shared_sub')]
        settings_entries.extend(('shared_sub', item['shared_sub']) for item in history)
        for key, settings in settings_entries:
            if settings is None and key != 'independent':
                continue
            if not isinstance(settings, dict):
                raise ValueError('Output settings must be an object')
            if not set(PARAMETERS).issubset(settings):
                raise ValueError('Incomplete output settings')
            for field in ('gain', 'delay', 'taps', 'auto_alignment_delay'):
                value = settings.get(field, PARAMETERS[field])
                if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
                    raise ValueError('Output numeric value must be finite')
            if settings.get('taps', 0) < 0 or settings.get('taps', 0) != int(settings.get('taps', 0)):
                raise ValueError('Output taps must be a nonnegative integer')
            if settings.get('polarity', 'Normal (+)') not in ('Normal (+)', 'Invert (-)'):
                raise ValueError('Invalid output polarity')
            if not isinstance(settings.get('memo', ''), str):
                raise ValueError('Output memo must be text')
            for field in ('enabled', 'dc_gain_normalize'):
                if not isinstance(settings[field], bool):
                    raise ValueError('Output flags must be boolean')
            if 'auto_alignment_allpass' in settings:
                from utils.multiway_output_alignment import validate_sections
                validate_sections(settings['auto_alignment_allpass'])
            measured = settings['auto_alignment_measurement_delay_samples']
            if measured is not None and (isinstance(measured, bool) or not isinstance(measured, (int, float)) or not math.isfinite(measured)):
                raise ValueError('Measurement delay must be finite or absent')
    return pool


def validate_routes(routes, required):
    if set(routes) != set(required):
        raise ValueError('Every active Way must have an explicit output assignment')
    values = list(routes.values())
    if any(isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 12 for n in values):
        raise ValueError('Output assignment must be between 1 and 12')
    if len(set(values)) != len(values):
        raise ValueError('An output cannot be assigned to multiple active Ways')


def route_key(group, band):
    return f'{group}:{band}'


def expand_common(pool, routes):
    """Seed a common owner from Left once; retain both independent originals."""
    result = deepcopy(pool)
    for key, number in routes.items():
        group, band = key.split(':', 1)
        if group == 'Right':
            left = routes.get(route_key('Left', band))
            if left is None:
                raise ValueError('Common output requires a Left reference')
            source = result['outputs'][left - 1]
            if source['common'] is None:
                source['common'] = deepcopy(source['independent'])
            common_source(source)
        elif group != 'Right' and result['outputs'][number - 1]['common'] is None:
            source = result['outputs'][number - 1]
            source['common'] = deepcopy(source['independent'])
            common_source(source)
    return result


def common_source(output):
    """Common editing has its own sources, retaining both independent originals."""
    return output.setdefault('common_processing', {
        key: deepcopy(output.get(key)) for key in ('assets', 'phaseeq')})


def processing_source(output, common=False, *, kind=None):
    if kind == 'shared_sub':
        return output['shared_sub_processing']
    return common_source(output) if kind == 'common' or (kind is None and common) else output


def effective_output(pool, number, *, common=False, left_number=None, validated=False, kind=None):
    if not validated:
        validate_pool(pool)
    physical = pool['outputs'][number - 1]
    owner = pool['outputs'][(left_number or number) - 1] if common else physical
    result = deepcopy(owner)
    result['settings'] = deepcopy(owner[kind]) if kind else (deepcopy(owner.get('common') or owner['independent']) if common else deepcopy(owner['independent']))
    result['output_id'] = physical['output_id']
    result['number'] = number
    return result


def retained_routes(existing, required):
    """Keep existing physical assignments; new Ways remain explicitly unassigned."""
    return {key: existing.get(key) for key in required}


def inherit_routes(stored, mode, required, previous=None):
    """Keep existing roles on expansion; new roles require an explicit choice."""
    if mode in stored:
        return retained_routes(stored[mode], required)
    source = stored.get(previous, {}) if previous else {}
    return retained_routes(source, required)
