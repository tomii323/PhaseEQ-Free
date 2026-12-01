"""Edition access policy; the persisted pool always retains twelve outputs."""
from utils.multiway_output_channels import OUTPUT_COUNT


def available_output_numbers():
    from phase_fir_designer.edition import pro_feature_available
    return tuple(range(1, (OUTPUT_COUNT if pro_feature_available() else 4) + 1))


def require_available_outputs(numbers):
    available = available_output_numbers()
    if any(type(number) is not int or number not in available for number in numbers):
        from utils.ui_localization import display_text
        if len(available) == OUTPUT_COUNT:
            raise ValueError(display_text('出力接続にはCH 01〜CH 12の整数を指定してください。'))
        raise ValueError(display_text('Free版の利用可能出力はCH 01〜CH 04です。CH 05〜CH 12の保存設定は保持します。'))


def require_available_rows(rows):
    require_available_outputs(row['output_number'] for row in rows if row.get('output_number') is not None)
