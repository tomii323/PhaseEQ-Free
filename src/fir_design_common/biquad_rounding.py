"""Float32 output selection with an Underground-compatible candidate search.

Ported from the compatible selector validated in the 2026-12-14 experiment.
Reference helpers originate from miniSHARC Underground portable_rounding.py
SHA-256 3f557fee26f7462d1839aa60fa609af1662757bf5419de7b3d9c78d593b55d34.
Denominator convention: 1 + a1*z**-1 + a2*z**-2.
"""
from __future__ import annotations

from functools import lru_cache
import itertools
import math
import struct

from .biquad_complex_error import rounded_preference
from . import biquad_native

ALGORITHM_REVISION = 1
OUTPUT_POLICY_REVISION = 2
OUTPUT_SELECTION = 'audible_complex_v2'
LOG10 = math.log(10.0)

FREE = {1: (3,), -1: (3,), 2: (3, 4), -2: (3, 4),
        3: (0, 3, 4), 4: (0, 3, 4), 5: (0, 3, 4),
        6: (0, 1, 3, 4), 7: (0, 3), 8: (0, 3)}


def round32(x):
    return struct.unpack('>f', struct.pack('>f', x))[0]


def neighbor(x, offset):
    if x == 0:
        return x
    bits = struct.unpack('>I', struct.pack('>f', x))[0]
    if x < 0:
        offset = -offset
    return struct.unpack('>f', struct.pack('>I', bits + int(offset)))[0]


def finite(x):
    return math.isfinite(x)


def stable(v):
    for i in range(5):
        if not finite(v[i]):
            return False
    return 1 + v[3] + v[4] > 0 and 1 - v[3] + v[4] > 0 and 1 - v[4] > 0


def grid(fs, f, q, dense):
    # Independent logarithmic and resonance grids. No input parameter changes.
    out = [0.0, fs / 2, f]
    n = 64
    width = 32
    if dense:
        n = 1024
        width = 256
    for i in range(n + 1):
        out.append(0.001 * math.exp(math.log(fs / 0.002) * (i + 0.31) / (n + 1)))
    for i in range(2 * width + 1):
        x = f * math.exp((i - width + 0.17) / (max(q, 1.0) * width))
        if x > 0 and x < fs / 2:
            out.append(x)
    # Quantized low-frequency poles can shift outside a narrow 1/Q window.
    # Cover a wider neighborhood as well as the requested resonance.
    broad = 128
    if dense:
        broad = 8192
    for i in range(broad + 1):
        x = f * (0.25 + 1.75 * (i + 0.43) / (broad + 1))
        if x > 0 and x < fs / 2:
            out.append(x)
    return out


def response(v, w):
    s = math.sin(w)
    t = math.sin(w / 2) ** 2
    nr = (v[0] + v[1] + v[2]) - 2 * (v[0] + v[2]) * t
    ni = (v[0] - v[2]) * s
    dr = (1 + v[3] + v[4]) - 2 * (1 + v[4]) * t
    di = (1 - v[4]) * s
    d = dr * dr + di * di
    return [(nr * dr + ni * di) / d, (ni * dr - nr * di) / d]


def fixture(v, fs, axis):
    out = []
    for i in range(len(axis)):
        w = 2 * math.pi * axis[i] / fs
        s = math.sin(w)
        t = math.sin(w / 2) ** 2
        nr = (v[0] + v[1] + v[2]) - 2 * (v[0] + v[2]) * t
        ni = (v[0] - v[2]) * s
        dr = (1 + v[3] + v[4]) - 2 * (1 + v[4]) * t
        di = (1 - v[4]) * s
        d = dr * dr + di * di
        h = [(nr * dr + ni * di) / d, (ni * dr - nr * di) / d]
        out.append([s, t, h[0], h[1]])
    return out


def no_worse(a, b):
    # These are numerical comparison tolerances, not user accuracy targets.
    return a[0] <= b[0] + 1e-10 and a[1] <= b[1] + 1e-8 and a[2] <= b[2] + 1e-8


