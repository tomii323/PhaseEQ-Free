"""Shared Multiway help and reserved hosts for contextual controls."""
import streamlit as st

from utils.ui_localization import display_text


SHARED_EDIT_HELP = '←は同じWayのLeftと共通の設定です。Left側で編集するとRight側へ反映します。参照セルにポインターを合わせると現在値を確認できます。測定データとEQ編集ボタンはチャンネル別に残します。共通SUBは左右共通／左右独立を切り替えても専用設定を保持します。設定元の選び直しは「システム構成」の「共通12出力・保存と移行」で行います。'


HELP_TABS = (
    ('操作手順',
     '数値は上下キーで変更し、Enterまたはフォーカス移動で確定します。Escapeで未確定値を戻します。\n\n'
     '選択欄は上下キーで候補を移動し、Enterで確定します。チェック欄はクリックまたはSpaceで切り替えます。\n\n'
     'カテゴリーの境界は太い横線と背景の濃淡で区別します。チャンネル設定一覧は全行表示し、チャンネルは横スクロールします。縦スクロール中は上部のチャンネル見出しを固定します。LP／HPの境界・方式・音響目標・FIR周期数・窓β・重ね合せは同じ境界の左右・隣接Wayで共有します。窓βはカイザー窓βです。項目名にポインターを合わせると共有範囲を確認できます。\n\n'
     'グラフ自動更新がOFFの場合は、編集後に再計算してから保存・出力してください。\n\n'
     '帯域分割の構成を選ぶと出力を自動割当します。Hi（高域）はCH01／02、MidHi（中高域）はCH03／04、MidLow（中低域）はCH05／06、Low（低域）はCH07／08、SUB（サブウーファー）はCH09／10です。CH11／12は追加帯域用の予約です。\n\n2WayはHi＋MidLow、3WayはMidHiを追加し、4WayはLowを追加します。FullrangeはMidLowです。SUB共有時はCH09を使用します。Free版は同時に4出力まで使用できます。未使用の出力設定も保持します。\n\n旧接続が異なる場合は警告を確認し、機器の接続と採用元の設定を照合してください。5Wayのフィルター設計は現在の対象外です。'),
    ('帯域分割',
     'HP（ハイパス：低域を減衰）は低域側、LP（ローパス：高域を減衰）は高域側の境界です。周波数・方式・音響ターゲットは左右と隣接Wayで共有します。存在しない境界は---です。\n\n'
     '周波数は1 Hz刻みで、10 Hz以上・ナイキスト周波数未満の昇順に設定します。音響ターゲットは対応方式で切り替えます。\n\n'
     'LR2（2次Linkwitz–Riley）極性保証は分割に必要な符号を自動で付け、手動極性とは別に適用します。全体共通の機能一覧で設定します。\n\n'
     'AP（オールパス）位相整合はチャンネル別に切り替えます。同じチャンネルの複数APは連動し、下側／上側APに配置候補の周波数を表示します。OFF中も候補を表示します。\n\n'
     'APのOFFは当該自動APを解除し、手動ゲイン・極性・ディレーを保持します。詳細の一括変更はAPの個別指定を解除します。\n\n'
     'FIR（有限インパルス応答フィルター）の周期数は0.1、カイザー窓β（ベータ）は0.01刻みです。周期数は分割周波数を基準にしたフィルター長の指定です。βは窓の形状を変え、遷移の幅と帯域外の抑制のバランスを調整します。Kaiser FIRのHP／LP欄で設定し、同じ境界の左右・隣接Wayで共有します。他方式では---を表示します。NTM4（4次の帯域分割方式）のローブ深さは機能一覧で設定します。ローブ深さは分割周波数から離れた側の応答の山の高さです。'),
    ('チャンネル調整',
     'ゲインは0.1 dB、ディレーは1 sample刻みです。極性反転をチェックすると当該チャンネルを反転します。\n\n'
     'samples（サンプル数）は遅延の指定単位です。ms（ミリ秒）・cmは手動ディレーの参照値です。距離換算には音速343.42 m/sを使用します。\n\n'
     '重ね合わせはFIR境界のHPとLPを広げる／狭める量で、0.01 oct（オクターブ）刻みです。同じ境界の左右・隣接Wayで連動します。\n\n'
     '割当タップ数（FIR（有限インパルス応答フィルター）の係数数）は出力ごとの指定です。左右共通では左を基準に連動します。0は自動、Auto(数値)は現在の割当、FIR OFFは---です。自動クロップ中も手動値を指定でき、最終長は処理結果で変わる場合があります。最終出力タップ数は出力明細で確認してください。\n\n'
     '自動クロップ（周波数応答への影響を確認しながらFIRを短縮する機能）は全体共通の機能一覧で設定します。FIR分割を使用する場合に切り替えられます。\n\nFIR使用・出力長揃え・バッフル補正（スピーカー前面の大きさによる低域側のレベル変化を補う機能）・AP（オールパス）一括設定は機能一覧へまとめています。測定に基づく位相・時間整合の解析／適用は既存欄にあり、手順は「位相・時間整合」タブで確認できます。FIR DC（直流・0 Hz）正規化・追加FIRはチャンネル設定一覧へまとめています。チャンネル名とCompositeグループ（合成応答をまとめる単位）は構成と保存設定を引き継ぎ、一覧の列見出しで確認します。個別の編集欄はありません。\n\nチャンネル名は表示・出力名・連携照合、Compositeグループは合成とグループ別ターゲットに使用します。ファイルは一覧のボタンから読み込み、「ファイルを解除」で入力を外します。DC（直流・0 Hz）ゲイン正規化は返却補正FIRを設計ターゲットのDC値へ合わせます。FIR OFFでは編集できず、設定は保持します。'),
)


