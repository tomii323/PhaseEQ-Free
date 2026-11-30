"""Shared, display-only help for the two Multiway matrices."""
import streamlit as st

from utils.ui_localization import display_text


HELP_TABS = (
    ('操作',
     '数値は上下キーで変更し、Enterまたはフォーカス移動で確定します。Escapeで未確定値を戻します。\n\n'
     '選択欄は上下キーで候補を移動し、Enterで確定します。チェック欄はクリックまたはSpaceで切り替えます。\n\n'
     'カテゴリーの境界は太い横線と背景の濃淡で区別します。帯域分割一覧は全行表示し、チャンネルは横スクロールします。\n\n'
     'グラフ自動更新がOFFの場合は、編集後に再計算してから保存・出力してください。'),
    ('分割',
     'HP（ハイパス）は低域側、LP（ローパス）は高域側の境界です。周波数・方式・音響ターゲットは左右と隣接Wayで共有します。存在しない境界は---です。\n\n'
     '周波数は1 Hz刻みで、10 Hz以上・ナイキスト周波数未満の昇順に設定します。音響ターゲットは対応方式で切り替えます。\n\n'
     'LR2極性保証は分割に必要な符号を自動で付け、手動極性とは別に適用します。全体で共通です。\n\n'
     'AP（オールパス）位相整合はチャンネル別に切り替えます。同じチャンネルの複数APは連動し、下側／上側APに配置候補の周波数を表示します。OFF中も候補を表示します。\n\n'
     'APのOFFは当該自動APを解除し、手動ゲイン・極性・ディレーを保持します。詳細の一括変更はAPの個別指定を解除します。\n\n'
     'FIR周期数は0.1、カイザー窓βは0.01刻みです。Kaiser FIRのHP／LP欄で設定し、同じ境界の左右・隣接Wayで共有します。他方式では---を表示します。NTM4ローブ深さは左の詳細設計で設定します。'),
    ('調整',
     'ゲインは0.1 dB、ディレーは1 sample刻みです。極性反転をチェックすると当該チャンネルを反転します。\n\n'
     'ms・cmは手動ディレーの参照値です。距離換算には音速343.42 m/sを使用します。\n\n'
     '重ね合わせはFIR境界のHPとLPを広げる／狭める量で、0.01 oct刻みです。同じ境界の左右・隣接Wayで連動します。\n\n'
     '割当タップ数は同じWayの左右で共通です。0は自動、Auto(数値)は現在の割当、FIR OFFは---です。自動クロップ中も手動値を指定でき、最終長は処理結果で変わる場合があります。最終出力タップ数は出力明細で確認してください。\n\n'
     '自動クロップは全体共通で、一覧のどのチャンネルから変更しても全体へ反映します。FIR分割を使用する場合に切り替えられます。\n\nFIR使用・出力長揃え、測定に基づく位相・時間整合、チャンネル名・グループ・ファイル入力は左の既存欄にあります。'),
)


def render_matrix_help(section):
    with st.container(key=f'multiway_matrix_help_{section}'):
        with st.expander(display_text('一覧の操作と項目の説明')):
            for tab, (_title, body) in zip(st.tabs([display_text(title) for title, _ in HELP_TABS]), HELP_TABS):
                with tab:
                    st.markdown(display_text(body))