def structure(v):
    # Infer only identities demonstrated by the reference coefficients. Never
    # infer a filter's f/Q/gain, or treat an arbitrary notch as a pure LP.
    sign = 1.0
    if v[2] == -1 and v[0] == -v[4] and v[1] == -v[3]:
        return -2
    if v[2] == 1 and v[0] == v[4] and v[1] == v[3]:
        return 2
    if v[2] == 0 and v[4] == 0 and abs(v[1]) == 1 and v[0] == v[1] * v[3]:
        if v[1] < 0:
            return -1
        return 1
    if v[2] == v[0] and v[1] == 2 * v[0]:
        return 3
    if v[2] == v[0] and v[1] == -2 * v[0]:
        return 4
    if v[1] == 0 and v[2] == -v[0]:
        return 5
    if v[2] == v[0]:
        return 6
    if v[2] == 0 and v[4] == 0 and v[1] == v[0]:
        return 7
    if v[2] == 0 and v[4] == 0 and v[1] == -v[0]:
        return 8
    return 0


def constrain(v, mode):
    if mode == 1 or mode == -1:
        return [mode * v[3], mode * 1.0, 0.0, v[3], 0.0]
    if mode == 2 or mode == -2:
        s = mode / 2
        return [s * v[4], s * v[3], s, v[3], v[4]]
    if mode == 3:
        return [v[0], round32(2 * v[0]), v[0], v[3], v[4]]
    if mode == 4:
        return [v[0], round32(-2 * v[0]), v[0], v[3], v[4]]
    if mode == 5:
        return [v[0], 0.0, -v[0], v[3], v[4]]
    if mode == 6:
        return [v[0], v[1], v[0], v[3], v[4]]
    if mode == 7:
        return [v[0], v[0], 0.0, v[3], 0.0]
    if mode == 8:
        return [v[0], -v[0], 0.0, v[3], 0.0]
    return v


def local_candidates(base, mode, offsets):
    free = FREE.get(mode, (0, 1, 2, 3, 4))
    offsets = tuple(offsets)
    neighbors = {i: {offset: neighbor(base[i], offset) for offset in offsets} for i in free}
    # Original base-3 counter increments coefficient zero first.
    for values in itertools.product(offsets, repeat=len(free)):
        v = list(base)
        for index, offset in zip(reversed(free), values):
            v[index] = neighbors[index][offset]
        yield constrain(v, mode)


def original_correlated(raw, base, f, fs, mode):
    if not (mode == 0 and f <= 50 and raw[1] == raw[3]
            and abs(raw[0] + raw[2] - 1 - raw[4]) < 1e-13):
        return
    cosine = math.cos(2 * math.pi * f / fs)
    for j in range(257):
        a2 = neighbor(base[4], j - 128)
        a1base = round32(-(1 + a2) * cosine)
        diff = raw[0] - raw[2]
        if 1 - raw[4] != 0:
            diff = (1 - a2) * (raw[0] - raw[2]) / (1 - raw[4])
        b0base = round32((1 + a2 + diff) / 2)
        for k in range(3):
            a1 = neighbor(a1base, k - 1)
            for t in range(5):
                b0 = neighbor(b0base, t - 2)
                b2 = round32(1 + a2 - b0)
                if b0 + b2 == 1 + a2:
                    yield [b0, a1, b2, a1, a2]


def fast_fixture(raw, fs, axis):
    points = fixture(raw, fs, axis)
    for p in points:
        r2 = p[2] * p[2] + p[3] * p[3]
        p.extend((r2, max(1.0, math.sqrt(r2))))
    return biquad_native.prepare(points)


