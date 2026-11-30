from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import math
from typing import Any

FREQUENCY_DISPLAY_DIGITS = 0
FREQUENCY_FIELDS = frozenset({'fc', 'f_start', 'f_end', 'f_min', 'f_max'})

# The browser formats a label over the untouched numeric input. Keep the
# decimal policy identical to Decimal's ROUND_HALF_UP, including exact halves.
DISPLAY_NUMBER_JAVASCRIPT = '''
const displayNumberFormats = new Map();
function formatDisplayNumber(value, digits) {
  if(typeof value !== 'number' || digits == null)return String(value ?? '');
  if(!displayNumberFormats.has(digits))displayNumberFormats.set(digits,
    new Intl.NumberFormat('en-US', {useGrouping:false,
      minimumFractionDigits:digits, maximumFractionDigits:digits, roundingMode:'halfExpand'}));
  return displayNumberFormats.get(digits).format(Object.is(value,-0) ? 0 : value);
}
'''


def format_frequency(value: Any) -> str:
    """Hz display only; retain the original value for editing and DSP."""
    return format_for_display(value, FREQUENCY_DISPLAY_DIGITS)


def round_for_display(value: Any, digits: int = 0) -> float:
    """Round a finite display value with conventional decimal half-up rounding."""
    number = float(value)
    if not math.isfinite(number):
        return number
    places = max(0, int(digits))
    quantum = Decimal(1).scaleb(-places)
    try:
        return float(Decimal(str(number)).quantize(quantum, rounding=ROUND_HALF_UP))
    except InvalidOperation:
        return number


def format_for_display(
    value: Any,
    digits: int = 0,
    *,
    signed: bool = False,
    grouping: bool = False,
) -> str:
    """Format with conventional half-up rounding and fixed decimal places."""
    rounded = round_for_display(value, digits)
    sign = "+" if signed else ""
    group = "," if grouping else ""
    return format(rounded, f"{sign}{group}.{max(0, int(digits))}f")
