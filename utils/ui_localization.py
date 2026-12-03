from __future__ import annotations

import json
from string import Formatter
import re
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from utils.ui_language import current_language


UI_WORDING_RULES: tuple[str, ...] = (
    "Visible UI text follows the shared Japanese/English application preference.",
    "Use short nouns for page and section names.",
    "Use verb + object for action buttons.",
    "Use 'Select ...' for choosing actions and '... source' for already-selected data.",
    "Use 'Library' instead of user-facing DB wording.",
    "Use 'Speaker specs' instead of ambiguous 'User specs'.",
    "Use 'Create' instead of 'Generate' for user-facing creation actions.",
    "Use 'FIR Filter' for the final FIR artifact.",
)


# User-facing names follow common DSP, measurement, and loudspeaker-design
# terminology while saved state continues to use the legacy internal values.
USER_UI_LABELS: dict[str, str] = {
    "Speaker input": "スピーカー測定",
    "Mic Calibration": "マイク校正データ",
    "Impedance": "インピーダンス（記録用）",
    "Use in Input": "Response Processingで使う",
    "Use saved in Input": "登録したデータを使う",
    "Apply selected": "選択したデータを適用",

    "Speaker Package": "Driver Profiles",
    "Project": "Driver Profiles",
    "Packages": "Driver Profiles",
    "Library": "Measurements",
    "Input Profile": "Response Processing",
    "Input source": "Measurement",
    "Timing": "Time & Phase",
    "Input process": "Response Processing",
    "Speaker specs": "ドライバーデータベース（任意）",
    "Linear FIR": "Output Band Split",
    "Common Settings": "Preferences",
    "Setup": "System Setup",
    "Routing": "Signal Flow",
    "Output": "Output Channels",
    "Way": "Band Setup",
    "Alignment": "Crossover & Alignment",
    "Files / Export": "Export",
    "Target source": "Target Source",
    "Target edit": "Target Shape",
    "Identity": "Export Label",
    "Settings": "Backup & Restore",
    "Apply selected": "Apply Selection",
    "Load selected": "Load Profile",
    "Clear current": "Clear Assignment",
    "Save and complete": "Save Design",
    "Save as new": "Save as New",
    "Update": "Recalculate",
    "Update now": "Recalculate",
}


def user_ui_label(value: object) -> str:
    """Return the adopted UI Concept v1.1 label without changing state values."""

    text = str(value)
    adopted = USER_UI_LABELS.get(text, text)
    return display_text(adopted) if current_language() else adopted


@lru_cache(maxsize=1)
def _message_catalog():
    path = Path(__file__).resolve().parents[1] / "resources" / "ui_messages.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def ui_message(message_id: str, **values: object) -> str:
    """Format only application-owned prose; supplied values are never translated."""
    catalog = _message_catalog()
    if message_id not in catalog:
        # A running app can receive new messages before its imported modules reload.
        _message_catalog.cache_clear()
        catalog = _message_catalog()
    record = catalog[message_id]
    language = current_language()
    template = (record.get(language) or record["source"]) if language else record["source"]
    return template.format(**values) if values else template


def display_text(text: object) -> str:
    """Translate a registered label without changing the corresponding stored value."""
    return _display_text_for_language(text, current_language())


@lru_cache(maxsize=1)
def _catalog_by_text():
    records = _message_catalog()
    lookup = {row["source"]: row for row in records.values()}
    for row in records.values():
        for language in ("ja", "en"):
            lookup.setdefault(row[language], row)
    return lookup


def _display_text_for_language(text: object, language: str | None) -> str:
    text = str(text)
    if language and text in _catalog_by_text():
        return _catalog_by_text()[text].get(language) or text
    if language == "ja":
        return JAPANESE_UI_LABELS.get(text, text)
    if language == "en":
        return ENGLISH_UI_LABELS.get(text, text)
    return text


def localized_formatter(formatter):
    """Translate an application enum's label while preserving its actual value."""
    # Widget serialization can call this outside the rendering thread/context.
    language = current_language()
    return lambda value: _display_text_for_language(formatter(value), language)


@lru_cache(maxsize=1)
def _notice_templates():
    patterns = []
    for key, row in _message_catalog().items():
        source = row["source"]
        if "{p0}" not in source:
            continue
        parts = list(Formatter().parse(source))
        # Exclude generic wrappers such as "{p0}" and "**{p0}**": callers may
        # be showing names or file content, which must remain untouched.
        literal_size = sum(len(literal.strip()) for literal, _, _, _ in parts)
        if literal_size < 12:
            continue
        seen = set()
        expression = ""
        for literal, field, _, _ in parts:
            expression += re.escape(literal)
            if field:
                expression += f"(?P={field})" if field in seen else f"(?P<{field}>.*?)"
                seen.add(field)
        patterns.append((literal_size, re.compile(expression, re.DOTALL), key))
    return sorted(patterns, key=lambda item: item[0], reverse=True)


def display_notice(message: object) -> str:
    """Render stored application notices without rewriting their stored payload."""
    source = str(message)
    translated = display_text(source)
    if translated != source or not current_language():
        return translated
    for _, pattern, key in _notice_templates():
        match = pattern.fullmatch(source)
        if match:
            return ui_message(key, **match.groupdict())
    return source


