"""Streamlit projection of EQ ownership; DSP and persistence use EQLinks."""
from __future__ import annotations

from utils.ui_localization import ui_message, display_text

from contextlib import contextmanager, nullcontext
from copy import deepcopy

from utils.eq_links import EQLinks, SHARED_CATEGORIES, extract_eq, transaction, standalone_payload
from utils.link_change import commit_change, RestoreChange


def require_context(state, assignment):
    scope, channel, _ = channel_context(state, None, assignment)
    if state.get("_stereo_context") != (scope, channel):
        raise ValueError("編集対象とEQの所有者が一致しません。保存・返却を停止しました。")


def restore_context(state, root, assignment, payload, apply, *, draft=False):
    """Resolve ownership before one projection; keep DB and state on failure.

    Drafts contain the EQ snapshot captured with their edits. A different live
    owner must be reconciled explicitly, never overwritten by an old draft.
    Channel inputs and crossover conditions remain in the destination payload.
    """
    from utils.session_state_transaction import snapshot_session_state, rollback_session_state

    previous = snapshot_session_state(state)
    if assignment is not None:
        state['_stereo_pair_hint'] = ((assignment.system_id, assignment.channel_id)
            if payload.get('eq_link_policy') == 'paired-design-v1' else None)
    scope, channel, options = channel_context(state, root, assignment)
    base = clean_payload(payload)
    conflict = state.get("_stereo_conflicts", {}).get((scope, channel)) if assignment is not None else None
    boundary = nullcontext(None) if assignment is None else model_for(state, root, scope)
    try:
        with boundary as model:
            if model is None:
                effective, expected = base, None
            else:
                selected = payload.get("eq_link_channel")
                if selected is not None and selected != channel:
                    raise ValueError("復帰先と保存EQのチャンネルが一致しません。")
                existed = channel in model.channels
                model.ensure(channel, base)
                if state.get('_stereo_pair_policy') and not draft:
                    # A validated Assignment carries the current physical-pair EQ.
                    # Retain legacy scopes; refresh only this independent editor owner.
                    model.channels[channel]['local'] = extract_eq(base)
                if draft and existed and conflict is None:
                    baseline = EQLinks(payload["eq_links"]) if "eq_links" in payload else None
                    unchanged = (baseline is not None and channel in baseline.channels
                                 and baseline.projection_token(channel) == model.projection_token(channel))
                    if not unchanged and extract_eq(base) != extract_eq(model.effective(channel, base)):
                        raise ValueError("保存後に復帰先のEQが変更されています。Draftを保持して切替を停止しました。")
                    # Local edits belong to this channel. Shared categories are
                    # resolved below from the current group, never overwritten.
                    model.channels[channel]["local"] = extract_eq(base)
                # An already recorded conflict must remain reviewable in its
                # own editor. It is displayed without writing it to the DB.
                effective = clean_payload(conflict) if conflict is not None else model.effective(channel, base)
                expected = model.projection_token(channel)
            result = apply(effective)
            state.pop("_stereo_loaded_payload", None)
            for key in ("_stereo_conflict", "_stereo_refresh_projection", "_stereo_pending_change",
                        "_stereo_links", "_stereo_channel", "_stereo_channel_selector", "_stereo_channel_payloads"):
                state.pop(key, None)
            state["_stereo_context"] = (scope, channel)
            if conflict is not None:
                state["_stereo_conflict"] = deepcopy(conflict)
            state["_stereo_live_payload"] = deepcopy(effective)
            state["_stereo_options"] = options
            if model is None:
                state.pop("_stereo_expected", None)
                state.pop("_stereo_applied_payload", None)
            else:
                state["_stereo_expected"] = expected
                state["_stereo_applied_payload"] = deepcopy(effective)
        return result
    except Exception:
        rollback_session_state(state, previous)
        raise


