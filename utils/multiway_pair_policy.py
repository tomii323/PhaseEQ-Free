"""Physical-output pair EQ ownership, separate from channel adjustment banks."""
from copy import deepcopy

from utils.eq_links import extract_eq, apply_eq, CONFIG_FIELDS, ui_setting_category

POLICY = 'paired-design-v1'


def enabled(pool):
    return (pool or {}).get('sharing_policy') == POLICY


def pairs(routes):
    result = {}
    for key, right in routes.items():
        group, band = key.split(':', 1)
        left = routes.get('Left:' + band)
        if group == 'Right' and left is not None:
            result[left] = right
    return result


def pair_for(number, routes):
    return next(((left, right) for left, right in pairs(routes).items()
                 if number in (left, right)), None)


def linked(pool, pair, category, common):
    if not enabled(pool) or pair is None:
        return False
    value = pool.get('pair_eq_links', {}).get(f'{pair[0]}:{pair[1]}', {}).get(category)
    return bool(common) if value is None and not pool.get('pair_migration') else bool(value and value['enabled'])


def _local_payload(pool, number):
    return pool['outputs'][number - 1].get('phaseeq')


def _replace_category(destination, source, category):
    """Release absent category fields as well as projecting present values."""
    result = deepcopy(destination)
    for key in CONFIG_FIELDS[category]:
        result.setdefault('config', {}).pop(key, None)
    for section in (result.setdefault('ui', {}), result.get('ui_profile', {}).get('state', {})):
        for key in list(section):
            if ui_setting_category(key) == category:
                section.pop(key)
    return apply_eq(result, extract_eq(source, (category,)))


def link_signature(pool):
    return tuple((pair, category, record['enabled'])
                 for pair, categories in sorted(pool.get('pair_eq_links', {}).items())
                 for category, record in sorted(categories.items()))


def transport_payload(payload):
    """Remove legacy link identities before seeding any new-policy editor."""
    if payload is None:
        return None
    result = deepcopy({key: value for key, value in payload.items() if not key.startswith("eq_link")})
    result["eq_link_policy"] = POLICY
    return result


def effective_payload(pool, number, routes, common):
    """Share EQ categories only; target and measurement IO stay destination-owned."""
    payload = deepcopy(_local_payload(pool, number))
    pair = pair_for(number, routes)
    if pair is None:
        return transport_payload(payload) if enabled(pool) else payload
    left = _local_payload(pool, pair[0])
    if left is None:
        from phase_fir_designer import DesignConfig
        from utils.settings_io import build_config_payload
        left = build_config_payload(app_name='PhaseEQ', app_version='', app_author='', schema_version=3,
            config=DesignConfig((payload or {}).get('config', {}).get('sample_rate', 96000), 511),
            ui_payload={}, ui_profile={})
    for category in CONFIG_FIELDS:
        if linked(pool, pair, category, common):
            # With no private source, seed an editable source from the master.
            # Physical measurement assignment remains in the separate input owner.
            payload = _replace_category(payload or deepcopy(left), left, category)
    return transport_payload(payload) if enabled(pool) else payload


def activate(pool, routes, *, common):
    """Snapshot the legacy banks, then seed the current audible configuration."""
    if enabled(pool):
        return deepcopy(pool)
    from utils.multiway_output_channels import effective_output, expand_common, validate_pool
    original = deepcopy(pool)
    result = expand_common(pool, {key: number for key, number in routes.items() if not key.startswith('Sub:')}) if common else deepcopy(pool)
    for key, number in routes.items():
        group, band = key.split(':', 1)
        if group == 'Sub':
            continue
        left = routes.get('Left:' + band, number) if common else number
        effective = effective_output(result, number, common=common, left_number=left)
        output = result['outputs'][number - 1]
        source = effective.get('common_processing', effective) if common else effective
        output['independent'] = deepcopy(effective['settings'])
        output['assets'] = deepcopy(source.get('assets', {}))
        effective_eq = source.get('phaseeq')
        if effective_eq is not None:
            destination = output.get('phaseeq') or deepcopy(effective_eq)
            for category in CONFIG_FIELDS:
                destination = _replace_category(destination, effective_eq, category)
            output['phaseeq'] = destination
    result['version'] = 2
    result['sharing_policy'] = POLICY
    result['sharing_legacy_backup'] = original
    result['pair_eq_links'] = {}
    validate_pool(result)
    return result