JAPANESE_UI_LABELS: dict[str, str] = {
    "New filter": "新規追加",
    "This field is not used by the selected filter type": "選択した種類では、この項目を使用しません。",
    "Unsupported filter type in this tab": "このタブでは選択できない種類です。",
    "The destination filter list is full": "変更先のフィルター数が上限に達しています。",
    "Edit types and values directly. --- marks unused fields. Use Select to duplicate or delete.": "種類と数値を直接編集し、Enterで確定します。上下キー：Hzは1、dB・Q・角度は0.1。---は未使用です。行選択は複製・削除用です。",
    "IIR filter editor": "IIRフィルター編集",
    "Order / polarity": "次数／極性",
    "Choose HP, LP or AP in Type. AP Inv 1 inverts the output polarity of a first-order AP.": "種類をHP／LP／APへ変更できます。APのInv 1は1次APの出力極性反転です。",
    "Input shaping applies to Auto Gain, and does not apply to Auto Phase.": "入力整形はAuto Gainに適用します。Auto Phaseには適用しません。",
    "End frequency 0 means Nyquist. For overlapping ranges of the same correction type, the changed section takes priority.": "終了周波数の0はNyquistです。同じ補正対象で区間が重なる場合は、変更した区間を優先します。",
    "Select": "選択",
    "Click a numeric cell to edit; Enter commits. Up/Down: Hz 1; dB/Q/degrees 0.1. Select rows only to duplicate or delete.": "数値セルをクリックして編集し、Enterで確定します。上下キー：Hzは1、dB・Q・角度は0.1。行の選択欄は複製・削除に使います。",
    'The end frequency 0 means Nyquist. When ranges overlap, the changed section takes priority and overlapping sections are turned OFF.': '終了周波数の0はNyquistです。区間が重なる場合は、変更した区間を優先し、重なる区間をOFFにします。',
    'Q is used by Variable-Q, Ripple/Stop by Elliptic, and Lobe by NTM4. Changing family resets an unsupported order to its default.': 'QはVariable-Q、Ripple／StopはElliptic、LobeはNTM4で使用します。方式を変更すると、非対応の次数は既定の次数に戻ります。',
    'Manual first-order AP does not use Q. Presets determine order and Q; NTM4 uses Lobe.': 'Manualの1次はQを使用しません。プリセットでは次数・Qを自動決定し、NTM4ではLobeを使用します。',
    'Input shaping is shared with IIR Auto EQ and applies to every FIR Auto Gain section. Per-section smoothing and correction limits follow shaping.': '入力整形はIIR Auto EQと共通設定です。すべてのFIR Auto Gainに適用します。各フィルターの平滑化・補正量制限は、その後に適用します。',
    'EQ input was rejected. Check the field and allowed range:': 'EQの入力を反映できませんでした。項目と許容範囲を確認してください：',
    "Displayed response": "表示する特性",
    "Gain + Phase": "ゲイン＋位相",
    "No filters in this group.": "このグループにEQはありません。",
    "Start Hz": "開始 Hz",
    "End Hz": "終了 Hz",
    "End Hz (0=Nyquist)": "終了 Hz（0=Nyquist）",
    "Smoothing 1/oct (0=OFF)": "平滑化 1/oct（0=OFF）",
    "Max boost dB": "最大ブースト dB",
    "Max cut dB": "最大カット dB",
    "Ripple dB": "リップル dB",
    "Stop dB": "阻止域減衰 dB",
    "Lobe dB": "Lobe dB",
    "Phase °": "位相 °",
    "NTM4": "NTM4",
    "iir_ntm4": "NTM4（IIR）",
    "NTM4 IIR(2 Biquads)": "NTM4 IIR（Biquad 2段）",
    "Lobe Height (dB)": "Lobe Height (dB)",
    "Match NTM4 crossover": "NTM4合成位相に一致",
    "Display FFT": "表示解析のFFT倍率",
    # Application pages
    "Project": "スピーカーパッケージ管理",
    "Speaker Package": "スピーカーパッケージ",
    "Driver Profiles": "スピーカー測定データ",
    "DSP System": "DSPシステム",
    "PhaseEQ": "音の補正・フィルター設計",
    "Library": "ライブラリ",
    "Measure": "マイク測定",
    "Input": "入力",
    "Input Profile": "入力プロファイル",
    "Response Processing": "応答処理",
    "Preferences": "環境設定",
    "Backup & Restore": "バックアップと復元",
    # Retain the unique legacy reverse-lookup alias; the message catalog displays 設定.
    "Application": "アプリケーション",
    "Open Backup & Restore": "バックアップと復元を開く",
    "Import Driver Database JSON": "Driver Database JSONを読み込む",
    "Target": "目標特性",
    "IIR EQ": "IIRイコライザー",
    "IIR": "IIR",
    "Gain": "ゲイン",
    "Gain range": "ゲイン表示幅",
    "Phase": "位相",
    "All Pass": "オールパス",
    "Linear HP / LP": "リニアフェーズHP・LP",
    "IIR HP / LP": "IIR HP・LP",
    "Gain EQ": "ゲインEQ",
    "Phase EQ": "位相EQ",
    "Auto Gain EQ": "自動ゲインEQ",
    "Auto Phase EQ": "自動位相EQ",
    "Auto Gain": "自動ゲイン",
    "Auto Phase": "自動位相",
    "Linear FIR": "出力帯域分割",
    "Output Band Split": "出力帯域分割ページ",
    "Linear Phase FIR": "リニアフェーズFIR",
    "Export": "書き出し",
    # Measure categories
    "Mic input": "マイク入力",
    "ESS": "ESS信号",
    "ESS setup": "ESS設定",
    "Calibration": "マイク校正・音圧校正",
    "Processing": "ゲート・マージ処理",
    "Gate / merge": "ゲート/合成",
    "Capture": "測定開始・収録設定",
    "Restore": "測定セッション読込",
    "Session": "セッション",
    "ESS Generator": "ESS生成画面",
    "Create ESS": "ESS生成",
    "ESS Library": "ESSライブラリ",
    # Project, database, input, and export categories
    "Project DB": "プロジェクトDB",
    "Design Library": "デザインライブラリ",
    "Packages": "パッケージ一覧",
    "Projects": "プロジェクト一覧",
    "Identity": "識別情報",
    "Export Label": "書き出し名",
    "Analysis Policy": "解析ポリシー",
    "Project info": "プロジェクト情報",
    "FIR / Analysis": "FIR・解析条件",
    "Design": "設計",
    "Settings": "設定",
    "Common Settings": "共通設定",
    "Open Common Settings": "共通設定を開く",
    "Measurements": "測定データ",
    "Add measurement": "測定データを追加",
    "Saved measurements": "登録済み測定データ",
    "Advanced registration": "詳細登録",
    "Measurement type": "測定データの種類",
    "Speaker specs": "スピーカー仕様",
    "Driver Database": "ドライバーデータベース",
    "Source": "入力ソース",
    "Input source": "入力元",
    "Select measurement": "測定データを選択",
    "Select from Library": "ライブラリから選択",
    "Speaker input": "スピーカー入力",
    "Mic Calibration": "マイク校正",
    "Mic Cal": "マイク校正（略称）",
    "Impedance": "インピーダンス測定",
    "Phase / Timing": "位相・タイミング",
    "Timing": "タイミング",
    "Response Processing": "応答処理",
    "Input process": "入力処理",
    "レベル合わせ": "レベル合わせ",
    "INPUT": "出力チャンネル入力",
    "Presets": "プリセット",
    "Target presets": "ターゲットプリセット",
    "Target source": "ターゲット元",
    "Target source content": "ターゲット元の内容",
    "Gain + Phase": "ゲイン＋位相",
    "Complex Gain": "複素音圧",
    "Gain only": "ゲインのみ",
    "Target edit": "ターゲット編集",
    "Use in PhaseEQ": "PhaseEQで使用",
    "Register current": "現在のTargetを登録",
    "Save revision": "新しいリビジョンを保存",
    "Archive selected shared Target": "選択中の共通Targetをアーカイブ",
    "Preview revision": "リビジョンをプレビュー",
    "Restore as new revision": "新しいリビジョンとして復帰",
    "Files": "ファイル",
    "System": "システム",
    "Setup": "構成",
    "System Setup": "システム構成",
    "Routing": "ルーティング",
    "Signal Flow": "信号経路",
    "Output Channels": "出力チャンネル",
    "Band Setup": "帯域設定",
    "Crossover & Alignment": "クロスオーバーとアライメント",
    "Way": "ウェイ",
    "Alignment": "アライメント",
    "FIR Gain": "FIRゲイン",
    "FIR Phase": "FIR位相",
    "FIR EQ": "FIRイコライザー",
    "FIR EQ view": "FIR EQ表示",
    "IIR EQ view": "IIR EQ表示",
    "Open FIR EQ": "FIRイコライザーを開く",
    "Open Linear FIR": "リニアFIRを開く",
    "Gain · PEQ": "ゲイン・PEQ",
    "Gain · High Pass": "ゲイン・ハイパス",
    "Gain · Low Pass": "ゲイン・ローパス",
    "Linear-phase LR2": "リニアフェーズLR2",
    "Linear-phase LR4": "リニアフェーズLR4",
    "Gain · High Shelf": "ゲイン・ハイシェルフ",
    "Gain · Low Shelf": "ゲイン・ローシェルフ",
    "Gain · High Tilt": "ゲイン・ハイチルト",
    "Gain · Low Tilt": "ゲイン・ローチルト",
    "Phase · PEQ": "位相・PEQ",
    "Phase · High Shelf": "位相・ハイシェルフ",
    "Phase · Low Shelf": "位相・ローシェルフ",
    "Phase · All Pass": "位相・オールパス",
    "Phase · Tilt": "位相・チルト",
    "Auto Gain · Section": "自動ゲイン・区間",
    "Auto Phase · Section": "自動位相・区間",
    "Files / Export": "ファイル・書き出し",
    "Continuous ESS": "連続ESS測定",
    "Test input": "テスト入力",
    "All inputs": "全入力",
    "EQ / FIR": "EQ・FIR",
    "Crossover": "クロスオーバー",
    "Crossover implementation": "帯域分割の実装場所",
    "All crossovers": "全出力クロスオーバー",
    "DSP": "DSPで帯域分割",
    "External passive": "外部パッシブネットワーク",
    "External active": "外部アクティブネットワーク",
    "Output": "出力",
    "Way / Target": "ウェイ・ターゲット",
    "Level / Delay": "レベル・ディレイ",
    "Kaiser FIR": "カイザーFIR",
    "IIR": "IIRフィルター",
    "Linear phase LR2": "LR2目標リニアフェーズFIRクロス",
    "Diagnostics": "診断",
    "Check": "確認",
    "Extension": "帯域拡張",
    "Smoothing": "スムージング",
    "Gain shift": "ゲインシフト",
    "Final FIR": "最終FIR",
    "Band Split Filters": "帯域分割フィルター",
    "FIR Filter": "FIRフィルター",
    "FIR Filter list": "FIRフィルター一覧",
    "FIR Filter output": "FIRフィルター出力",
    "Output formats": "出力形式設定",
    "Formats": "出力形式",
    "Downloads / Backup": "ダウンロード・バックアップ",
    "Downloads": "ダウンロード",
    # Filter and result categories
    "PEQ / Shelf": "PEQ・シェルフ",
    "PEQ / Shelf / All-pass": "PEQ・シェルフ・オールパス",
    "Tilt": "チルト",
    "Linear": "リニア",
    "Linear Phase LR2": "LR2目標リニアフェーズFIR",
    "Error": "誤差",
    "Response Advisor": "応答アドバイザー",
    "Wavelet": "ウェーブレット",
    "Gain / Phase": "ゲイン・位相",
    "App diagnostics": "アプリ診断",
    "Group Delay": "群遅延",
    "Step": "ステップ応答",
    "Impulse": "インパルス応答",
    "Input details": "入力詳細",
    "FIR Filter cofs": "FIR係数・窓関数",
    "Cosine Tapered window": "コサインテーパー窓",
    "Input info": "入力情報",
    "Preview": "プレビュー",
    "Selection preview": "選択内容のプレビュー",
    "Measurement Preview": "測定データのプレビュー",
    "Predicted Response": "予測応答",
    "System Response": "システム応答",
    "Summed Response": "合成応答",
    "Final Output": "最終出力",
    "Signal Path": "最終信号経路",
    "Time Response": "時間応答",
    "After Input IIR": "入力IIR後",
    "After Routing": "ルーティング後",
    "After Output IIR": "出力IIR後",
    "After Crossover / Alignment": "クロスオーバー・アライメント後",
    "After FIR": "FIR後",
    "Load Profile": "プロファイルを読込",
    "Save Design": "設計を保存",
    "Archive": "アーカイブ",
    "Recalculate": "再計算",
    "Stop Measuring": "測定を終了",
    "Abort Measurement": "測定を中止して破棄",
    "Auto (40 dB)": "自動（40 dB）",
    "20 dB": "20 dB幅",
    "40 dB": "40 dB幅",
    "60 dB": "60 dB幅",
    "80 dB": "80 dB幅",
    "120 dB": "120 dB幅",
    "Not applied": "未適用",
    "Response": "周波数特性",
    "FIR": "FIR特性",
    "Advisor": "アドバイス",
    # Measurement segmented controls
    "Wavelet Hybrid": "ウェーブレット・ハイブリッド",
    "Positive peak": "正側ピーク",
    "Negative peak": "負側ピーク",
    "Absolute peak": "絶対値ピーク",
    "Energy centroid": "エネルギー重心",
    "Origin": "作成元",
    "Family / preset": "方式／プリセット",
    "Target EQ": "ターゲットEQ",
    "Manual": "手動",
    "ESS Library file": "ESSライブラリの実波形",
    "PhaseEQ nominal ESS": "PhaseEQ公称ESS",
    "USB microphone": "USBマイク",
    "Analog microphone + audio interface": "アナログマイク＋オーディオインターフェース",
    "IR peak — external ESS": "IRピーク・外部ESS",
    "Timing marker — external ESS": "タイミングマーカー・外部ESS",
    "Tweeter reference — external ESS": "ツイーター基準・外部ESS",
    "Reference Tweeter": "基準ツイーター",
    "Target Speaker": "測定対象スピーカー",
    "Auto ±": "自動 ±",
    "Positive +": "正極性 +",
    "Negative −": "負極性 −",
    "Hold edge": "端点を保持",
    "No correction": "補正なし",
    "Manual / extended file": "手動・拡張ファイル",
    "Auto": "自動",
    "Force": "強制",
    "Off": "オフ",
    "Latest": "最新のみ",
    "All retained": "保持分すべて",
    "Strict": "厳格",
    "Standard": "標準",
    "Final": "最終結果",
    "Lenient": "緩やか",
    "Raw": "生データ",
    "Denoised": "ノイズ低減済み",
    "Quality": "品質",
    "Standard Merged": "標準マージ応答",
    "Final merged": "最終合成応答",
    "Denoised Merged": "ノイズ低減マージ応答",
    "Averaged Merged": "平均マージ応答",
    "Selected Merged": "選択ショットのマージ応答",
    "Selected Ungated": "選択ショットのゲート前応答",
    "Selected Gated": "選択ショットのゲート後応答",
    "Selected full": "選択ショットのFull応答",
    "Selected gated": "選択ショットのGated応答",
    "system_channel": "システム・チャンネル別",
    "combined_room": "L+R確認用",
    "driver": "ドライバー単体・近接",
    "mic_calibration": "マイク校正データ",
    "impedance": "インピーダンス",
    "correction_input": "補正入力",
    "verification_only": "確認専用",
    "calibration": "校正",
    "archive": "保管のみ",
    "Estimated dB SPL": "推定音圧レベル",
    "dB SPL": "音圧レベル",
    "dBFS RMS": "デジタル入力レベル",
    "Frequency": "周波数指定",
    "Nyquist": "ナイキスト周波数",
    "-80 dB": "-80 dB未満を非表示",
    "-60 dB": "-60 dB未満を非表示",
    "Source - Target": "入力と目標の差分",
    # ESS generator presets
    "General measurement": "一般測定・推奨",
    "Quick check": "クイック確認",
    "Compatibility": "互換性重視",
    "Precision": "高精度",
    "Tweeter extended": "ツイーター拡張",
    "Noisy environment": "騒音環境",
    "Custom": "カスタム",
    "Both": "左右両方",
    "Left only": "左のみ",
    "Right only": "右のみ",
    "Machine-detectable timing marker": "機械検出用タイミングマーカー",
    # Action buttons
    "Abort": "中止",
    "Add": "追加",
    "Run Auto IIR": "IIR自動調整を実行",
    "Clear Auto IIR": "自動IIRを削除",
    "Reset Auto IIR settings": "設定を初期値に戻す",
    "Add current": "現在設定を追加",
    "Apply": "適用",
    "Apply to Input": "入力に適用",
    "Apply target to DSP System": "TargetをDSPシステムへ適用",
    "Apply Gate / Center": "ゲート・センターを適用",
    "Apply Gate / Merge": "ゲート・マージを適用",
    "Auto range": "自動範囲",
    "Apply first": "最初の候補を適用",
    "Apply generator preset": "生成プリセットを適用",
    "Apply measurements": "測定データを適用",
    "Apply spec": "仕様を適用",
    "Capture calibration level (1 s)": "校正レベルを1秒取得",
    "Estimate microphone sensitivity (1 s)": "マイク感度を1秒で推定",
    "Capture SPL meter comparison (1 s)": "音圧計比較を1秒取得",
    "Accept sound pressure calibration": "音圧校正を採用",
    "Cancel": "キャンセル",
    "Clear reference": "参照を解除",
    "Delete": "削除",
    "Delete selected user preset": "選択中ユーザープリセットを削除",
    "Demote to User": "ユーザー項目へ移動",
    "Duplicate": "複製",
    "Open Library": "ライブラリを開く",
    "Open Target editor": "Target編集を開く",
    "Go to Input": "Inputへ進む",
    "Back to live": "ライブ結果へ戻る",
    "Open Measure": "マイク測定を開く",
    "Fetch URL": "URLから取得",
    "Create ESS files": "ESSファイルを生成",
    "Create level-check WAV": "音量確認WAVを生成",
    "Create marker version": "タイミングマーカー付き版を生成",
    "Find measurements": "測定データを探す",
    "Find speaker specs": "スピーカー仕様を探す",
    "Import measurements JSON": "測定JSONを読み込む",
    "Import specs JSON": "仕様JSONを読み込む",
    "Load into form": "フォームへ読み込む",
    "Load selected": "選択項目を読み込む",
    "Load session": "セッションを読み込む",
    "Lower 10 dB": "10 dB下げる",
    "Move down": "下へ移動",
    "Move up": "上へ移動",
    "New form": "新規フォーム",
    "Open speaker specs": "スピーカー仕様を開く",
    "Parse raw text": "貼り付けテキストを解析",
    "Prepare snapshot": "スナップショットを準備",
    "Promote to Built-in": "組み込み項目へ移動",
    "Prepare ZIP": "ZIPを準備",
    "Download ZIP": "ZIPをダウンロード",
    "Rebuild Final": "最終結果を再構築",
    "Recalculate selected Wavelet": "選択ショットのウェーブレットを再計算",
    "Refresh input devices": "入力機器を再検索",
    "Save to Library": "ライブラリへ保存",
    "Restore defaults": "初期設定を復元",
    "Reset defaults": "初期設定に戻す",
    "Restore from ZIP": "ZIPから環境を復元",
    "Apply loaded settings": "読み込んだ設定を適用",
    "Restore saved settings": "保存済み設定を復元",
    "Save current settings": "現在設定を保存",
    "Register unit": "マイク個体を登録",
    "Raise 10 dB": "10 dB上げる",
    "Reset selection": "選択を解除",
    "Restore Target settings": "目標特性設定を復元",
    "Restore to Input": "入力へ復元",
    "Use in Input": "入力に使用",
    "Use saved in Input": "保存したデータを入力に使用",
    "Run Post denoise": "後処理ノイズ低減を実行",
    "Post process": "後処理",
    "Run diagnostics": "診断を実行",
    "Save impedance": "インピーダンスを保存",
    "Save mic": "マイクデータを保存",
    "Save mic file": "マイクファイルを保存",
    "Save speaker": "スピーカーデータを保存",
    "Save speaker file": "スピーカーファイル一式を保存",
    "Save as new": "別レコード保存",
    "Save and complete": "保存して完了",
    "Save form": "フォームを保存",
    "Save new": "新規保存",
    "Sort by frequency": "周波数順に並べ替え",
    "Start": "開始",
    "Start noise check": "暗騒音測定を開始",
    "Start download watch": "ダウンロード監視を開始",
    "Stop": "停止",
    "Stop watch": "監視を停止",
    "Sync app name": "アプリ名と同期",
    "Update": "更新",
    "Update selected": "選択項目を更新",
    "Edit DSP setup": "DSP構成を編集",
    "Use metadata": "メタデータを使用",
    "Validate and register selected files": "選択ファイルを検証・登録",
    # Headings and compact status labels
    "Measurement prep / results": "測定準備・結果",
    "Prep flow": "測定準備フロー",
    "View settings": "表示設定",
    "Result select": "結果選択",
    "Current input": "現在の入力",
    "Library status": "ライブラリ状態",
    "Measurement actions": "測定操作",
    "Session ZIP": "セッションZIP",
    "Cancel countdown": "開始カウントダウンをキャンセル",
    "Clear and start": "結果をクリアして開始",
    "Apply selected": "選択項目を適用",
    "Apply Target": "ターゲットを適用",
    "Save Group Target": "グループターゲットを保存",
    "Clear current": "現在の設定を解除",
    "Continue to Input": "入力設定へ進む",
    "Continue to Target": "ターゲット設定へ進む",
    "Clear and load session": "結果をクリアしてセッション読込",
    "Cancel load": "読込をキャンセル",
    "FIR Filter formats": "FIRフィルター形式",
    "Measurement settings": "測定設定",
    "Measurement results": "測定結果",
    "Measurement control": "測定コントロール",
    "Done shots": "完了shot",
    "Accepted shots": "採用shot",
    "Start delay": "開始までの遅延時間",
    "Save": "保存",
    "Clear and start": "結果をクリアして開始",
    "App diagnostics status": "アプリ診断ステータス",
    "Final clock correction": "最終結果のClock補正",
}
JAPANESE_UI_LABELS.update({"Multiway Assignment": "マルチウェイに割り当て", 'Measurement List & Use': '測定一覧・使用', 'Register Measurement': '測定データを登録', 'Measurement Notes': '測定条件・メモ', 'Calibration Library': '校正データ一覧・登録', 'Microphone Profiles': 'マイクプロファイル', 'Speaker Specifications': 'スピーカー仕様データベース（任意）'})
JAPANESE_UI_LABELS.update({"Mic Library": "マイク校正データ管理", "Mic Profiles": "マイク個体管理", "Speaker Specs": "スピーカー仕様管理"})
JAPANESE_UI_LABELS.update({
    "Room acoustic correction (Room EQ)": "室内音響補正（ルームEQ）",
    "Use a separate correction curve for frequency-response changes caused by floor and wall reflections at the listening position. Only magnitude is affected; phase and timing remain unchanged.": "床・壁などの反射による試聴位置の周波数特性の変化を、主ターゲットとは別の補正カーブで扱います。振幅だけに適用し、位相と時間基準は変更しません。",
    "Load correction curve": "補正カーブを読み込む",
    "Unable to load. The current correction curve has been retained.": "読み込めませんでした。現在の補正カーブを保持しています。",
    "Apply room acoustic correction": "室内音響補正を適用",
    "Correction curve direction": "補正カーブの適用方向",
    "Add": "加算",
    "Subtract": "減算",
    "With the 1 m reference as design input, add a reference-minus-seat correction, or subtract a seat-minus-reference change. Remove the distance-related level offset before comparing.": "1mの基準を設計入力にする場合、基準−試聴位置の補正カーブは加算、試聴位置−基準の変化量は減算します。距離による音量差を除いて比較してください。",
    "If the seat measurement is also the design input, avoid applying the same room correction twice.": "試聴位置の測定を設計入力にも使う場合は、同じルーム補正を重ねないでください。",
    "Use frequency and dB columns. The delta is 0 dB outside the input range; phase columns are ignored.": "周波数・dBの列を使用します。入力範囲外は0 dB差分とし、位相列は使用しません。",
    "Save correction curve": "補正カーブを保存",
    "Clear correction curve": "補正カーブを解除",
})
JAPANESE_UI_LABELS.update({
    'Create a correction curve in REW': 'REWで補正カーブを作る',
    '1. After adjusting the crossover, EQ and timing, turn room correction OFF and measure a reference response. Place the microphone 1 m in front, on the axis through the midpoint between the woofer and tweeter centres, with both drivers playing. Set the gate after inspecting reflections in the IR, and merge a near-field measurement for the bass.': '1. クロスオーバー・EQ・時間合わせ後、室内音響補正をOFFにして基準特性を測定します。正面1m、ウーファーとツイーターの中心間の中点を測定軸とし、両ユニットを同時に鳴らします。IRで反射を確認してゲートを設定し、低域は近接測定と合成します。',
    '2. Keep the speaker settings fixed and measure the seats 3–6 m away with the microphone at seated ear height. Include floor reflections at the seats instead of using the short reference gate to remove them. Measure left and right speakers separately.': '2. スピーカー側の設定を固定し、3〜6mの各席で着座時の耳の高さにマイクを置いて測定します。試聴位置は床反射を含めるため、基準測定と同じ短いゲートで反射を除去しません。左右のスピーカーは別々に測ります。',
    '3. In REW All SPL, select the seat measurements, use Align SPL... over a reliable common frequency band, then RMS average. Match the reference and averaged response levels over the same band. Avoid phase cancellation between positions from Vector average.': '3. REWのAll SPLで試聴位置の測定を選び、Align SPL...で信頼できる共通帯域の音量をそろえてからRMS averageで平均します。基準特性と平均特性も同じ帯域でレベルを合わせます。Vector averageによる位置間の位相相殺を避けます。',
    '4. In Trace arithmetic, set A to the reference and B to the seat average, then generate A / B. The magnitude ratio in dB is reference minus seat, giving an additive correction curve. Do not use A − B, which subtracts acoustic pressures. For magnitude-only comparison, export both windowed responses as text without phase columns and re-import them before the calculation.': '4. Trace arithmeticでAを基準特性、Bを試聴位置平均としてA / Bを生成します。振幅比のdB値は「基準−試聴位置」で、加算用の補正カーブになります。A − Bは音圧の減算なので使いません。位相を使わない比較では、窓設定済みの両応答を位相列なしのテキストへ出力・再読込してから演算します。',
    '5. Compare smoothing of roughly 1/6 to 1/3 octave and retain trends shared by the seats. Limit boosts into deep narrow dips and exclude bands where the reference is unreliable. Edit the exported frequency/dB data to set any required limits and return the curve to 0 dB at its band edges.': '5. 1/6〜1/3オクターブの平滑化を目安に比較し、複数席に共通する傾向を残します。深く狭い谷の持上げは抑え、基準測定が信頼できない帯域は除外します。必要な上限制限と帯域端の0dBへの調整は、書き出した周波数・dBデータを編集して行います。',
    '6. Use Export measurement as text, load the correction curve here and select Add. After enabling correction, update and export the EQ, remeasure the same seats and compare ON/OFF. This is a response file, separate from EQ filter settings text.': '6. Export measurement as textで補正カーブを出力し、ここで読み込んで「加算」を選びます。適用をONにした後はEQを更新・出力し、同じ席で再測定してON/OFFを比較します。EQフィルター設定のテキストとは別のファイルです。',
    'Use these instructions to prepare a curve in REW. To try the in-app builder, load reference and seat text responses under Create correction from measurements (Experimental). Review the seat predictions before loading the result into Room EQ.': 'この手順はREWでカーブを作る場合に使用します。アプリ内で試す場合は「測定から補正カーブを作る（試用）」へ基準と各席のテキストを読み込みます。生成後は各席の予測を確認してから補正欄へ読み込みます。',
})
JAPANESE_UI_LABELS.update({'Create correction from measurements (Experimental)': '測定から補正カーブを作る（試用）', 'Load the 1 m combined reference and seat measurements to try spatial averaging, three-band smoothing and correction limits. Turn OFF Room EQ and its corresponding playback DSP room correction; keep crossover, driver EQ, levels and timing fixed. Generating a preview does not change the current correction.': '1m合成基準と各席の測定を読み込み、平均化・3帯域平滑化・補正制限を試します。室内音響補正（ルームEQ）と対応する再生DSPのルーム補正をOFFにし、クロス・ユニットEQ・レベル・時間合わせは固定して測ります。生成だけでは現在の補正を変更しません。', '1 m combined reference measurement': '1m合成基準の測定', 'Seat measurements (select multiple)': '各席の測定（複数選択）', 'Use continuous Hz/dB data; phase columns are ignored. Process left and right separately. Choose a reliable range based on gating and near-field merging.': 'Hz・dBの連続範囲を使用し、位相列は使いません。左右は別々に処理します。ゲート・近接合成の信頼帯域を指定してください。', 'Spatial average method': '空間平均の方式', 'Power average': '電力平均', 'Trimmed power average (5+ positions)': 'トリム電力平均（5測点以上）', 'dB average': 'dB平均', 'Amplitude average': '振幅平均', 'Remove the top and bottom 20% at each frequency (at least one position per tail). This may remove genuine spatial differences; compare with the regular power average.': '各周波数で上下各20%（最低各1測点）を除外します。本当の位置差まで除く場合があるため、通常の電力平均とも比較してください。', 'Remove overall level offsets over a common band': '共通帯域で全体レベル差を除く', 'Level matching lower bound [Hz]': 'レベル合わせ下限 [Hz]', 'Level matching upper bound [Hz]': 'レベル合わせ上限 [Hz]', 'Correction lower bound [Hz]': '補正下限 [Hz]', 'Correction upper bound [Hz]': '補正上限 [Hz]', 'Low-mid boundary [Hz]': '低中域の境界 [Hz]', 'Mid-high boundary [Hz]': '中高域の境界 [Hz]', 'Low smoothing [oct FWHM]': '低域の平滑化 [oct FWHM]', 'Mid smoothing [oct FWHM]': '中域の平滑化 [oct FWHM]', 'High smoothing [oct FWHM]': '高域の平滑化 [oct FWHM]', 'Maximum boost [dB]': '最大ブースト [dB]', 'Maximum cut [dB]': '最大カット [dB]', 'Measured-seat worsening limit [dB]': '測定席の悪化上限 [dB]', 'Three bands blend over 1/3 octave; each correction edge returns to 0 dB over 1/3 octave. The worsening limit applies to input samples, not unmeasured seats or realized filters.': '3帯域は1/3octで滑らかに接続し、補正帯域の端を各1/3octで0dBへ戻します。悪化上限は入力サンプル上の制限で、未測定席や実際のフィルターを保証しません。', 'Generate and review correction': '補正カーブを生成して確認', 'Generation failed. The current correction curve has not been changed.': '生成できませんでした。現在の補正カーブは変更していません。', 'Save generated curve as JSON': '生成カーブをJSONで保存', 'Save settings and per-seat results': '生成条件と各席の結果を保存', 'Loading replaces the current correction with Add and OFF. After checking it, enable correction, update/export EQ and remeasure.': '読込み操作で現在の補正を置き換え、加算・OFFにします。確認後にONにし、EQを更新・出力して再測定してください。', 'Load generated curve into Room EQ': '生成カーブを補正欄へ読み込む', 'Generated preview (not applied)': '生成結果（未適用）', 'Room reference': '室内補正用の基準', 'Room spatial average': '試聴位置の空間平均', 'Room predicted after correction': '室内補正後の予測', 'Room correction curve': '生成した室内補正カーブ', 'Measurement position': '測点', 'Level offset [dB]': 'レベル移動 [dB]', 'Before RMS [dB]': '補正前RMS [dB]', 'Predicted after RMS [dB]': '補正後予測RMS [dB]', 'Maximum worsening [dB]': '最大悪化 [dB]', 'Errors are relative to the reference, equally weighted in log frequency within the correction band. After-correction values are predictions from input data, not measurements or listening scores.': '補正帯域内・log周波数等重みの基準との差を表示します。補正後は入力データからの予測で、実測・聴感の評価ではありません。'})
JAPANESE_UI_LABELS.update({'Individual measurements before averaging: input and predicted output': '平均化前の各測定：入力と補正後予測', 'Measurement position to compare': '比較する測点', 'Room seat input': '入力（平均化前）', 'Room seat predicted output': '補正後予測', 'Prediction adds the generated curve to each level-aligned seat response before averaging or smoothing. Source files are unchanged. Distinguish it from realized IIR/FIR responses and remeasurement.': 'レベル合わせ後・平均化と平滑化前の各席データへ生成カーブを加算した予測です。元ファイルは変更しません。設計済みIIR/FIRの実現応答や再測定とは区別して確認してください。'})
JAPANESE_UI_LABELS.update({'Apply and save': '適用・保存', 'Create and evaluate (Experimental)': '作成・評価（試用）'})
JAPANESE_UI_LABELS.update({'For measurements, use Create and evaluate (Experimental), load the generated result, then use Apply and save. Load existing correction curves under Apply and save.': '測定から作る場合は「作成・評価（試用）」→生成結果の読込み→「適用・保存」の順に進みます。既存の補正カーブは「適用・保存」で読み込みます。', 'Load a curve, check its direction and contents, then enable it. Update and export the EQ, then remeasure the same seats.': 'カーブを読み込み、適用方向と内容を確認してONにします。その後、EQを更新・出力して同じ席で再測定してください。', '**1. Load measurements**': '**1. 測定データを読み込む**', '**2. Set averaging and level matching**': '**2. 平均化とレベル合わせを設定する**', '**3. Set correction band and limits**': '**3. 補正する帯域と上限を設定する**', 'An additive correction curve has been generated. Compare the seat predictions; to use it, select Load generated curve into Room EQ and continue under Apply and save.': '加算用の補正カーブを生成しました。各席の補正前後を比較し、使う場合は「生成カーブを補正欄へ読み込む」を押して「適用・保存」へ進みます。'})
JAPANESE_UI_LABELS.update({'Smoothing details': '平滑化の詳細'})
JAPANESE_UI_LABELS.update({
    'Automatically save each measurement position': '測点ごとに自動保存する',
    'Combine three accepted captures into one result and save an FRD and a Library original after capture stops. External playback continues; stop it before moving the microphone.': '品質条件を満たす3回を1件に統合し、収録終了後にFRDと測定ライブラリへ保存します。外部プレーヤーの再生は停止しないため、完了後に止めてからマイクを移動してください。',
    'Position name (e.g. 1 m reference, centre seat at 3 m)': '測点名（例：基準1m、客席3m中央）',
    'Measurement distance [m]': '測定距離 [m]',
    'Save folder': '保存フォルダー',
    'This folder is on the PC running PhaseEQ. Enter its path or select it below.': 'PhaseEQを実行しているPCのフォルダーです。パスを入力するか、下の一覧で選択します。',
    'Select a folder': 'フォルダーを選択',
    'Destination folder': '移動先フォルダー',
    'Open selected folder': '選択したフォルダーへ移動',
    'Cannot open the folder. Check the save path.': 'フォルダーを開けません。保存先のパスを確認してください。',
    'Filename prefix': 'ファイル名の先頭文字列',
    'Gated response (1 m reference)': 'ゲートあり（1m基準）',
    'Response including reflections (listening position)': '反射を含む応答（試聴位置）',
    'Response to save': '保存する応答',
    'Check the first reflection in the IR and set the gate. Merge near-field bass separately.': 'IRの最初の反射を確認し、ゲートを設定してください。低域の近接合成は別途行います。',
    'Gate start [ms]': 'ゲート開始 [ms]',
    'Gate end [ms]': 'ゲート終了 [ms]',
    'Filename: prefix_YYYYMMDD_HHMMSS.frd (capture completion time, in seconds). Existing files are not overwritten.': 'ファイル名：先頭文字列_YYYYMMDD_HHMMSS.frd（測定終了日時・秒単位）。同名ファイルは上書きしません。',
    'Select left or right and measure the speakers separately for position saving.': '測点保存では左または右を選択し、左右スピーカーを別々に測定してください。',
    'File saving is incomplete. The measurement result is retained.': 'ファイル保存が完了していません。測定結果を保持しています。',
    'Save folder for retry': '再試行の保存フォルダー',
    'Retry saving': '保存を再試行',
    'Position saved. Stop the external player before moving the microphone.': '測点の保存が完了しました。外部プレーヤーを停止してからマイクを移動してください。',
    'Positions saved this session (latest 32)': '今回保存した測点（最新32件）',
    'Move the microphone and prepare the next position': 'マイクを移動して次の測点を準備',
    'Select an existing save folder.': '保存先には既存のフォルダーを選択してください。',
    'Use a prefix of up to 100 characters without path separators or reserved symbols.': '先頭文字列は100文字以内とし、パス区切り・予約記号を除いてください。',
    'Windows reserved device names cannot be used as prefixes.': '先頭文字列にWindowsの予約名は使用できません。',
    'Enter a position name of up to 200 characters without line breaks.': '測点名を改行なし・200文字以内で入力してください。',
    'Set the measurement distance between 0.01 and 100 m.': '測定距離は0.01〜100mの範囲にしてください。',
    'Select a gated response or a response including reflections.': '応答はゲートあり／反射を含む応答から選択してください。',
    'Check the gate start/end order and range.': 'ゲート開始・終了の順序と範囲を確認してください。',
    'No valid frequency response is available to save.': '保存できる有効な周波数応答がありません。',
    'Wait for integration after quality acceptance.': '品質判定後の統合完了を待ってください。',
    'The save folder or file format does not match.': '保存先フォルダーとファイル形式が一致しません。',
    'A file with the same name exists. Change the prefix or save folder.': '同名ファイルがあります。先頭文字列または保存先を変更してください。',
})

