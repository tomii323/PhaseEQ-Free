"""Edition limits active output count; twelve stored identities remain valid."""
from utils.multiway_output_channels import OUTPUT_COUNT


def available_output_numbers():
    return tuple(range(1, OUTPUT_COUNT + 1))


def maximum_active_outputs():
    from phase_fir_designer.edition import pro_feature_available
    return OUTPUT_COUNT if pro_feature_available() else 4


def require_available_outputs(numbers):
    from utils.ui_localization import display_text
    numbers = tuple(numbers)
    if any(type(number) is not int or number not in available_output_numbers() for number in numbers):
        raise ValueError(display_text('出力接続にはCH 01〜CH 12の整数を指定してください。'))
    if len(numbers) > maximum_active_outputs():
        raise ValueError(display_text('Free版は同時に4出力まで使用できます。内部12出力の保存設定は保持します。'))


def require_available_rows(rows):
    require_available_outputs(row['output_number'] for row in rows if row.get('output_number') is not None)
