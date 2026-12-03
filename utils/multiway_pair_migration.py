"""Read-only legacy resolution and immutable physical-pair migration plans."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3

from utils.eq_links import EQLinks, CONFIG_FIELDS
from utils.multiway_pair_policy import (
    activate, enabled, pairs, change_link, _replace_category, linked,
)
from utils.multiway_output_channels import validate_pool


def read_legacy_snapshots(root):
    """Never create, normalize or write the legacy link database."""
    path = Path(root) / 'eq_links.sqlite3'
    if not path.is_file():
        return {}
    try:
        with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as db:
            return {scope: json.loads(raw) for scope, raw in db.execute(
                'SELECT scope, snapshot FROM eq_links') if not scope.startswith('paired:')}
    except sqlite3.Error as exc:
        raise ValueError('旧リンクDBを読み込めません。元のDBは保持しています。') from exc


def _resolve(output, payload, snapshots, current_scope):
    source = output.get('source', {})
    origin = f"{source.get('system_id', '')}:{source.get('sample_rate_hz', '')}"
    # Physical-output identity takes precedence. Imported identities are only
    # consulted in their recorded source System, never an unrelated System.
    candidates = [(current_scope, output['output_id']), (origin, source.get('channel_id'))]
    for scope, channel in candidates:
        snapshot = snapshots.get(scope)
        if snapshot and channel in snapshot.get('channels', {}):
            model = EQLinks(snapshot)
            if payload is None:
                from phase_fir_designer import DesignConfig
                from utils.settings_io import build_config_payload
                # DB-only EQ still needs the normal restore envelope.
                payload = build_config_payload(
                    app_name='PhaseEQ', app_version='', app_author='', schema_version=3,
                    config=DesignConfig(source.get('sample_rate_hz', 96000), 511),
                    ui_payload={}, ui_profile={})
            return model.effective(channel, payload), (scope, channel), model
    if payload is None:
        return None, None, None
    if 'eq_links' in payload:
        model = EQLinks(payload['eq_links'])
        channel = payload.get('eq_link_channel')
        if channel not in model.channels:
            raise ValueError('旧リンクの採用元を取得できません。設定を保持して移行を停止しました。')
        return model.effective(channel, payload), ('embedded', channel), model
    return deepcopy(payload), None, None


def migrate(pool, routes, *, common, snapshots=None, current_scope=''):
    """Materialize effective categories first, preserving the untouched source.

    The caller owns persistence. A failed plan leaves both draft and DB intact.
    Explicit flags freeze the old mode-dependent defaults exactly once.
    """
    validate_pool(pool)
    if pool.get('pair_migration', {}).get('version') == 1:
        return deepcopy(pool)
    snapshots = deepcopy(snapshots or {})
    for snapshot in snapshots.values():
        EQLinks(snapshot)
    original = deepcopy(pool)
    result = activate(pool, routes, common=common)
    resolved = {}
    for output in result['outputs']:
        value, identity, model = _resolve(output, output.get('phaseeq'), snapshots, current_scope)
        if value is not None and not enabled(pool):
            output['phaseeq'] = value
        resolved[output['number']] = (identity, model)
        if not enabled(pool):
            dedicated = output.get('shared_sub_processing')
            if dedicated is not None:
                value, _, _ = _resolve(output, dedicated.get('phaseeq'), snapshots, current_scope)
                if value is not None:
                    dedicated['phaseeq'] = value
    active_pairs = set(pairs(routes).items())
    records = result.setdefault('pair_eq_links', {})
    report = []
    for left in range(1, 12, 2):
        pair = left, left + 1
        bank = records.setdefault(f'{left}:{left + 1}', {})
        for category in CONFIG_FIELDS:
            old_enabled = linked(pool, pair, category, common) if enabled(pool) else common and pair in active_pairs
            a, model = resolved[left]
            b, other_model = resolved[left + 1]
            matching = False
            if (not enabled(pool) and a and b and a[0] == b[0] and model is not None
                    and other_model is not None and model.snapshot() == other_model.snapshot()):
                group = model.channels[a[1]]['group']
                matching = bool(group and model.channels[b[1]]['group'] == group
                                and category in model.groups[group]['categories'])
            on = bool(old_enabled or matching)
            bank.setdefault(category, {'enabled': on})
            report.append({'outputs': list(pair), 'category': category, 'enabled': bank[category]['enabled']})
    # Keep current common-bank values audible: old generic ownership is applied
    # before the canonical Left source is projected, including cross-band groups.
    result['pair_migration'] = {'version': 1, 'source_pool': original,
        'legacy_snapshots': snapshots, 'links': report,
        'scope': current_scope}
    validate_pool(result)
    return result


def plan_change(pool, pair, category, action, *, common, source=None):
    return {'baseline': deepcopy(pool), 'pair': tuple(pair), 'category': category,
            'action': action, 'common': common,
            'successor': change_link(pool, pair, category, action, common=common, source=source)}


def commit_change(pool, plan, *, approved):
    if not approved:
        return deepcopy(pool)
    if pool != plan['baseline']:
        raise ValueError('確認中に設定が変更されました。最新の設定でやり直してください。')
    validate_pool(plan['successor'])
    return deepcopy(plan['successor'])