JAPANESE_UI_LABELS.update({
    'UMIK-2 internal PGA matches calibration AGain ({gain:g} dB)': 'UMIK-2の内部PGAが校正AGain（{gain:g} dB）と一致することを確認しました',
    'Internal PGA is separate from OS input volume. PhaseEQ cannot read the current UMIK-2 PGA. Check that it matches calibration AGain using the manufacturer tool or a known unchanged calibration setting. If unsure, leave this unchecked. Do not change PGA during capture; stop and repeat setup after any change.': '内部PGAはOSの入力音量とは別の設定です。PhaseEQはUMIK-2の現在のPGAを取得できません。メーカーの設定ツール、または校正時からPGAを変更していないことが分かる設定履歴で、校正AGainとの一致を確認してください。不明な場合はチェックしないでください。収録中はPGAを変更せず、変更後は停止して準備からやり直してください。',
})


JAPANESE_UI_LABELS.update({
    'Shared with Left': 'Leftと共通',
    '← shares the Left setting. Edit Left to update Right. Shared SUB retains its settings when the L/R mode changes.': '←はLeftと共通です。Left側で編集するとRight側にも反映します。共通SUBは左右モードを切り替えても設定を保持します。',
    'Legacy independent SUB': '従来の左右独立SUB',
    'Legacy EQ and inputs remain. Calculation and input write-back are paused until adoption is reviewed. Open the legacy migration list to select a source.': '旧設定のEQ・入力が残っています。引き継ぎ確認が済むまで計算・入力の書き戻しを停止します。「旧設定の選択・移行一覧を開く」で採用元を選んでください。',
    'Start with new settings without adopting legacy settings': '旧設定を引き継がず、新規設定として開始する',
    'Review legacy adoption under System configuration > Common 12 outputs, storage and migration on the left. Legacy EQ and inputs are retained.': '旧設定の引き継ぎ確認が必要です。左側の「システム構成」→「共通12出力・保存と移行」を開いてください。旧EQ・入力は保持しています。',
    'Reset (no selected source)': '初期化（採用元なし）',
    'Back up current edits as a recovery revision, reset all 12 outputs, then import matching band roles and sides. If loading fails, keep the current active settings.': '現在の編集内容を復帰用Revisionへ退避し、内部12出力すべてを初期化してから、採用元の帯域役割と左右を照合して取り込みます。読込に失敗した場合は現在の有効設定を保持します。',
    'Backup before legacy import': '旧設定読込前の退避',
    'Legacy mono before System registration': 'System登録前の旧モノラル',
    'Legacy mono Working ZIP source': '旧モノラルの作業ZIP採用元',
    'Use published Working ZIPs with matching topology, sample rate and channel IDs. Restore EQ and raw input from the latest publication of each channel.': '同じ構成・周波数・チャンネルIDの公開済み作業ZIPを使用します。各チャンネルの最新公開時点のEQと原入力を復帰します。',
    'Restore EQ and raw input from Working ZIPs, and gain, delay, polarity and tap count from the selected legacy System. Current settings are backed up as a recovery revision before adoption.': 'EQ・原入力は作業ZIPから、音量・ディレー・極性・タップ数は選択した旧Systemから復帰します。採用前の現在設定は復帰用Revisionに退避します。',
    'Legacy System for gain, delay and channel settings': '音量・ディレー等の採用元System',
    'Select a legacy System with saved gain and delay. Recovery is blocked until a source is selected.': '音量・ディレーの保存値を確認できる旧Systemを選んでください。未選択では復帰しません。',
    'Restore and save legacy mono EQ and inputs': '旧モノラルのEQ・入力を復帰して保存',
    '1. Select the legacy source System and revision.\n2. Check the current routing, current source and automatically assigned source.\n3. Save and activate the selection to back up current unsaved edits, reset all 12 outputs, then import legacy settings. Slots without a matching source are also reset.\n4. Select the Backup before legacy import revision to restore the whole pool. Save topology and routing using the System save action.': '1. 「従来設定の採用元System」とRevisionを選びます。\n2. 一覧の「現在の割当」「現在の設定元」「自動割当の取込み元」を確認します。\n3. 「選択内容を保存して有効にする」で現在の未保存編集も退避し、内部12出力すべてを初期化してから旧設定を取り込みます。対応する採用元がない枠も初期化します。\n4. 全体を戻す場合は「旧設定読込前の退避」Revisionを選び直します。構成・接続はSystemの保存操作で保存します。',
    'Legacy common SUB': '従来の左右共通SUB',
    'Previous shared SUB': '以前の共通SUB',
    'Shared SUB retains its settings when the L/R mode changes.': '共通SUBは左右モードを切り替えても設定を保持します。',
    'Reselect the shared SUB source': '共通SUBの設定元を選び直す',
    'Load the selected settings into shared SUB': '選択した設定を共通SUBへ読み込む',
})