def channel_context(state, root, assignment, assignments=()):
    if assignment is None:
        state.pop('_stereo_pair_policy', None)
        return "standalone", "standalone", {"standalone": "Standalone"}
    options = {item.channel_id: f"{item.group} / {item.channel_name} ({item.way})" for item in assignments}
    options[assignment.channel_id] = f"{assignment.group} / {assignment.channel_name} ({assignment.way})"
    if root is not None:
        from utils.multiway_pair_policy import policy_for_exchange
        state['_stereo_pair_policy'] = (policy_for_exchange(root) or
            state.get('_stereo_pair_hint') == (assignment.system_id, assignment.channel_id))
    scope = f"{assignment.system_id}:{assignment.sample_rate_hz}"
    if state.get('_stereo_pair_policy'):
        scope = 'paired:' + scope
    return scope, assignment.channel_id, options


@contextmanager
def model_for(state, root, scope):
    if scope == "standalone":
        raise ValueError("Stereo Link is unavailable in standalone mode")
    with transaction(root, scope) as model:
        yield model


def prepare(state, root, assignment, assignments, default_payload, apply):
    scope, channel, options = channel_context(state, root, assignment, assignments)
    loaded = state.pop("_stereo_loaded_payload", None)
    same_owner = state.get("_stereo_context") == (scope, channel)
    payload = loaded or (state.get("_stereo_live_payload") if same_owner else None) or default_payload
    if assignment is None:
        effective = standalone_payload(payload)
        if extract_eq(effective) != extract_eq(payload) or state.get("_stereo_context") != (scope, channel):
            apply(effective)
        for key in ("_stereo_links", "_stereo_channel", "_stereo_channel_selector", "_stereo_channel_payloads"):
            state.pop(key, None)
        if state.get("_stereo_pending_change", (None,))[0] == "standalone":
            state.pop("_stereo_pending_change", None)
        state["_stereo_context"] = (scope, channel)
        state["_stereo_live_payload"] = effective
        state["_stereo_options"] = options
        return
    with model_for(state, root, scope) as model:
        model.ensure(channel, payload)
        effective = model.effective(channel, payload)
        expected = model.projection_token(channel)
    if state.get("_stereo_context") != (scope, channel):
        state.pop("_stereo_conflict", None)
        draft = state.get("_stereo_conflicts", {}).get((scope, channel))
        if draft is not None:
            state["_stereo_conflict"] = deepcopy(draft)
            state["_stereo_context"] = (scope, channel)
            state["_stereo_options"] = options
            state["_stereo_live_payload"] = effective
            apply(draft)
    if state.get("_stereo_conflict") is not None:
        return
    project = (state.pop("_stereo_refresh_projection", False) or loaded is not None
               or state.get("_stereo_context") != (scope, channel)
               or "_stereo_applied_payload" not in state)
    if project:
        apply(effective)
        state["_stereo_expected"] = expected
        state["_stereo_applied_payload"] = deepcopy(effective)
    state["_stereo_context"] = (scope, channel)
    state["_stereo_live_payload"] = effective
    state["_stereo_options"] = options
    state.pop("_stereo_loaded_payload", None)


def finish(state, root, payload):
    scope, channel = state["_stereo_context"]
    if scope == "standalone":
        effective = standalone_payload(payload)
        state["_stereo_live_payload"] = effective
        return effective
    if state.get("_stereo_conflict") is not None:
        return payload
    with model_for(state, root, scope) as model:
        dirty = extract_eq(payload) != extract_eq(state["_stereo_applied_payload"])
        if dirty:
            if model.projection_token(channel) != state["_stereo_expected"]:
                state["_stereo_conflict"] = deepcopy(payload)
                state.setdefault("_stereo_conflicts", {})[(scope, channel)] = deepcopy(payload)
                return payload
            model.update(channel, payload)
            state["_stereo_applied_payload"] = deepcopy(payload)
            state["_stereo_expected"] = model.projection_token(channel)
        effective = model.effective(channel, payload)
        if extract_eq(effective) != extract_eq(payload):
            state["_stereo_refresh_projection"] = True
        elif not dirty:
            state["_stereo_expected"] = model.projection_token(channel)
    # Observing an external value does not mean widgets have received it.
    state["_stereo_live_payload"] = effective
    return effective


