"""Native file input opened from the channel matrix; asset storage is injected."""
import streamlit as st
from utils.ui_localization import display_text, ui_message


def render_channel_file_dialog(capture_upload):
    action = st.session_state.get('_multiway_channel_file_edit')
    if not action:
        return
    owner, prefix, kind = action
    if owner != st.session_state.get('_multiway_channel_editor_owner') or kind not in ('iir', 'additional_fir'):
        st.session_state.pop('_multiway_channel_file_edit', None)
        return

    def close():
        if st.session_state.get('_multiway_channel_file_edit') == action:
            st.session_state.pop('_multiway_channel_file_edit', None)

    def changed():
        if (owner != st.session_state.get('_multiway_channel_editor_owner')
                or st.session_state.get('_multiway_channel_file_edit') != action):
            return
        capture_upload(f'{prefix}_{kind}', f'{prefix}:{kind}')
        from utils.multiway_output_state import capture_upload as collect_upload
        collect_upload(st.session_state, prefix, kind)
        st.session_state['results_stale'] = True
        st.session_state.pop('last_conf_signature', None)
        st.session_state['_multiway_file_apply_requested'] = True

    def remove():
        if (owner != st.session_state.get('_multiway_channel_editor_owner')
                or st.session_state.get('_multiway_channel_file_edit') != action):
            return
        st.session_state.get('_composite_channel_upload_cache', {}).pop(f'{prefix}:{kind}', None)
        from utils.multiway_output_state import capture_upload as collect_upload
        collect_upload(st.session_state, prefix, kind)
        st.session_state.pop(f'{prefix}_{kind}', None)
        st.session_state['results_stale'] = True
        st.session_state.pop('last_conf_signature', None)
        st.session_state['_multiway_file_apply_requested'] = True

    @st.dialog(display_text('チャンネルのファイル入力'), on_dismiss=close)
    def dialog():
        st.write(str(st.session_state.get(f'{prefix}_name', prefix)))
        st.file_uploader(
            ui_message('ui.20d4212f64ac83' if kind == 'iir' else 'ui.4efd52d954b9c3'),
            type=['wav', 'frd', 'csv', 'txt'] if kind == 'iir' else ['wav', 'csv', 'txt'],
            key=f'{prefix}_{kind}', on_change=changed,
            help=ui_message('ui.11919f80f9fca6') if kind == 'iir' else None,
        )
        if st.session_state.pop('_multiway_file_apply_requested', False):
            st.rerun()
        if f'{prefix}:{kind}' in st.session_state.get('_composite_channel_upload_cache', {}):
            st.button(display_text('ファイルを解除'), key='multiway_channel_file_remove', on_click=remove)
        if st.button(display_text('閉じる'), key='multiway_channel_file_close'):
            close()
            st.rerun()
    dialog()