JAPANESE_UI_LABELS.update({
    '← shares the setting with Left in the same Way. Edit Left to update Right. Hover over a reference cell to see its current value. Measurement data and EQ editing buttons remain channel-specific. Shared SUB retains its dedicated settings when the L/R mode changes. Reselect its source under System configuration > Common 12 outputs, storage and migration.': '←は同じWayのLeftと共通の設定です。Left側で編集するとRight側へ反映します。参照セルにポインターを合わせると現在値を確認できます。測定データとEQ編集ボタンはチャンネル別に残します。共通SUBは左右共通／左右独立を切り替えても専用設定を保持します。設定元の選び直しは「システム構成」の「共通12出力・保存と移行」で行います。',
})


JAPANESE_UI_LABELS.update({
    'L/R sharing policy': '左右共有の方式',
    'Switch to shared design with individual adjustment': '設計共有＋個別調整へ切り替える',
    'Restore retained legacy policy': '退避した従来方式へ戻す',
    'Restore retained new policy': '退避した新方式へ戻す',
    'Set Left/Right/shared SUB Room EQ in Multiway. The received target already includes it.': '左右・共通SUBのルームEQはマルチウェイで設定します。受信したターゲットへ反映済みです。',
    'Individual EQ': '個別',
    'IIR EQ link': 'IIR EQリンク',
    'FIR EQ link': 'FIR EQリンク',
    'Link L/R': '左右リンク',
    'Restore pre-link EQ': 'リンク前に戻す',
    'L/R and shared-SUB Room EQ': '左右・共通SUBのルームEQ',
    'Group Room EQ': 'グループ別 室内音響補正（ルームEQ）',
    'Room EQ group': '補正対象グループ',
    'Dedicated shared SUB': '共通SUB専用',
    'Apply edited group corrections': '編集したグループの補正を反映',
    'The main target is shared. Left, Right and shared SUB each add or subtract their Room EQ for graphs and PhaseEQ.': 'メインターゲットは左右共通です。室内音響補正はLeft・Right・共通SUBごとに加算／減算し、グラフとPhaseEQへ渡します。',
    'Keep the main target. Shared SUB uses its own measurement and correction instead of the L/R curves.': 'メインターゲットは保持します。共通SUBは左右のカーブを使用せず、専用の測定と補正を管理します。',
    'After applying, use Save and activate in common outputs. Update and export EQ after changing the target, then measure again at the same position.': '反映後、共通出力の「保存して有効にする」で保存します。ターゲット変更後はEQを更新・出力し、同じ位置で再測定してください。',
    'Shared design with individual adjustment: level, delay, polarity and measurement input are individual. Set IIR/FIR L/R links in the matrix.': '設計共有＋個別調整：音量・ディレー・極性・測定入力は個別、IIR／FIRの左右リンクは一覧で設定します。',
    'The legacy policy is retained. Switching seeds the current effective settings and retains the complete legacy pool. Review the result, then use Save and activate.': '従来方式を保持しています。新方式への切替時は現在の実効設定を引き継ぎ、旧設定全体を退避します。内容を確認してから「保存して有効にする」で保存します。',
    'Link IIR and FIR separately between opposite sides of the same band. Individual keeps the effective EQ when unlinking; Restore pre-link EQ restores that category. Level, polarity, delay, input, target and Room EQ are excluded.': 'IIR／FIRを同帯域の左右で別々にリンクできます。「個別」は現在のEQを残して解除し、「リンク前に戻す」はリンク開始前の該当EQへ戻します。音量・極性・ディレー・入力・ターゲット・室内音響補正はリンクしません。',
    'Set IIR/FIR L/R links in the Multiway channel matrix. Measurement input, target and Room EQ remain individual.': 'IIR／FIRの左右リンクはマルチウェイのチャンネル一覧で設定します。測定入力・ターゲット・ルームEQはリンクしません。',
    'Set the Left EQ first. Current settings are retained.': '先に左側のEQを設定してください。現在の設定を保持しています。',
    'No pre-link settings are available. Current settings are retained.': 'リンク前の設定がありません。現在の設定を保持しています。',
})