def clean_payload(payload):
    return deepcopy({key: value for key, value in payload.items() if not key.startswith("eq_link")})


def saved_fields(state, root):
    context = state.get("_stereo_context")
    if context is None:
        return {}
    scope, channel = context
    if scope == "standalone":
        return {}
    with model_for(state, root, scope) as model:
        fields = {"eq_links": model.snapshot(), "eq_link_channel": channel}
    if state.get("_stereo_pair_policy"):
        fields["eq_link_policy"] = "paired-design-v1"
    return fields


def queue_toggle(state, enabled_key, scope, channel):
    state["_stereo_toggle_request"] = (scope, channel, bool(state[enabled_key]))


def plan_channel_restore(state, root, assignment, payload, available):
    """Restore effective EQ through the current editor, without legacy groups."""
    from utils.link_change import plan_restore
    scope, channel, _ = channel_context(state, root, assignment)
    selected = payload.get('eq_link_channel')
    if selected is not None and selected != channel:
        raise ValueError('保存データのチャンネルと編集対象が一致しません。')
    restored = standalone_payload(payload)
    if state.get('_stereo_pair_policy'):
        from utils.multiway_pair_policy import transport_payload
        restored = transport_payload(restored)
    with model_for(state, root, scope) as model:
        model.ensure(channel, state.get('_stereo_live_payload') or restored)
        change = plan_restore(model, channel=channel, payload=restored, available=available)
    return scope, change


def link_help_text(state):
    if state.get('_stereo_pair_policy'):
        return 'IIR／FIRの左右リンクはマルチウェイのチャンネル一覧で設定します。測定入力・ターゲット・ルームEQはリンクしません。'
    return '左右EQリンクはマルチウェイ一覧へ統合しました。旧接続はマルチウェイから再送し、新方式へ切り替えてください。'


def render(state, root, load_channel, load_other=None, *, toggle_host=None, detail_host=None, show_help=True):
    scope, channel = state["_stereo_context"]
    if scope == "standalone":
        return
    import streamlit as st
    options = state["_stereo_options"]
    conflict = state.get("_stereo_conflict")
    if conflict is not None:
        st.warning(ui_message("ui.e53f023a382ffe"))
        latest, review = st.columns(2)
        if latest.button(ui_message("ui.0c36126f18c129")):
            state.pop("_stereo_conflict", None)
            state.get("_stereo_conflicts", {}).pop((scope, channel), None)
            state["_stereo_refresh_projection"] = True
            st.rerun()
        if review.button(ui_message("ui.84697fd90d8685")):
            from utils.link_change import plan_edit
            with model_for(state, root, scope) as model:
                change = plan_edit(model, channel=channel, payload=conflict)
            state["_stereo_pending_change"] = (scope, change)
            st.rerun()
    pending = state.get("_stereo_pending_change")
    if pending and (pending[0], pending[1].channel) == (scope, channel):
        # Omit the settings popover entirely while a confirmation owns input.
        render_confirmation(state, root, scope, pending[1], options)
        return
    if conflict is not None or not show_help:
        return
    if state.get('_stereo_pair_policy'):
        message = link_help_text(state)
        if detail_host is not None:
            with detail_host.popover(display_text('リンク'), help=display_text('左右EQリンク')):
                st.caption(display_text(message))
        else:
            st.caption(display_text(message))
        return
    # Existing assignments remain readable until a validated new-policy send.
    # Retired arbitrary-group controls must not create new legacy ownership.
    message = link_help_text(state)
    if detail_host is not None:
        with detail_host.popover(display_text('リンク'), help=display_text('左右EQリンク')):
            st.caption(display_text(message))
    else:
        st.caption(display_text(message))