def _python_score(v, points, limit, gain_limit=1e300, phase_limit=1e300, trace=None):
    """Same scalar expressions as the oracle; only exact max bounds prune."""
    ce = ge = pe = 0.0
    ns, nc, nd = v[0] + v[1] + v[2], 2 * (v[0] + v[2]), v[0] - v[2]
    ds, dc, dd = 1 + v[3] + v[4], 2 * (1 + v[4]), 1 - v[4]
    for p in points:
        nr, ni = ns - nc * p[1], nd * p[0]
        dr, di = ds - dc * p[1], dd * p[0]
        d = dr * dr + di * di
        hr, hi = (nr * dr + ni * di) / d, (ni * dr - nr * di) / d
        r2 = p[4]
        de = math.sqrt((hr - p[2]) ** 2 + (hi - p[3]) ** 2) / p[5]
        if trace is not None:
            trace.append(de)
        if de > ce:
            ce = de
        if ce > limit:
            return [ce, 1e300, 1e300]
        if r2 > 1e-20:
            rr = (hr * p[2] + hi * p[3]) / r2
            ri = (hi * p[2] - hr * p[3]) / r2
            mag2 = rr * rr + ri * ri
            if mag2 <= 0:
                return [1e300, 1e300, 1e300]
            gain = abs(10 * math.log(mag2) / LOG10)
            if gain > ge:
                ge = gain
            phase = abs(math.atan2(ri, rr))
            if phase > pe:
                pe = phase
            if ge > gain_limit or pe > phase_limit:
                return [1e300, 1e300, 1e300]
    return [ce, ge, pe]


def fast_score(v, points, limit, gain_limit=1e300, phase_limit=1e300, trace=None):
    if biquad_native.available():
        if len(points) < 1000 and trace is None and points:
            # Most coarse rejections need just one point: avoid a C ABI call.
            p = points[0]
            ns, nc, nd = v[0]+v[1]+v[2], 2*(v[0]+v[2]), v[0]-v[2]
            ds, dc, dd = 1+v[3]+v[4], 2*(1+v[4]), 1-v[4]
            nr, ni = ns-nc*p[1], nd*p[0]
            dr, di = ds-dc*p[1], dd*p[0]
            d = dr*dr+di*di
            hr, hi = (nr*dr+ni*di)/d, (ni*dr-nr*di)/d
            de = math.sqrt((hr-p[2])**2+(hi-p[3])**2)/p[5]
            if de > limit:
                return [de, 1e300, 1e300]
        result = biquad_native.score(v, points, limit, gain_limit, phase_limit, LOG10, trace)
        if result is not None:
            return result
    return _python_score(v, points, limit, gain_limit, phase_limit, trace)


