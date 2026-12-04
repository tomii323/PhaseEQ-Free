"""Receive editor requests through the existing transactional context switch."""
import streamlit as st

from utils.phaseeq_editor_navigation import EDITOR_PAGES, editor_url, read_editor_request
from utils.composite_exchange import read_composite_assignment
from utils.ui_localization import display_text


def render_all_channels_sent_notice(root, base_url, *, feedback_host=None):
    """Explain the manual browser action after successful batch publication."""
    from utils.browser_presence import browser_is_open
    from ui.browser_presence import show_browser_navigation_notice
    opened = browser_is_open(root, 'phaseeq')
    message = (display_text('全チャンネルの設定を送信しました。ブラウザーのPhaseEQタブへ手動で切り替え、編集対象を選択してください。')
               if opened else display_text('全チャンネルの設定を送信しました。「PhaseEQで開く」を押し、編集対象を選択してください。'))
    host = feedback_host if feedback_host is not None else st
    host.caption(message)
    show_browser_navigation_notice('phaseeq', message=message,
                                   open_url=None if opened else base_url)


def render_editor_navigation_destination(base_url, assignment_id, channel_id, page, *, existing_session):
    """Share the destination guidance for EQ and measurement navigation."""
    if existing_session:
        from ui.browser_presence import show_browser_navigation_notice
        show_browser_navigation_notice(
            'phaseeq',
            message=display_text('開いているPhaseEQに編集先を通知しました。ブラウザーのPhaseEQタブへ切り替えて、対象チャンネルと編集メニューを確認してください。'),
            destination=display_text('測定データ') if page == 'Multiway Assignment' else page)
    else:
        st.link_button(display_text('送信したWayをPhaseEQで開く'),
                       editor_url(base_url, assignment_id, channel_id, page))


def receive_editor_request(root):
    request = read_editor_request(root, st.session_state.get('_phaseeq_browser_session_id', ''))
    seen_key = '_editor_navigation_seen'
    url_token = st.query_params.get('editor_nav', '')
    if (url_token and url_token != st.session_state.get('_editor_url_seen')
            and st.query_params.get('page') in EDITOR_PAGES):
        st.session_state['_editor_url_seen'] = url_token
        seen_key = '_editor_url_request_seen'
        request = dict(id=url_token, assignment_id=st.query_params.get('assignment', ''),
                       channel_id=st.query_params.get('channel', ''), page=st.query_params['page'])
    if request and request['id'] != st.session_state.get(seen_key):
        st.session_state[seen_key] = request['id']
        try:
            assignment = read_composite_assignment(root, request['assignment_id'], require_current=True)
            if assignment is None or assignment.channel_id != request['channel_id']:
                raise ValueError(display_text('移動先のチャンネル設定を確認できません。'))
        except (OSError, ValueError) as exc:
            st.session_state['_settings_notice'] = display_text('画面を切り替えられませんでした。元の設定を保持しています: ') + str(exc)
            st.rerun()
        st.session_state['_editor_navigation_pending'] = request
        # Query identity is consumed by the ordinary context-switch transaction.
        st.query_params.pop('target_edit', None)
        st.query_params['assignment'] = request['assignment_id']
        st.query_params['channel'] = request['channel_id']
        st.rerun()


def complete_editor_navigation(state, navigate, root=None):
    request = state.get('_editor_navigation_pending')
    if not request:
        return
    assignment = state.get('_active_context_assignment')
    if (getattr(assignment, 'assignment_id', '') == request['assignment_id']
            and getattr(assignment, 'channel_id', '') == request['channel_id']):
        if request['page'] == 'Multiway Assignment':
            from utils.composite_exchange import read_multiway_workspace
            from utils.multiway_measurements import workspace_key
            from utils.list_menu_ui import project_table_selection
            try:
                workspace = read_multiway_workspace(root)
                if (workspace is None or workspace['system_id'] != assignment.system_id
                        or int(workspace['sample_rate_hz']) != int(assignment.sample_rate_hz)
                        or assignment.channel_id not in workspace['channel_ids']):
                    raise ValueError(display_text('移動先のチャンネル設定を確認できません。'))
                scope = workspace_key(workspace)
                project_table_selection(state, 'measurement_destination_' + scope,
                                        'measurement_destination_table_' + scope, assignment.channel_id)
            except (OSError, ValueError) as exc:
                state['_settings_notice'] = display_text('画面を切り替えられませんでした。元の設定を保持しています: ') + str(exc)
                state.pop('_editor_navigation_pending', None)
                return
        navigate(request['page'])
        state.pop('_editor_navigation_pending', None)
    elif str(state.get('_settings_notice', '')).startswith('切替できません'):
        state.pop('_editor_navigation_pending', None)
