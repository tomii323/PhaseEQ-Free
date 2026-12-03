"""Explicit compatibility switch and compact same-band EQ link cells."""
from copy import deepcopy

from utils.multiway_pair_policy import enabled, pairs, linked
from utils.ui_localization import display_text as tr


def invalidate(state):
    for key in ('_output_pool_projected', '_multiway_matrix_projection_all',
                '_output_pool_measurements_restored', 'last_conf_signature'):
        state.pop(key, None)
    state['composite_studio_result_stale'] = True


def ensure_policy(state, routes, *, common, root, scope):
    """Resolve legacy ownership before projection, graphs or Exchange sending."""
    from utils.multiway_pair_migration import migrate, read_legacy_snapshots
    pool = state.get('_output_pool_draft')
    context = (scope, tuple(sorted(routes.items())))
    if state.get('_pair_control_context') != context:
        state.pop('_pair_pending', None)
    state['_pair_control_context'] = context
    if pool is not None and not pool.get('pair_migration'):
        snapshots = read_legacy_snapshots(root)
        candidate = migrate(pool, routes, common=common, snapshots=snapshots, current_scope=scope)
        state['_output_pool_draft'] = candidate
        state['_pair_migration_notice'] = {'revision': state.get('_output_pool_revision', 0)}
        invalidate(state)


def render_policy_controls(state, routes, *, common, help_host=None):
    import streamlit as st
    pool = state.get('_output_pool_draft')
    if pool is None:
        return
    notice = state.get('_pair_migration_notice')
    if notice and notice['revision'] != state.get('_output_pool_revision', 0):
        state.pop('_pair_migration_notice', None)
        notice = None
    if notice:
        st.info(tr('左右EQリンクを新方式へ自動移行しました。旧設定は退避しています。内容を確認し「保存して有効にする」で保存してください。'))
    def render_help_controls():
        st.caption(tr('IIR・FIRはそれぞれ一覧のチェックでリンクを開始し、チェックを外すと現在の該当EQを左右に残して解除します。同帯域の左右だけが対象で、開始時は採用元を選び、反対側のEQを置き換える前に確認します。'))
        st.caption(tr('「リンク前に戻す」は退避した該当EQへ戻します。音量・極性・ディレー・測定入力・ターゲット・室内音響補正はリンクしません。左右で異なるターゲットへ自動設計する場合は、先にEQリンクを解除してください。'))
        for left, right in pairs(routes).items():
            band = next(key.split(':', 1)[1] for key, number in routes.items()
                        if number == left and key.startswith('Left:'))
            for category in ('iir', 'fir'):
                if 'before' not in pool.get('pair_eq_links', {}).get(f'{left}:{right}', {}).get(category, {}):
                    continue
                if st.button(f'{band} · ' + tr(f'{category.upper()}リンク前に戻す'), key=f'_pair_restore_{category}_{left}_{right}'):
                    collect_link_changes(state, {f'_pair_eq_{category}_{left}_{right}': 'restore'})
                    st.rerun()
    if help_host is not None:
        with help_host:
            render_help_controls()
    else:
        with st.expander(tr('左右EQリンクの使い方'), expanded=False):
            render_help_controls()
    pending = state.get('_pair_pending')
    if pending is None:
        return

    @st.dialog(tr('左右EQリンクの確認'), dismissible=False)
    def confirm():
        from utils.multiway_pair_migration import plan_change, commit_change
        pair, category, action = pending['pair'], pending['category'], pending['action']
        band = next((key.split(':', 1)[1] for key, number in routes.items()
                     if number == pair[0] and key.startswith('Left:')), '')
        st.write(f"{band} · {category.upper()} EQ · CH{pair[0]} / CH{pair[1]}")
        source = pair[0]
        if action == 'linked':
            source = st.radio(tr('採用元のEQ'), list(pair),
                format_func=lambda n: tr('左を採用（左 → 右）') if n == pair[0] else tr('右を採用（右 → 左）'),
                key='_pair_source')
            st.warning(tr('反対側の該当EQを置き換えます。置換前の左右EQは退避し、「リンク前に戻す」で選び直せます。'))
            label = tr('置き換えてリンク開始')
        else:
            st.warning(tr('左右の該当EQをリンク開始前の設定に戻します。現在のEQから変更されます。'))
            label = tr('リンク前のEQへ戻す')
        ok, cancel = st.columns(2)
        if ok.button(label, key='_pair_confirm', type='primary'):
            try:
                plan = plan_change(pending['baseline'], pair, category, action, common=pending['common'], source=source)
                state['_output_pool_draft'] = commit_change(state['_output_pool_draft'], plan, approved=True)
            except ValueError as exc:
                st.error(tr(str(exc)))
            else:
                state.pop('_pair_pending', None)
                invalidate(state)
                st.rerun()
        if cancel.button(tr('キャンセル'), key='_pair_cancel'):
            state.pop('_pair_pending', None)
            invalidate(state)
            st.rerun()
    confirm()


def link_bindings(state, specs):
    from composite_engine.multiway_studio.processing.channel_matrix import CellTarget
    pool = state.get('_output_pool_draft')
    if pool is None:
        return {}, {}
    owners = state.get('_output_pool_owners', {})
    routes = {f"{owners[prefix]['group']}:{band}": owners[prefix]['number']
              for band, prefix, _label in specs if prefix in owners}
    common = state.get('_output_pool_link_mode') == 'common'
    active = pairs(routes)
    cells, references = {}, {}
    for category in ('iir', 'fir'):
        for index, (_band, prefix, _name) in enumerate(specs):
            number = state.get(prefix + '_output_number')
            pair = next(((left, right) for left, right in active.items() if number in (left, right)), None)
            if pair is None:
                continue
            if not enabled(pool):
                key = f'_pair_legacy_{category}_{number}'
                cells[(category, index)] = CellTarget(key, 'selectbox', 'legacy',
                                                     options=('legacy',), disabled=True)
                references[(category, index)] = tr('従来方式')
                continue
            key = (f'_pair_eq_{category}_{pair[0]}_{pair[1]}' if number == pair[0]
                   else f'_pair_reference_{category}_{pair[0]}_{pair[1]}')
            value = 'linked' if linked(pool, pair, category, common) else 'individual'
            state[key] = value == 'linked'
            cells[(category, index)] = CellTarget(key, 'checkbox', state[key], disabled=number != pair[0])
            if number != pair[0]:
                references[(category, index)] = '←' if value == 'linked' else tr('個別')
    return cells, references


def collect_link_changes(state, updates):
    from utils.multiway_pair_migration import plan_change, commit_change
    pool = state.get('_output_pool_draft')
    if not enabled(pool):
        return
    changes = [(key, value) for key, value in updates.items() if key.startswith('_pair_eq_')]
    if len(changes) > 1:
        raise ValueError('EQリンクは1項目ずつ変更してください。')
    for key, action in changes:
        _, _, _, category, left, right = key.split('_')
        if isinstance(action, bool):
            action = 'linked' if action else 'individual'
        pair = int(left), int(right)
        common = state.get('_output_pool_link_mode') == 'common'
        if action in ('linked', 'restore'):
            state['_pair_pending'] = dict(baseline=deepcopy(pool), pair=pair,
                category=category, action=action, common=common)
            state.pop('_pair_source', None)
        else:
            plan = plan_change(pool, pair, category, action, common=common)
            state['_output_pool_draft'] = commit_change(pool, plan, approved=True)
        invalidate(state)
