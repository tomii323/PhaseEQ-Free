"""Present input kinds without changing alignment policy or stored assets."""
from utils.ui_localization import display_text


def speaker_source_label(source):
    if source is None:
        return display_text("入力未設定（Unity）")
    if source.generated_ideal:
        return source.label + " · " + display_text("理想特性")
    return source.label


def channel_measurement_label(row):
    """Show the assigned measurement name using the existing source precedence."""
    from utils.multiway_measurements import input_is_empty
    from composite_engine.multiway_studio.processing.speaker_source import resolve_speaker_source
    item = row.get('measurement_input')
    if input_is_empty(item):
        return display_text('未割当')
    if isinstance(item, dict) and item.get('name'):
        return str(item['name'])
    source = resolve_speaker_source(row)
    if source is None or source.generated_ideal:
        return speaker_source_label(source)
    return source.filename


def alignment_input_notice(readiness):
    if readiness.mode == "speaker":
        return ""
    details = []
    if readiness.ideal_channels:
        details.append(display_text("理想特性：") + " / ".join(readiness.ideal_channels))
    if readiness.missing_channels:
        details.append(display_text("入力未設定（Unity）：") + " / ".join(readiness.missing_channels))
    if not readiness.ready:
        from composite_engine.phase_alignment_help import structural_phase_labels
        from utils.ui_language import current_language
        return " ".join([
            structural_phase_labels(current_language())['mixed_inputs'],
            display_text("Speaker応答と理想特性／Unityが混在しているため、自動時間整合を実行できません。"),
            *details,
            display_text("全Channelに実測応答を適用するか、全Channelを理想特性またはUnityにしてフィルターだけを解析してください。"),
        ])
    return " ".join([
        *details,
        display_text("Speakerの音響時間差を含めず、Crossover／Filterだけを位相・時間整合します。"),
    ])


def returned_speaker_status(row):
    asset = row.get("phaseeq_speaker_response")
    if isinstance(asset, dict):
        return display_text("理想特性を反映") if asset.get("generated_ideal", False) else display_text("反映済み")
    return display_text("なし") if row.get("phaseeq_assignment_id") else display_text("未返却")
