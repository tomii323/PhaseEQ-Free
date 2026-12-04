"""Browser liveness and launch controls, independent of audio processing."""
import uuid
import hashlib

import streamlit as st
from utils.ui_localization import display_text, ui_message

from utils.browser_presence import browser_is_open, publish_presence
from utils.browser_navigation_preferences import read_navigation_notice_enabled, save_navigation_notice_enabled


def _notice_enabled():
    try:
        return read_navigation_notice_enabled()
    except (OSError, ValueError) as exc:
        st.warning(display_text('案内ダイアログの設定を読み込めません：') + str(exc))
        return True


def _save_notice_preference(enabled):
    try:
        save_navigation_notice_enabled(enabled)
    except (OSError, ValueError) as exc:
        st.session_state['_browser_notice_save_error'] = str(exc)


def _render_notice_save_error():
    if error := st.session_state.pop('_browser_notice_save_error', None):
        st.error(display_text('案内ダイアログの設定を保存できません：') + error)


def render_navigation_notice_setting(*, key):
    st.session_state[key] = _notice_enabled()

    def changed():
        _save_notice_preference(bool(st.session_state[key]))

    st.checkbox(display_text('タブ切替の案内ダイアログを表示'), key=key, on_change=changed)
    st.caption(display_text('PhaseEQとマルチウェイで共通です。OFFにした後も、この設定からONに戻せます。'))
    _render_notice_save_error()


def ensure_browser_presence(root, app):
    from streamlit.runtime import exists, get_instance
    from streamlit.runtime.scriptrunner import get_script_run_ctx
    from utils.browser_presence import start_browser_presence
    context = get_script_run_ctx()
    engine = get_instance() if exists() else None
    if context is not None and callable(getattr(engine, "is_active_session", None)):
        session_id = context.session_id
        if app == "phaseeq":
            st.session_state["_phaseeq_browser_session_id"] = session_id
        start_browser_presence(root, app, session_id, lambda: engine.is_active_session(session_id))
    else:
        session_id = st.session_state.setdefault(f"_presence_{app}", uuid.uuid4().hex)
        publish_presence(root, app, session_id)


def refresh_peer_presence(root, peer):
    from streamlit.runtime.scriptrunner import get_script_run_ctx
    key = f"_peer_browser_open_{peer}"
    opened = browser_is_open(root, peer)
    previous = st.session_state.get(key)
    st.session_state[key] = opened
    context = get_script_run_ctx()
    # A full run already redraws the controls; restarting it would lose clicks.
    if previous is not None and previous != opened and context is not None and context.fragment_ids_this_run:
        st.rerun()


@st.fragment(run_every=2.0)
def browser_presence(root, app):
    ensure_browser_presence(root, app)
    refresh_peer_presence(root, "multiway" if app == "phaseeq" else "phaseeq")


def _queue_browser_navigation_notice(app, before_notice=None):
    if before_notice is not None:
        before_notice()
    st.session_state['_pending_browser_navigation_notice'] = app


def launch_button(root, app, label, url, *, disabled=False, compact=False, defer_notice=False, before_notice=None):
    opened = browser_is_open(root, app)
    key = "launch_" + hashlib.sha256(f"{app}:{label}:{url}".encode()).hexdigest()[:16]
    if compact and opened:
        if st.button(display_text(label), key=key + '_notice',
                     disabled=disabled or not _notice_enabled(), width='content',
                     on_click=_queue_browser_navigation_notice if defer_notice else None,
                     args=(app, before_notice) if defer_notice else None,
                     help=display_text('既存のタブで操作してください。')):
            if not defer_notice:
                show_browser_navigation_notice(app)
        return
    st.link_button(
        display_text(label), url,
        key=key, disabled=disabled or opened, width="content" if compact else "stretch", icon=None if compact else ":material/open_in_new:",
        help="既存のタブで操作してください。画面を閉じると約15秒後に再び開けます。" if opened else None,
    )
    if opened and _notice_enabled() and st.button(display_text('タブ切替の案内'), key=key + '_notice',
                            disabled=disabled, width='stretch', icon=':material/tab:'):
        show_browser_navigation_notice(app)


def show_browser_navigation_notice(app, *, message=None, destination=None, open_url=None):
    """Prompt a manual tab switch without reloading or reopening the peer."""
    if not _notice_enabled():
        return
    label = {"phaseeq": "PhaseEQ", "multiway": display_text("マルチウェイ")}[app]
    opt_out_key = '_browser_navigation_do_not_show_again'
    st.session_state[opt_out_key] = False

    def opt_out_changed():
        _save_notice_preference(not st.session_state[opt_out_key])

    title = display_text('PhaseEQを開いてください' if app == 'phaseeq' else 'マルチウェイを開いてください') if open_url else ui_message('ui.90b0880abfcd7a', p0=label)
    @st.dialog(title, on_dismiss='ignore')
    def notice():
        st.info(message or ui_message('ui.1741d49026797f', p0=label))
        if destination:
            st.write(destination)
        if open_url:
            st.link_button(display_text('PhaseEQで開く' if app == 'phaseeq' else 'マルチウェイを開く'), open_url)
        st.caption(display_text('この案内は、右上の×またはEscキーで閉じられます。'))
        st.checkbox(display_text('次回から表示しない'), key=opt_out_key, on_change=opt_out_changed)
        _render_notice_save_error()

    notice()


def prompt_existing_browser(root, app, *, message=None, destination=None):
    if browser_is_open(root, app):
        show_browser_navigation_notice(app, message=message, destination=destination)


def render_pending_browser_navigation_notice():
    """Present the launch hint after context projection and automatic refresh."""
    if app := st.session_state.pop('_pending_browser_navigation_notice', None):
        show_browser_navigation_notice(app)