def change_link(pool, pair, category, action, *, common, source=None):
    """Build a full candidate before committing; unlink keeps the effective EQ."""
    if not enabled(pool) or category not in CONFIG_FIELDS or action not in ('individual', 'linked', 'restore'):
        raise ValueError('Invalid paired EQ change')
    if pair is None or len(pair) != 2 or pair[0] not in range(1, 12, 2) or pair[1] != pair[0] + 1:
        raise ValueError('Stereo Link requires the opposite channel in the same band')
    from utils.multiway_output_channels import validate_pool
    result = deepcopy(pool)
    bank = result.setdefault('pair_eq_links', {}).setdefault(f'{pair[0]}:{pair[1]}', {})
    previous = bank.get(category, {})
    was_linked = linked(pool, pair, category, common)
    if action == 'linked':
        source = pair[0] if source is None else source
        if source not in pair:
            raise ValueError('採用元は同帯域の左または右を選択してください。')
        if _local_payload(pool, source) is None:
            raise ValueError('採用元のEQがありません。現在の設定を保持しています。')
        if not was_linked or 'before' not in previous:
            previous['before'] = {str(n): deepcopy(_local_payload(pool, n)) for n in pair}
        # Direction selects the initial value; the stable shared owner stays Left.
        for n in pair:
            destination = _local_payload(result, n)
            result['outputs'][n - 1]['phaseeq'] = _replace_category(
                destination or deepcopy(_local_payload(pool, source)), _local_payload(pool, source), category)
        previous['enabled'] = True
    else:
        if action == 'restore' and 'before' not in previous:
            raise ValueError('リンク前の設定がありません。現在の設定を保持しています。')
        for n in pair:
            source = (previous['before'].get(str(n)) if action == 'restore'
                      else effective_payload(pool, n, {f'Left:pair':pair[0], f'Right:pair':pair[1]}, common))
            destination = _local_payload(result, n)
            if source is not None:
                result['outputs'][n - 1]['phaseeq'] = _replace_category(destination or deepcopy(source), source, category)
            elif action == 'restore' and destination is not None:
                # An empty original category must release its generated filters.
                from phase_fir_designer import DesignConfig
                from dataclasses import asdict
                empty = {'config': asdict(DesignConfig(96000, 511)), 'ui': {}, 'io': {}}
                result['outputs'][n - 1]['phaseeq'] = _replace_category(destination, empty, category)
        previous['enabled'] = False
    bank[category] = previous
    validate_pool(result)
    return result


def store_return(pool, number, payload, routes, common):
    """A validated return updates the private payload and selected shared owners."""
    pool['outputs'][number - 1]['phaseeq'] = deepcopy(payload)
    pair = pair_for(number, routes)
    if pair is None or pair[0] == number:
        return
    for category in CONFIG_FIELDS:
        if linked(pool, pair, category, common):
            left = pool['outputs'][pair[0] - 1]
            left['phaseeq'] = _replace_category(left.get('phaseeq') or deepcopy(payload), payload, category)


def validate_policy(pool):
    if pool.get('version') == 2 and not enabled(pool):
        raise ValueError('Output pool version 2 requires its sharing policy')
    if enabled(pool) and pool.get('version') != 2:
        raise ValueError('Paired sharing requires output pool version 2')
    if 'sharing_policy' in pool and pool['sharing_policy'] != POLICY:
        raise ValueError('Unsupported channel sharing policy')
    migration = pool.get('pair_migration')
    if migration is not None:
        if (not isinstance(migration, dict) or migration.get('version') != 1
                or not enabled(pool) or not isinstance(migration.get('legacy_snapshots'), dict)
                or not isinstance(migration.get('source_pool'), dict)
                or 'pair_migration' in migration['source_pool']):
            raise ValueError('Invalid pair migration recovery snapshot')
        from utils.multiway_output_channels import validate_pool
        validate_pool(migration['source_pool'])
        expected = {f'{n}:{n + 1}' for n in range(1, 12, 2)}
        if set(pool.get('pair_eq_links', {})) != expected or any(
                set(record) != set(CONFIG_FIELDS) for record in pool['pair_eq_links'].values()):
            raise ValueError('Migrated pair flags must be explicit for all outputs')
    backup = pool.get('sharing_legacy_backup')
    if backup is not None:
        if not isinstance(backup, dict) or 'sharing_legacy_backup' in backup or enabled(backup):
            raise ValueError('Invalid legacy sharing backup')
        from utils.multiway_output_channels import validate_pool
        validate_pool(backup)
    links = pool.get('pair_eq_links', {})
    if not isinstance(links, dict):
        raise ValueError('Pair EQ links must be an object')
    for key, record in links.items():
        try:
            left, right = map(int, key.split(':'))
        except (ValueError, AttributeError) as exc:
            raise ValueError('Invalid pair link identity') from exc
        if left not in range(1, 12, 2) or right != left + 1 or not isinstance(record, dict) or set(record) - set(CONFIG_FIELDS):
            raise ValueError('Invalid pair link identity/category')
        for value in record.values():
            if not isinstance(value, dict) or type(value.get('enabled')) is not bool:
                raise ValueError('Pair EQ link flag must be boolean')
            if 'before' in value and (not isinstance(value['before'], dict) or set(value['before']) != {str(left), str(right)}):
                raise ValueError('Invalid link recovery snapshot')
            for payload in value.get('before', {}).values():
                if payload is not None and (not isinstance(payload, dict) or not isinstance(payload.get('config'), dict)):
                    raise ValueError('Invalid link recovery EQ payload')


def policy_for_exchange(root):
    from pathlib import Path
    from utils.multiway_output_db import active_revision
    if root is None:
        return False
    path = Path(root).parent.parent / 'databases/multiway_outputs.sqlite3'
    record = active_revision(path)
    return record is not None and enabled(record.payload)