JAPANESE_UI_LABELS.update({
    'Linked EQ settings are common to both sides. Unlink the relevant EQ before independently designing against different L/R Room EQ targets.': 'リンク中のEQ設定は左右で共通です。異なるルームEQターゲットへ個別に自動設計する場合は、対象のEQリンクを先に解除してください。',
})

JAPANESE_UI_LABELS.update({
    'L/R EQ links were migrated automatically. Legacy settings are retained. Review the result, then use Save and activate.': '左右EQリンクを新方式へ自動移行しました。旧設定は退避しています。内容を確認し「保存して有効にする」で保存してください。',
    'L/R EQ link help': '左右EQリンクの使い方',
    'L/R EQ links': '左右EQリンク',
    'Check IIR or FIR separately to start linking; uncheck to keep the effective EQ of that category on both sides and unlink. Only opposite sides of the same band are linked. Choose the source and confirm replacement before linking.': 'IIR・FIRはそれぞれ一覧のチェックでリンクを開始し、チェックを外すと現在の該当EQを左右に残して解除します。同帯域の左右だけが対象で、開始時は採用元を選び、反対側のEQを置き換える前に確認します。',
    'Restore pre-link IIR': 'IIRリンク前に戻す',
    'Restore pre-link FIR': 'FIRリンク前に戻す',
    'FIR DC gain normalization': 'FIR DCゲイン正規化',
    'FIR LP overlap\n(oct, shared)': 'FIR LP重ね合わせ\n(oct・共通)',
    'FIR HP overlap\n(oct, shared)': 'FIR HP重ね合わせ\n(oct・共通)',
    'Restore pre-link EQ restores the retained category. Level, polarity, delay, measurement input, target and Room EQ are excluded. Unlink before independently designing against different L/R targets.': '「リンク前に戻す」は退避した該当EQへ戻します。音量・極性・ディレー・測定入力・ターゲット・室内音響補正はリンクしません。左右で異なるターゲットへ自動設計する場合は、先にEQリンクを解除してください。',
    'Confirm L/R EQ link': '左右EQリンクの確認',
    'Source EQ': '採用元のEQ',
    'Use Left (Left → Right)': '左を採用（左 → 右）',
    'Use Right (Right → Left)': '右を採用（右 → 左）',
    'The opposite-side EQ category will be replaced. Both previous EQ settings are retained for Restore pre-link EQ.': '反対側の該当EQを置き換えます。置換前の左右EQは退避し、「リンク前に戻す」で選び直せます。',
    'Replace and start link': '置き換えてリンク開始',
    'The EQ category on both sides will return to its pre-link settings, replacing the current EQ.': '左右の該当EQをリンク開始前の設定に戻します。現在のEQから変更されます。',
    'Restore retained pre-link EQ': 'リンク前のEQへ戻す',
    'L/R EQ links are now in the Multiway matrix. Resend legacy connections from Multiway to use the new policy.': '左右EQリンクはマルチウェイ一覧へ統合しました。旧接続はマルチウェイから再送し、新方式へ切り替えてください。',
    'Select the source on the Left or Right of the same band.': '採用元は同帯域の左または右を選択してください。',
    'The source EQ is missing. Current settings are retained.': '採用元のEQがありません。現在の設定を保持しています。',
    'Settings changed during confirmation. Try again with the latest settings.': '確認中に設定が変更されました。最新の設定でやり直してください。',
    'Change one EQ link at a time.': 'EQリンクは1項目ずつ変更してください。',
    'Additional FIR response': '追加FIR応答',
})

