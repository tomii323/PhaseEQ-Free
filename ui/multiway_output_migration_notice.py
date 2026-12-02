"""Versioned storage guidance, separate from migration and DSP execution."""
import json

import streamlit as st

from utils.ui_language import language_path, save_ui_preference
from utils.ui_localization import display_text

NOTICE_VERSION = 1
PREFERENCE_KEY = 'multiway_output_storage_notice'


def notice_acknowledged(path=None):
    path = path or language_path()
    payload = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
    if not isinstance(payload, dict):
        raise ValueError('UI preferences must be a JSON object')
    value = payload.get(PREFERENCE_KEY, 0)
    return type(value) is int and value >= NOTICE_VERSION


def render_storage_notice(*, automatic=False):
    if automatic:
        if st.session_state.get('_output_storage_notice_seen'):
            return
        try:
            if notice_acknowledged():
                return
        except (OSError, ValueError) as exc:
            st.warning(str(exc))
        st.session_state['_output_storage_notice_seen'] = True

    def acknowledge():
        try:
            save_ui_preference(PREFERENCE_KEY, NOTICE_VERSION)
            st.session_state['_output_storage_notice_seen'] = True
            st.session_state['_output_storage_notice_requested'] = False
            st.session_state['_output_storage_notice_close'] = True
            st.session_state.pop('_output_storage_notice_error', None)
        except (OSError, ValueError) as exc:
            st.session_state['_output_storage_notice_error'] = str(exc)

    @st.dialog(display_text('設定保存方法の変更'), width='medium')
    def notice():
        st.write(display_text('EQ・音量・極性・ディレー・タップ数・メモは、全System共通の12出力に保存します。Systemには構成・帯域分割・Wayと出力の接続を保存します。'))
        st.caption(display_text('内部は12出力です。Free版は同時に4出力、Pro版は12出力まで利用できます。出力接続は帯域分割の構成に合わせて自動で決まります。'))
        st.markdown(display_text('1. 「従来設定の採用元System」とRevisionを選びます。\n2. 一覧の「現在の割当」「現在の設定元」「自動割当の取込み元」を確認します。\n3. 「選択内容を保存して有効にする」で現在の未保存編集も退避し、内部12出力すべてを初期化してから旧設定を取り込みます。対応する採用元がない枠も初期化します。\n4. 全体を戻す場合は「旧設定読込前の退避」Revisionを選び直します。構成・接続はSystemの保存操作で保存します。'))
        st.info(display_text('旧System・旧Revision・元ファイルは保持します。後から別の旧設定を選び直せます。候補を選んだだけでは有効設定を変更しません。'))
        st.caption(display_text('現在の構成と採用元の構成は別です。例：2Way+SUBで使用中でも、3Way+SUBで保存したユニットのEQを採用できます。出力CHと実際のユニットの対応を確認してください。'))
        st.caption(display_text('変更後は、共通出力を「保存して有効にする」、構成・接続をSystemの保存操作でそれぞれ保存します。この案内は「保存方法の変更について」から再表示できます。'))
        st.button(display_text('内容を確認して閉じる'), key='_output_storage_notice_confirm', on_click=acknowledge)
        if st.session_state.pop('_output_storage_notice_close', False):
            st.rerun()
        if error := st.session_state.get('_output_storage_notice_error'):
            st.error(error)

    notice()
