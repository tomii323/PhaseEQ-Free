"""Precision-first 5.23 output policy, separate from design and file formats.

The bounded search stays reproducible in fixed_biquad. This layer compares its
candidate with a stable rounded baseline using audible-band complex error.
No application state,
headroom adjustment, or device feedback sign conversion belongs here.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import math

from .biquad_complex_error import rounded_preference as audit_fixed_candidate
from .fixed_biquad import quantize_5_23, select_fixed_biquad

POLICY_REVISION = 2


@dataclass(frozen=True)
class FixedOutputSelection:
    coefficients: tuple[float, ...]
    method: str
    reason: str


def _stable(values):
    a1, a2 = values[3:]
    return (math.fsum((1, a1, a2)) > 0
            and math.fsum((1, -a1, a2)) > 0 and 1-a2 > 0)


@lru_cache(maxsize=256)
def _select(raw, frequency_hz, q, sample_rate):
    baseline = tuple(quantize_5_23(v) for v in raw)
    selected = tuple(select_fixed_biquad(raw, frequency_hz, q, sample_rate))
    if not all(math.isfinite(v) and -16 <= v <= 16-2**-23 for v in selected):
        raise ValueError('Selected SigmaDSP coefficients must fit 5.23')
    if not _stable(selected):
        raise ValueError('Selected SigmaDSP denominator must be stable')
    if selected == baseline:
        return FixedOutputSelection(selected, 'rounded', 'search_baseline')
    # An unstable rounded baseline is never used as a fallback.
    if not _stable(baseline):
        return FixedOutputSelection(selected, 'optimized', 'stability_recovery')
    reason = audit_fixed_candidate(raw, baseline, selected, frequency_hz, q, sample_rate)
    if reason:
        return FixedOutputSelection(baseline, 'rounded', reason)
    return FixedOutputSelection(selected, 'optimized', 'audible_complex')


def select_fixed_output(raw, frequency_hz, q, sample_rate) -> FixedOutputSelection:
    """Select immutable coefficients; cache only finite, value-based inputs."""
    raw = tuple(float(v) for v in raw)
    f, q, fs = map(float, (frequency_hz, q, sample_rate))
    if (len(raw) != 5 or not all(math.isfinite(v) for v in (*raw, f, q, fs))
            or fs <= 40 or not 0 < f < fs/2 or q <= 0 or not _stable(raw)):
        raise ValueError('Invalid SigmaDSP biquad or evaluation context')
    return _select(raw, f, q, fs)


def fixed_sos_selection(section, sample_rate, *, frequency_hz=None, q=None):
    """Normalize one SOS and infer search context when only coefficients exist."""
    section = tuple(float(v) for v in section)
    if len(section) != 6 or not all(math.isfinite(v) for v in section) or section[3] == 0:
        raise ValueError('Expected a finite six-coefficient SOS with nonzero a0')
    raw = tuple(section[i]/section[3] for i in (0, 1, 2, 4, 5))
    if not _stable(raw):
        raise ValueError('Reference SigmaDSP denominator must be stable')
    fs = float(sample_rate)
    a1, a2 = raw[3:]
    dc, nyquist = math.fsum((1, a1, a2)), math.fsum((1, -a1, a2))
    if frequency_hz is None:
        ratio = dc/nyquist
        frequency_hz = fs/math.pi*math.atan(ratio if a2 == 0 else math.sqrt(ratio))
    if q is None:
        q = 1. if a2 == 0 else math.sqrt(dc*nyquist)/(2*(1-a2))
    return select_fixed_output(raw, frequency_hz, q, fs)


def fixed_sos_section(section, sample_rate, *, frequency_hz=None, q=None):
    selected = fixed_sos_selection(section, sample_rate, frequency_hz=frequency_hz, q=q)
    b0, b1, b2, a1, a2 = selected.coefficients
    return [b0, b1, b2, 1., a1, a2]