JAPANESE_UI_LABELS.update({
    'Confirm EQ settings change': 'EQ設定の変更を確認',
    'The target channel EQ will change. L/R link ON/OFF states remain as set in the matrix.': '対象チャンネルのEQ設定を変更します。左右リンクのON/OFFは一覧の設定を維持します。',
    'Linked EQ updates the opposite side when returned to Multiway.': 'リンク中のEQは、マルチウェイへ返却したときに反対側へも反映します。',
    'Changing: ': '変更対象：',
})

ENGLISH_UI_LABELS: dict[str, str] = {
    japanese: english for english, japanese in JAPANESE_UI_LABELS.items()
}
if len(ENGLISH_UI_LABELS) != len(JAPANESE_UI_LABELS):
    raise RuntimeError("Japanese UI labels must be unique for bidirectional lookup")


PHASEEQ_TRANSLATED_MENU_GROUPS: dict[str, tuple[str, ...]] = {
    "Page selector": (
        "Project", "Multiway Assignment", "Library", "Measurement Notes", "Mic Library", "Mic Profiles", "Speaker Specs", "Input", "Target", "IIR EQ", "FIR EQ", "Linear FIR",
        "Export", "DSP System", "Measure", "Common Settings", "Backup & Restore",
    ),
    "Measure categories": ("Mic input", "ESS setup", "Calibration", "Gate / merge", "Capture", "Session"),
    "ESS source": ("Create ESS", "ESS Library"),
    "ESS generator presets": (
        "General measurement", "Quick check", "Compatibility", "Precision",
        "Tweeter extended", "Noisy environment", "Custom",
    ),
    "ESS output channels": ("Both", "Left only", "Right only"),
    "Converted ESS output channels": ("Both", "Left only", "Right only"),
    "Project edit mode": ("Design Library", "Identity", "FIR / Analysis", "Settings"),
    "Library mode": ("Measurements", "Speaker specs"),
    "Input edit mode": ("Input source", "Timing", "Input process"),
    "Input processing type": ("Extension", "Smoothing", "Gain shift"),
    "Smoothing mode": ("Gain + Phase", "Complex Gain"),
    "Phase centering peak mode": (
        "Wavelet Hybrid", "Positive peak", "Negative peak",
        "Absolute peak", "Energy centroid", "Manual", "Off",
    ),
    "Linear FIR mode": ("FIR Filter", "Presets"),
    "Target task": ("Target presets", "Target source", "Target edit", "Files"),
    "Target source content": ("Gain + Phase", "Gain only"),
    "Target edit mode": ("Gain", "Phase"),
    "IIR EQ view": ("Gain", "Phase"),
    "FIR EQ view": ("Gain", "Phase"),
    "Gain filter group": ("PEQ / Shelf", "Tilt"),
    "Phase filter group": ("PEQ / Shelf / All-pass", "Tilt"),
    "Export edit mode": ("FIR Filter", "Formats", "Downloads"),
    "Live Result detail": ("Error", "Advisor", "Wavelet", "Group Delay", "Step", "Impulse", "Input info"),
    "Wavelet mode": ("Source", "Target", "Source - Target"),
    "ESS reference": ("ESS Library file", "PhaseEQ nominal ESS"),
    "Calibration extrapolation": ("Hold edge", "No correction", "Manual / extended file"),
    "Clock correction": ("Auto", "Force", "Off"),
    "Reprocess scope": ("Latest", "All retained"),
    "Quality gate": ("Strict", "Standard", "Lenient"),
    "Measurement result layer": ("Raw", "Final", "Denoised"),
    "Measurement result view": ("Gain / Phase", "Impulse", "Wavelet", "App diagnostics"),
    "Measurement detail": ("Impulse", "Wavelet", "Quality"),
    "Measurement DB response": (
        "Final merged", "Denoised Merged", "Averaged Merged",
        "Selected Merged", "Selected full", "Selected gated",
    ),
    "Measurement target": ("system_channel", "combined_room", "driver", "mic_calibration", "impedance"),
    "Library measurement type": ("Speaker input", "Mic Calibration", "Impedance"),
    "Measurement use": ("correction_input", "verification_only", "calibration", "archive"),
    "Measurement gain unit": ("Estimated dB SPL", "dB SPL", "dBFS RMS"),
    "ESS end mode": ("Frequency", "Nyquist"),
    "Phase mask": ("Off", "-80 dB", "-60 dB"),
    "Workspace": ("Speaker Package", "DSP System", "Measure", "Application"),
    "DSP System pages": (
        "System", "Target", "IIR EQ", "FIR EQ", "Linear FIR", "Files / Export",
    ),
    "FIR EQ item type": (
        "Gain · PEQ", "Gain · High Shelf", "Gain · Low Shelf",
        "Gain · High Pass", "Gain · Low Pass",
        "Gain · High Tilt", "Gain · Low Tilt", "Phase · PEQ",
        "Phase · High Shelf", "Phase · Low Shelf", "Phase · All Pass",
        "Phase · Tilt", "Auto Gain · Section", "Auto Phase · Section",
    ),
    "DSP System task": ("Setup", "Routing", "Output", "Way", "Alignment", "Files"),
    "DSP Output stage": ("INPUT", "Target", "IIR", "FIR"),
    "DSP Way stage": ("Way / Target", "Crossover", "Level / Delay"),
    "DSP Way edit": ("Source", "EQ / FIR", "All crossovers", "Output"),
    "DSP routing preview": ("Test input", "All inputs"),
    "DSP crossover engine": ("Linear phase LR2", "Kaiser FIR", "IIR", "Off"),
    "DSP crossover implementation": (
        "DSP", "External passive", "External active",
    ),
}


