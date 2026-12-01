"""Shared, display-only help for Multiway channel settings."""
import streamlit as st

from utils.ui_localization import display_text


HELP_TABS = (
    ('操作',
     '数値は上下キーで変更し、Enterまたはフォーカス移動で確定します。Escapeで未確定値を戻します。\n\n'
     '選択欄は上下キーで候補を移動し、Enterで確定します。チェック欄はクリックまたはSpaceで切り替えます。\n\n'
     'カテゴリーの境界は太い横線と背景の濃淡で区別します。チャンネル設定一覧は全行表示し、チャンネルは横スクロールします。\n\n'
     'グラフ自動更新がOFFの場合は、編集後に再計算してから保存・出力してください。'),
    ('分割',
     'HP（ハイパス）は低域側、LP（ローパス）は高域側の境界です。周波数・方式・音響ターゲットは左右と隣接Wayで共有します。存在しない境界は---です。\n\n'
     '周波数は1 Hz刻みで、10 Hz以上・ナイキスト周波数未満の昇順に設定します。音響ターゲットは対応方式で切り替えます。\n\n'
     'LR2極性保証は分割に必要な符号を自動で付け、手動極性とは別に適用します。全体共通の機能一覧で設定します。\n\n'
     'AP（オールパス）位相整合はチャンネル別に切り替えます。同じチャンネルの複数APは連動し、下側／上側APに配置候補の周波数を表示します。OFF中も候補を表示します。\n\n'
     'APのOFFは当該自動APを解除し、手動ゲイン・極性・ディレーを保持します。詳細の一括変更はAPの個別指定を解除します。\n\n'
     'FIR周期数は0.1、カイザー窓βは0.01刻みです。Kaiser FIRのHP／LP欄で設定し、同じ境界の左右・隣接Wayで共有します。他方式では---を表示します。NTM4ローブ深さは機能一覧で設定します。'),
    ('調整',
     'ゲインは0.1 dB、ディレーは1 sample刻みです。極性反転をチェックすると当該チャンネルを反転します。\n\n'
     'ms・cmは手動ディレーの参照値です。距離換算には音速343.42 m/sを使用します。\n\n'
     '重ね合わせはFIR境界のHPとLPを広げる／狭める量で、0.01 oct刻みです。同じ境界の左右・隣接Wayで連動します。\n\n'
     '割当タップ数は同じWayの左右で共通です。0は自動、Auto(数値)は現在の割当、FIR OFFは---です。自動クロップ中も手動値を指定でき、最終長は処理結果で変わる場合があります。最終出力タップ数は出力明細で確認してください。\n\n'
     '自動クロップは全体共通の機能一覧で設定します。FIR分割を使用する場合に切り替えられます。\n\nFIR使用・出力長揃え・バッフル補正・AP一括設定は機能一覧へまとめています。測定に基づく位相・時間整合の解析／適用は既存欄にあります。DC正規化・追加IIR応答・追加FIRはチャンネル設定一覧へまとめています。チャンネル名とCompositeグループは構成と保存設定を引き継ぎ、一覧の列見出しで確認します。個別の編集欄はありません。\n\nチャンネル名は表示・出力名・連携照合、Compositeグループは合成とグループ別ターゲットに使用します。ファイルは一覧のボタンから読み込み、「ファイルを解除」で入力を外します。DC正規化は返却補正FIRを設計ターゲットのDC値へ合わせます。FIR OFFでは編集できず、設定は保持します。'),
)


def render_matrix_help(section, *, methods=None):
    from utils.ui_language import current_language
    from composite_engine.crossover_help import acoustic_flow_text, method_usage_text, kaiser_adjustment_text
    from composite_engine.kaiser_help import KAISER_SLOPE_GUIDE
    from utils.ui_localization import ui_message

    language = current_language()
    english = language == 'en'
    titles = [display_text(title) for title, _ in HELP_TABS]
    if methods is not None:
        titles += (['Acoustic target', 'Filter methods', 'Current design'] if english
                   else ['音響ターゲット', '方式・調整', '現在の設計値'])
    with st.container(key=f'multiway_matrix_help_{section}'):
        with st.expander(display_text('一覧の操作と項目の説明')):
            tabs = st.tabs(titles)
            for tab, (_title, body) in zip(tabs, HELP_TABS):
                with tab:
                    st.markdown(display_text(body))
            if methods is not None:
                with tabs[3]:
                    st.markdown(acoustic_flow_text(studio=True, language=language))
                    st.markdown(ui_message('ui.f316df0f81421e'))
                    st.markdown(ui_message('ui.2ad4de7885b818'))
                with tabs[4]:
                    for method in dict.fromkeys(methods):
                        st.markdown(method_usage_text(method, language))
                    if 'Kaiser FIR' in methods:
                        st.markdown(kaiser_adjustment_text(language))
                        st.markdown(display_text(KAISER_SLOPE_GUIDE))
                    from composite_engine.phase_alignment_help import structural_phase_guide_text
                    st.markdown(structural_phase_guide_text(language))
                return tabs[5].container()