def category_label(category):
    return {"iir": "IIR EQ", "fir": ui_message("ui.ca46694f443358")}[category]


def render_confirmation(state, root, scope, change, options):
    """Display the prepared change; only the explicit OK branch can commit."""
    import streamlit as st

    paired_restore = state.get('_stereo_pair_policy') and isinstance(change, RestoreChange)
    title = display_text('EQ設定の変更を確認') if paired_restore else ui_message("ui.ec7446478d49c8")

    @st.dialog(title, dismissible=False)
    def confirm():
        st.write(display_text('対象チャンネルのEQ設定を変更します。左右リンクのON/OFFは一覧の設定を維持します。')
                 if paired_restore else ui_message("ui.6fadad233a13a4"))
        for member in change.affected:
            st.write("• " + options.get(member, member))
        if isinstance(change, RestoreChange):
            st.write(display_text('リンク中のEQは、マルチウェイへ返却したときに反対側へも反映します。')
                     if paired_restore else ui_message("ui.fa4e25962fbd75"))
            successor = EQLinks(change.successor)
            for member in change.affected:
                if member in successor.channels:
                    group = successor.channels[member]["group"]
                    if paired_restore:
                        st.write(options.get(member, member))
                    else:
                        st.write(options.get(member, member), "Linked" if group else "Unlinked")
                    categories = successor.groups[group]["categories"] if group else list(SHARED_CATEGORIES)
                    st.write((display_text('変更対象：') if paired_restore else ui_message("ui.aaa58681013d7c")) + ", ".join(
                        category_label(name) for name in categories))
                    eq = successor.effective(member, {"config": {}, "ui": {}, "io": {}})["config"]
                    filters = []
                    for name in ("iir_filters", "peq_filters", "gain_peq_filters", "shelf_filters",
                                 "gain_shelf_filters", "tilt_filters", "gain_tilt_filters", "allpass_filters"):
                        for item in eq.get(name, []):
                            filters.append({"EQ": "IIR" if name == "iir_filters" else "FIR",
                                            "Filter": item.get("kind", name.removesuffix("_filters")),
                                            "Hz": str(item.get("fc", "")), "Q": str(item.get("q", "")),
                                            "dB": str(item.get("gain_db", ""))})
                    if filters:
                        st.table(filters)
        elif change.linking:
            detached = [member for member in change.affected if member not in change.candidates]
            if detached:
                st.write(ui_message("ui.e81bcd17291bb6") + ", ".join(options.get(member, member) for member in detached))
            st.write(ui_message("ui.1bf6bea7b1cfae") + options.get(change.source, change.source))
            st.write(ui_message("ui.aaa58681013d7c") + ", ".join(
                category_label(name) for name in change.categories if name in SHARED_CATEGORIES))
        else:
            st.write(ui_message("ui.f284e4d4e94330"))
        st.caption(ui_message("ui.74a94d5556fc7e"))
        ok, cancel = st.columns(2)
        if ok.button(ui_message("ui.5071fb2c5f0141"), type="primary"):
            try:
                with model_for(state, root, scope) as model:
                    commit_change(model, change, approved=True)
                state.pop("_stereo_pending_change", None)
                state.pop("_stereo_conflict", None)
                state.get("_stereo_conflicts", {}).pop((scope, change.channel), None)
                state["_stereo_refresh_projection"] = True
                if isinstance(change, RestoreChange) and change.payload:
                    state["_pending_config_payload"] = change.payload
                    state["_stereo_restore_approved"] = True
                state["_stereo_reset_toggle"] = True
                st.rerun()
            except (OSError, ValueError) as exc:
                st.error(display_text(str(exc)))
        if cancel.button(ui_message("ui.bca84ea5c65fee")):
            state.pop("_stereo_pending_change", None)
            state["_stereo_reset_toggle"] = True
            st.rerun()
    confirm()