def japanese_ui_label(label: str) -> str | None:
    """Return the centrally registered Japanese name for an English UI label."""
    return JAPANESE_UI_LABELS.get(str(label))


def english_ui_label(label: str) -> str | None:
    """Return the English name paired with a centrally registered Japanese label."""
    return ENGLISH_UI_LABELS.get(str(label))


def localized_ui_label(label: str, language: str) -> str | None:
    """Translate a registered UI label in either direction."""
    normalized = str(language).strip().lower()
    if normalized in {"ja", "jp", "japanese", "日本語"}:
        return japanese_ui_label(label)
    if normalized in {"en", "english", "英語"}:
        return english_ui_label(label)
    raise ValueError(f"Unsupported UI language: {language}")


def missing_japanese_ui_labels(labels: Sequence[str]) -> tuple[str, ...]:
    """List labels that would otherwise silently lose their Japanese help."""
    return tuple(str(label) for label in labels if japanese_ui_label(str(label)) is None)


def _hover_translation_css(
    widget_key: str,
    labels: Sequence[str],
    *,
    item_selector: str,
) -> str:
    if current_language():
        return ""
    missing = missing_japanese_ui_labels(labels)
    if missing:
        raise ValueError(f"Japanese UI labels are not registered: {', '.join(missing)}")
    safe_key = re.sub(r"[^a-zA-Z0-9_-]", "-", str(widget_key))
    scope = f".st-key-{safe_key}"
    rules = [
        f"{scope} {item_selector} {{ position: relative; overflow: visible; }}",
        (
            f"{scope} {item_selector}::after {{"
            "position: absolute; top: 50%; left: 50%; z-index: 1000; "
            "transform: translate(-50%, -50%); box-sizing: border-box; "
            "display: flex; align-items: center; justify-content: center; "
            "width: max-content; min-width: calc(100% + 4px); max-width: min(18rem, 80vw); "
            "min-height: calc(100% + 4px); padding: 0.35rem 0.65rem; "
            "border: 1px solid var(--rf-page-accent, var(--primary-color, #806943)); "
            "border-radius: 0.4rem; "
            "background: var(--rf-panel, var(--secondary-background-color, #fffdf9)); "
            "color: var(--text-color, #22252a); "
            "box-shadow: 0 4px 12px rgba(0, 0, 0, 0.28); "
            "font-size: 0.86rem; font-weight: 700; line-height: 1.25; "
            "text-align: center; white-space: normal; pointer-events: none; opacity: 0; "
            "transition: opacity 100ms ease; }"
        ),
        (
            f"{scope} {item_selector}:is(:hover, :focus-visible)::after {{ "
            "opacity: 1; transition-delay: var(--phaseeq-help-delay, 2.5s); }"
        ),
        (
            f"{scope} {item_selector}:is(:hover, :focus-visible) > * {{ "
            "opacity: 0; transition: opacity 0s var(--phaseeq-help-delay, 2.5s); }"
        ),
    ]
    for index, label in enumerate(labels, start=1):
        japanese = japanese_ui_label(str(label))
        rules.append(
            f"{scope} {item_selector}:nth-of-type({index})::after "
            f'{{ content: {json.dumps(japanese, ensure_ascii=False)}; }}'
        )
    return "\n".join(rules)


