"""Visible entry point to the existing Export publication workflow."""
from utils.ui_localization import ui_message, display_text
from collections.abc import Callable

import streamlit as st


def render_multiway_sent_notice(root, url):
    """Guide the manual switch only after the existing publisher succeeded."""
    from utils.browser_presence import browser_is_open
    from ui.browser_presence import show_browser_navigation_notice
    show_browser_navigation_notice('multiway',
        message=display_text('送信が完了しました。マルチウェイを開くか、既存のマルチウェイタブへ手動で切り替えて、対象チャンネルと更新結果を確認してください。'),
        open_url=None if browser_is_open(root, 'multiway') else url)


def render_multiway_send_shortcut(assignment, navigate: Callable[..., None], *, compact: bool = False,
                                 blocked: bool = False, label: str | None = None,
                                 before_navigate: Callable[[], None] | None = None,
                                 visible_when_unassigned: bool = False) -> bool:
    if assignment is None and not visible_when_unassigned:
        return False

    def open_export():
        if before_navigate is not None:
            before_navigate()
        navigate('Export', export_edit_mode='Downloads', export_edit_mode_widget='Downloads')

    with st.container(border=not compact, gap="small", width='content' if compact else 'stretch'):
        if not compact and assignment is not None:
            st.caption(ui_message('ui.23cf2335d0fe05', p0=f'{assignment.group}', p1=f'{assignment.channel_name}', p2=f'{assignment.way}'))
        return st.button(
            label if label is not None else ui_message('ui.d219fe0c837005'),
            key=f"multiway_send_top_{assignment.assignment_id if assignment is not None else 'standalone'}",
            type="primary",
            icon=None if compact else ":material/send:",
            width="content" if compact else "stretch",
            disabled=blocked or assignment is None,
            help=ui_message('ui.6c9587b866066b'),
            on_click=open_export,
        )