def _select_uncached(raw, f, q, fs):
    if not stable(raw):
        raise ValueError('Invalid or unstable reference coefficients')
    if not all(finite(x) for x in (f, q, fs)) or fs <= 0 or not 0 < f < fs / 2 or q <= 0:
        raise ValueError('Invalid rounding context')
    base = [round32(x) for x in raw]
    mode = structure(raw)
    base = constrain(base, mode)
    if raw[1] == raw[2] == raw[3] == raw[4] == 0:
        return base
    # These baselines score exactly zero in the existing scalar evaluator.
    # Keep the original coefficients and poles; never cancel the SOS itself.
    if stable(base) and (all(a == b for a, b in zip(base, raw)) or (
            raw[0] == base[0] == 1.0 and raw[1] == raw[3] and raw[2] == raw[4]
            and base[1] == base[3] and base[2] == base[4])):
        return base
    coarse = fast_fixture(raw, fs, grid(fs, f, q, False))
    trace = []
    bm = fast_score(base, coarse, 1e300, trace=trace) if stable(base) else [1e300] * 3
    if len(trace) == len(coarse):
        # Each point's arithmetic and every completed maximum are unchanged.
        # Sorting only accelerates rejection by a monotone maximum bound.
        coarse = biquad_native.prepare([p for _, p in sorted(zip(trace, coarse), key=lambda item: -item[0])])
    span = 5 if mode == 0 and f <= 50 and raw[1] == raw[3] else 3
    candidates = itertools.chain([base], local_candidates(base, mode, range(-span // 2 + 1, span // 2 + 1)),
                                 original_correlated(raw, base, f, fs, mode))
    shortlist, values, seen = [], [], set()
    for v in candidates:
        key = tuple(v)
        if key in seen or not stable(v):
            continue
        seen.add(key)
        limit = min(bm[0] + 1e-12, values[-1][0]) if len(shortlist) == 16 else bm[0] + 1e-12
        m = (bm if v == base and len(trace) == len(coarse) else
             fast_score(v, coarse, limit, bm[1] + 1e-8, bm[2] + 1e-8))
        if no_worse(m, bm):
            slot = len(shortlist)
            for j in range(len(shortlist)):
                if slot == len(shortlist) and m[0] < values[j][0]:
                    slot = j
            shortlist.insert(slot, v)
            values.insert(slot, m)
            if len(shortlist) > 16:
                shortlist.pop()
                values.pop()
    if stable(base) and all(v == base for v in shortlist):
        return base
    dense = fast_fixture(raw, fs, grid(fs, f, q, True))
    bd = fast_score(base, dense, 1e300) if stable(base) else [1e300] * 3
    selected, best = base, bd
    for v in shortlist:
        # A previously evaluated baseline cannot strictly improve the best score.
        if v == base:
            continue
        m = fast_score(v, dense, best[0] + 1e-12, bd[1] + 1e-8, bd[2] + 1e-8)
        if no_worse(m, bd) and m[0] < best[0]:
            selected, best = v, m
    if not stable(selected):
        raise ValueError('No stable representable coefficient candidate')
    return selected

@lru_cache(maxsize=512)
def _cached_select(raw, f, q, fs):
    candidate = tuple(_select_uncached(raw, f, q, fs))
    baseline = tuple(round32(v) for v in raw)
    # Compare against independent rounding, not the search's constrained base.
    # An unstable baseline is never eligible for the final selection.
    if candidate == baseline or not stable(baseline):
        return candidate
    if rounded_preference(raw, baseline, candidate, f, q, fs):
        return baseline
    return candidate


def select_float32_biquad(raw, frequency_hz, q, sample_rate):
    """Select five representable stable coefficients, returning a fresh list.

    Cache ownership is bounded and independent of UI/session state. This is
    coefficient selection; frequency, Q and gain settings are never rewritten.
    The final policy compares audible complex error against independent rounding;
    the candidate search itself retains its original objective and grids.
    """
    try:
        values = tuple(float(x) for x in raw)
        context = tuple(float(x) for x in (frequency_hz, q, sample_rate))
        if len(values) != 5 or not stable(values):
            raise ValueError("Invalid or unstable reference coefficients")
        return list(_cached_select(values, *context))
    except (OverflowError, struct.error) as error:
        raise ValueError("Coefficients cannot be represented in Float32") from error


def float32_sos_section(section, sample_rate, *, frequency_hz=None, q=None):
    """Normalize and select one SOS; derive grid context for generic sections.

    For arbitrary/high-order SOS, the bilinear denominator's natural frequency
    and Q define the search grid only. They do not replace user parameters.
    """
    values = tuple(float(x) for x in section)
    fs = float(sample_rate)
    if len(values) != 6 or not all(math.isfinite(x) for x in values) or values[3] == 0:
        raise ValueError("Expected one finite six-coefficient SOS with nonzero a0")
    if not math.isfinite(fs) or fs <= 0:
        raise ValueError("Sample rate must be positive and finite")
    raw = tuple(values[i] / values[3] for i in (0, 1, 2, 4, 5))
    if not stable(raw):
        raise ValueError("Invalid or unstable reference coefficients")
    if frequency_hz is None or q is None:
        a1, a2 = raw[3:]
        if a2 == 0:
            natural = fs / math.pi * math.atan((1 + a1) / (1 - a1))
            damping_q = 1.0
        else:
            dc, nyquist = 1 + a1 + a2, 1 - a1 + a2
            natural = fs / math.pi * math.atan(math.sqrt(dc / nyquist))
            damping_q = math.sqrt(dc * nyquist) / (2 * (1 - a2))
        frequency_hz = natural if frequency_hz is None else frequency_hz
        q = damping_q if q is None else q
    selected = select_float32_biquad(raw, frequency_hz, q, fs)
    return (*selected[:3], 1.0, *selected[3:])