def tab_hover_translation_css(
    widget_key: str,
    labels: Sequence[str],
    *,
    bordered: bool = False,
) -> str:
    """Build key-scoped Japanese tooltips for a Streamlit tab group."""
    css = _hover_translation_css(widget_key, labels, item_selector='[role="tab"]')
    if not bordered:
        return css
    safe_key = re.sub(r"[^a-zA-Z0-9_-]", "-", str(widget_key))
    scope = f".st-key-{safe_key}"
    frame_rules = (
        f'{scope} [data-baseweb="tab-list"] {{ gap: 0.35rem; }}\n'
        f'{scope} [role="tab"] {{ border: 1px solid var(--rf-card-border, rgba(49, 51, 63, 0.24)) !important; '
        "border-radius: 0.4rem !important; padding-inline: 0.85rem !important; "
        "background: var(--rf-panel, var(--secondary-background-color, transparent)); }}\n"
        f'{scope} [role="tab"][aria-selected="true"] {{ border-color: var(--rf-page-accent, var(--primary-color)) !important; '
        "box-shadow: inset 0 -2px 0 var(--rf-page-accent, var(--primary-color)); }}"
    )
    return f"{css}\n{frame_rules}"


def segmented_hover_translation_css(widget_key: str, labels: Sequence[str]) -> str:
    """Build key-scoped Japanese tooltips for a Streamlit segmented control."""
    return _hover_translation_css(
        widget_key,
        labels,
        item_selector='button[data-variant="segmented_control"]',
    )


def required_segmented_control(label: str, options: Sequence[object], **kwargs: object):
    """Keep required single selections valid and synchronized with the frontend."""
    import streamlit as st

    values = list(options)
    if current_language():
        label = display_text(label)
        kwargs["format_func"] = localized_formatter(kwargs.get("format_func", str))
    if kwargs.get("selection_mode", "single") == "single":
        kwargs.setdefault("required", True)
    widget_key = kwargs.get("key")
    if kwargs.get("selection_mode", "single") == "single" and kwargs.get("required") and values:
        fallback = kwargs.get("default")
        if fallback not in values:
            fallback = values[0]
        if widget_key is not None:
            selected = st.session_state.get(widget_key, fallback)
            # Restore one valid value through Session State only, so the
            # frontend receives the selection even after an empty/legacy seed.
            st.session_state[widget_key] = selected if selected in values else fallback
            kwargs.pop("default", None)
        else:
            kwargs["default"] = fallback
    return st.segmented_control(label, values, **kwargs)


def localized_segmented_control(
    label: str,
    options: Sequence[object],
    **kwargs: object,
):
    """Render a segmented control and automatically add Japanese label help."""
    import streamlit as st

    values = list(options)
    translation_labels = kwargs.pop("translation_labels", None)
    if kwargs.get("selection_mode", "single") == "single":
        # PhaseEQ uses segmented controls as compact radio groups. A current
        # mode, page, route, or display choice must always remain selected;
        # required=True also makes clicking the active segment idempotent.
        kwargs.setdefault("required", True)
    kwargs.setdefault("format_func", user_ui_label)
    if current_language():
        kwargs["format_func"] = localized_formatter(kwargs["format_func"])
        label = display_text(label)
    widget_key = kwargs.get("key")
    labels_for_translation = values if translation_labels is None else list(translation_labels)
    if len(labels_for_translation) != len(values):
        raise ValueError("translation_labels must match the segmented control options")
    if (
        widget_key is not None
        and labels_for_translation
        and all(isinstance(value, str) for value in labels_for_translation)
    ):
        string_values = [str(value) for value in labels_for_translation]
        st.markdown(
            f"<style>{segmented_hover_translation_css(str(widget_key), string_values)}</style>",
            unsafe_allow_html=True,
        )
    return required_segmented_control(label, values, **kwargs)


def localized_button_help(label: str, help_text: str | None = None) -> str | None:
    """Add a stable native Japanese tooltip to an English action button."""
    if current_language():
        return display_text(help_text) if help_text else None
    raw_label = str(label)
    normalized = re.sub(r"\s*\(\d+\)\s*$", "", raw_label).strip()
    japanese = japanese_ui_label(raw_label) or japanese_ui_label(normalized)
    if japanese is None:
        return help_text
    heading = japanese
    if help_text:
        return f"{heading}\n\n{help_text}"
    return heading


def localized_button(container: object, label: str, **kwargs: object):
    """Render a Streamlit button with centrally managed Japanese hover help."""
    help_text = kwargs.pop("help", None)
    kwargs["help"] = localized_button_help(label, str(help_text) if help_text is not None else None)
    return container.button(user_ui_label(label), **kwargs)