ALIGNMENT_HELP = (
    'AP（オールパス）は振幅を保ちながら位相を回すフィルターです。位相構造補償は、帯域分割で生じる位相差を補う機能です。測定に基づく時間整合は、ユニット間の到達時間差をディレーでそろえる別の操作です。\n\n'
    '1. 分割方式・周波数を決め、チャンネル別APを設定します。\n2. 位相・時間整合欄で測定入力と時間基準を確認し、解析結果を確認します。\n3. 適用後の合成波・位相・ディレーを確認します。必要に応じて元へ戻します。\n4. 共通出力とSystemをそれぞれ保存します。\n\n'
    '表示中のチャンネルに依存せず、対象の全チャンネルを同時解析してまとめて適用します。因果化オフセット（負の遅延を避けるために加える共通遅延）を使用し、ゲインは変更しません。入力条件の警告と適用可否は解析欄で確認してください。\n\n'
    '出力分割は、選択したHP（ハイパス）・LP（ローパス）のFIR（有限インパルス応答）／IIR（無限インパルス応答）分類と周波数を表示します。音響ターゲットやFIR ON／OFFを切り替えても設定値を表示します。境界なし・スルーは---です。多段IIRの内部段やAPではなく、そのチャンネルに隣接する境界の設定を示します。実際の適用状態と係数は出力明細で確認してください。'
)


def render_matrix_help(section, *, methods=None, link_controls=False):
    from utils.ui_language import current_language
    from composite_engine.crossover_help import acoustic_flow_text, method_usage_text, kaiser_adjustment_text
    from composite_engine.kaiser_help import KAISER_SLOPE_GUIDE
    from utils.ui_localization import ui_message

    language = current_language()
    english = language == 'en'
    titles = [display_text(title) for title, _ in HELP_TABS] + [display_text('位相・時間整合')]
    if methods is not None:
        titles += (['Acoustic target', 'Filter methods', 'Current design'] if english
                   else ['音響ターゲット', '方式・調整', '現在の設計値'])
    graph_help_index = len(titles)
    titles.append(display_text('グラフの見方'))
    if link_controls:
        titles.append(display_text('左右EQリンク'))
    with st.container(key=f'multiway_matrix_help_{section}'):
        with st.expander(display_text('一連の操作と項目の説明')):
            tabs = st.tabs(titles)
            for tab, (_title, body) in zip(tabs, HELP_TABS):
                with tab:
                    if section == 'all' and _title == '操作手順':
                        st.markdown(ui_message('ui.8a4f1c8c21d728'))
                    if _title == 'チャンネル調整':
                        st.markdown(display_text(SHARED_EDIT_HELP))
                    st.markdown(display_text(body))
                    if section == 'all' and _title == '操作手順':
                        st.caption(display_text('一覧は、識別・使用状態、IIR補正、位相整合、FIR補正・生成、出力分割、LP、HP、出力レベル、時間調整の順です。表示順を変更してもDSP（デジタル信号処理）の処理順は変わりません。'))
            with tabs[3]:
                st.markdown(display_text(ALIGNMENT_HELP))
                from composite_engine.phase_alignment_help import structural_phase_guide_text
                st.markdown(structural_phase_guide_text(language))
            with tabs[graph_help_index]:
                from utils.response_visual_style import response_style_help
                st.caption(ui_message('ui.fb8d9182596a2d'))
                st.markdown(response_style_help())
            if methods is not None:
                with tabs[4]:
                    st.caption(display_text('音響ターゲット（測定したスピーカー応答を補正して目指す特性）を使用する場合の手順です。'))
                    st.markdown(acoustic_flow_text(studio=True, language=language))
                    st.markdown(ui_message('ui.f316df0f81421e'))
                    st.markdown(ui_message('ui.2ad4de7885b818'))
                with tabs[5]:
                    from composite_engine.crossover_help import crossover_terms_text
                    st.caption(crossover_terms_text(language))
                    for method in dict.fromkeys(methods):
                        st.markdown(method_usage_text(method, language))
                    if 'Kaiser FIR' in methods:
                        st.markdown(kaiser_adjustment_text(language))
                        st.markdown(display_text(KAISER_SLOPE_GUIDE))
                design_host = tabs[6].container()
                return (design_host, tabs[-1].container()) if link_controls else design_host
