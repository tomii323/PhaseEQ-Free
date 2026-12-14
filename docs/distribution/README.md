# 利用者向けドキュメント

文書一覧更新日: **2026-12-14**／対象公開版: **PhaseEQ v2.0.42**

**Pro専用：FIR Gain／Phase自動EQ、Waveletグラフ、Reverse Null・クロス付近のディップ・位相／時間整合の詳細評価、Multiwayの2Way+SUB／3Way／4Way（SUB付き含む）、Multiwayの実機向けDSPパッケージ。** FreeのMultiwayはMono／StereoのFullrange、Fullrange+SUB、2Wayに対応します。 IIR自動EQ、手動FIR EQ、FIR書き出し、出力時のAuto GainはFreeでも使えます。

| やりたいこと | 読む文書 |
|---|---|
| 本アプリの役割と対応範囲を確認する | [概要・仕様](user-guide.md#overview-specifications) |
| FIR／IIR・タップ数などを選ぶ | [設計パラメーターの決め方](user-guide.md#design-parameters) |
| 操作手順と画面例・図解を確認する | [画像付き操作マニュアル（PDF）](manual/PhaseEQ_v2.0.42_画像付き操作マニュアル_日本語.pdf) |
| マルチウェイの操作を短く確認する | [簡易操作マニュアル・ダークUI版（15ページPDF）](manual/PhaseEQ_Multiway_QuickGuide_15p_Dark_JA.pdf) |
| インストール・更新・起動する | [インストールガイド](installation.md) |
| 画面を見ながら測定・補正・マルチウェイ設計を進める | [日本語操作ガイド](user-guide.md) |
| 出力分割の表示とFIR ON／OFFの変換を確認する | [出力分割の見方](multiway-output-split-display.md) |
| EQを一覧で直接編集する | [EQ一覧編集の手順](eq-list-editing.md) |
| チャンネル間でEQ設定を共有する | [Stereo Link](stereo-link.md) |
| 主目標と別に試聴位置の振幅差分を扱う | [室内音響補正（ルームEQ）](room-eq.md) |
| 保存物とDSPへ渡すファイルを選ぶ | [出力ファイル仕様](output-format.md) |
| 書き出し後の確認をする | [出力データの確認と外部機器での利用](user-guide.md#external-use) |
| 利用条件と権利表記の確認先を知る | [正式条件：LICENSE.md](../../LICENSE.md)／[要点：利用条件・著作権](user-guide.md#usage-terms) |
| マルチウェイ構成から各ウェイを測定する | [マイク測定の手順](multiway-microphone-measurement.md) |
| バージョンごとの変更を確認する | [更新履歴](history.md)／[v2.0.42 更新案内](release-notes-v2.0.42.md)（前版：[v2.0.41 更新案内](release-notes-v2.0.41.md)） |

操作ガイドは現在の使い方、更新履歴は過去の変更を説明します。設計中の設定を戻すアプリの「履歴」機能は、操作ガイドの「設計設定の履歴」を参照してください。

公開Free版は個人利用向けの無償フリーウェアで、本体の商用・業務利用は禁止です。個人利用で生成した成果物は、その後の商用利用・配布も可能ですが、商用・業務目的で本体を使って新たに生成・調整することは禁止です。正式条件は[LICENSE.md](../../LICENSE.md)を参照してください。

今回同梱する画像付きPDFはv2.0.42・改訂76です。全79ページで、IIRのQ・ゲイン範囲、Float32／SigmaDSPの係数選択と出力時の確認手順を説明します。マルチウェイのminiDSP／C-DSP専用パッケージへの現行Float32選択器の適用と、固定小数点の互換高速化を反映しています。Float32のPython探索＋NumPy最終判定と、SigmaDSP 5.23の共通計算再利用を説明します。通常の係数生成にCコンパイラーの準備は不要です。SigmaDSP 5.23でも、Gain 0 dBのPEQ／Shelfなど結果が変わらない条件の探索を省略し、係数・極・段数と選択結果を維持します。Float32は、誤差0を確認できる条件で探索を省き、出力する係数・段数・極を維持して初回生成を短縮します。既存画面の撮影版と画像サイズ上限を維持し、【Pro専用】の印と構成例の制限を区別しています。現在の詳細手順は[操作ガイド](user-guide.md)も参照してください。配布ZIPにはテスト・開発補助スクリプト・開発文書を含めません。実行用ソースは[一般公開リポジトリ](https://github.com/tomii323/PhaseEQ-Free)で提供します。

年末例会の測定・再生手順は[配布資料（PDF）](manual/PhaseEQ_YearEndDemo_Handout_JA.pdf)を参照してください。v2.0.36 Free版の印刷用ライトテーマ画像で、常時表示の「マルチウェイへ送信」「開く」を含む操作を説明しています。全4ページで、構成・測定・補正、マイク位置、REWの代替手順、実機確認と当日の復旧をまとめています。

保存・移行の新しい操作は[共通12出力とSystem](multiway-output-library.md)を参照してください。画像付きPDFの旧配置と異なる箇所は補足ガイドで説明します。

マルチウェイのグラフ操作欄はモード・自動・再計算を横並びにし、その下、グラフ直前にGain表示範囲と位相マスクを配置しています。配色と線種は「一連の操作と項目の説明」の「グラフの見方」で確認できます。画像付きPDF改訂76にも操作欄と説明タブの画面例を掲載しています。
