"""Stateless SigmaDSP 5.23 coefficient selection, independent of exporters.

Inputs and results use denominator 1 + a1 z^-1 + a2 z^-2. Device feedback
signs and file layout remain the exporter's responsibility. This models
coefficient quantization, not the DSP accumulator or signal saturation.
"""
from __future__ import annotations

import itertools
import math

import numpy as np

# Reuse only structural classification, not Float32 arithmetic or selection.
from .biquad_rounding import FREE, structure

ALGORITHM_REVISION = 1
SCALE = 1 << 23
MIN_CODE, MAX_CODE = -(1 << 27), (1 << 27) - 1
LSB = 1.0 / SCALE
_BUDGET = np.array([.01, .1, .02, .001])


def quantize_5_23(value: float, *, clip: bool = False) -> float:
    """Nearest-even rounding; reject overflow unless legacy clipping is explicit."""
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("Expected a finite 5.23 value")
    if clip:
        value = min(max(value, -16.0), MAX_CODE / SCALE)
    code = round(value * SCALE)
    if not MIN_CODE <= code <= MAX_CODE:
        raise ValueError("Coefficient exceeds SigmaDSP 5.23 range")
    return code / SCALE


def encode_5_23(values) -> tuple[str, ...]:
    """Encode exact lattice values as unsigned 28-bit words, without clipping."""
    result = []
    for value in values:
        quantized = quantize_5_23(value)
        if quantized != value:
            raise ValueError("Expected an exact 5.23 lattice value")
        result.append(f"{int(quantized * SCALE) & 0x0FFFFFFF:08X}")
    return tuple(result)


def _stable_codes(v):
    return SCALE + v[3] + v[4] > 0 and SCALE - v[3] + v[4] > 0 and SCALE - v[4] > 0


def _constrain(v, mode):
    v = list(v)
    if mode in (1, -1):
        return [mode*v[3], mode*SCALE, 0, v[3], 0]
    if mode in (2, -2):
        sign = mode // 2
        return [sign*v[4], sign*v[3], sign*SCALE, v[3], v[4]]
    if mode in (3, 4):
        return [v[0], (2 if mode == 3 else -2)*v[0], v[0], v[3], v[4]]
    if mode == 5:
        return [v[0], 0, -v[0], v[3], v[4]]
    if mode == 6:
        v[2] = v[0]
    if mode in (7, 8):
        return [v[0], (1 if mode == 7 else -1)*v[0], 0, v[3], 0]
    return v


def _candidates(raw, base):
    mode = structure(raw)
    free = FREE.get(mode, (0, 1, 2, 3, 4))
    # Keep the actual independently rounded legacy baseline as candidate zero.
    yield base
    for offsets in itertools.product((-1, 0, 1), repeat=len(free)):
        v = list(base)
        for i, offset in zip(free, offsets):
            v[i] += offset
        yield _constrain(v, mode)
    # PEQ has unity DC/Nyquist gain. Joint rounding preserves both identities
    # while moving damping across a wider lattice neighborhood.
    if raw[1] == raw[3] and abs(raw[0]+raw[2]-1-raw[4]) < 1e-13:
        for offset in range(-32, 33):
            a2 = base[4] + offset
            a1 = round(raw[3] * (1 + a2/SCALE) / (1 + raw[4]) * SCALE)
            difference = (raw[0]-raw[2])*(1-a2/SCALE)/(1-raw[4])
            b0 = round((1+a2/SCALE+difference)*SCALE/2)
            yield [b0, a1, SCALE+a2-b0, a1, a2]


def _axis(f, q, fs, dense):
    high = min(24000., fs/2)
    count, local = (4096, 1024) if dense else (256, 128)
    values = np.r_[np.geomspace(5., high, count+1),
                   f*np.exp(np.linspace(-1.2, 1.2, local+1)/max(q, 1.)),
                   [5., 20., 80., 200., 500., 1000., 4000., 20000., high, f]]
    return np.unique(values[(values >= 5.) & (values <= high)])


def _response_delay_original(v, axis, fs, *, basis=None):
    v = np.asarray(v, dtype=float).reshape(-1, 5, 1)
    b0,b1,b2,a1,a2 = (v[:,i] for i in range(5))
    if basis is None:
        w = 2*np.pi*axis/fs
        basis = np.sin(w), np.sin(w/2)**2, np.cos(w)
    s,t,c = basis
    n = (b0+b1+b2)-2*(b0+b2)*t + 1j*(b0-b2)*s
    d = (1+a1+a2)-2*(1+a2)*t + 1j*(1-a2)*s
    dn = -(b0+b2)*s + 1j*(b0-b2)*c
    dd = -(1+a2)*s + 1j*(1-a2)*c
    with np.errstate(divide='ignore', invalid='ignore'):
        return n/d, -np.imag(dn/n-dd/d)/fs*1000


def _parts(rows):
    lookup, first, indices = {}, [], []
    for i, row in enumerate(rows):
        key = row.tobytes()
        if key not in lookup:
            lookup[key] = len(first)
            first.append(i)
        indices.append(lookup[key])
    return rows[first], np.asarray(indices)


def _response_delay(v, axis, fs, *, basis=None):
    v = np.asarray(v, dtype=float).reshape(-1, 5)
    if len(v) < 16:
        return _response_delay_original(v, axis, fs, basis=basis)
    if basis is None:
        w = 2*np.pi*axis/fs
        basis = np.sin(w), np.sin(w/2)**2, np.cos(w)
    s,t,c = basis
    numerators, ni = _parts(v[:,:3])
    denominators, di = _parts(v[:,3:])
    b0,b1,b2 = (numerators[:,i,None] for i in range(3))
    a1,a2 = (denominators[:,i,None] for i in range(2))
    n = (b0+b1+b2)-2*(b0+b2)*t + 1j*(b0-b2)*s
    d = (1+a1+a2)-2*(1+a2)*t + 1j*(1-a2)*s
    dn = -(b0+b2)*s + 1j*(b0-b2)*c
    dd = -(1+a2)*s + 1j*(1-a2)*c
    with np.errstate(divide='ignore', invalid='ignore'):
        return n[ni]/d[di], -np.imag((dn/n)[ni]-(dd/d)[di])/fs*1000


class _ResponseContext:
    """Reuse one search grid's immutable responses only within one selection."""

    def __init__(self, axis, fs):
        w = 2*np.pi*axis/fs
        self.basis = np.sin(w), np.sin(w/2)**2, np.cos(w)
        self.results = {}
        self.errors = {}

    def __call__(self, values, axis, fs):
        values = np.asarray(values, dtype=float).reshape(-1, 5, 1)
        key = values.shape, values.tobytes()
        if key not in self.results:
            first, tail = values[:1], values[1:]
            a, b = (first.shape, first.tobytes()), (tail.shape, tail.tobytes())
            if len(values) > 1 and a in self.results and b in self.results:
                self.results[key] = tuple(np.concatenate((x, y), axis=0)
                    for x, y in zip(self.results[a], self.results[b]))
            else:
                self.results[key] = _response_delay(values, axis, fs, basis=self.basis)
        return self.results[key]


def _point_errors(values, raw, axis, fs, response):
    values = np.asarray(values, dtype=float).reshape(-1, 5)
    key = values.shape, values.tobytes()
    cache = response.errors if isinstance(response, _ResponseContext) else {}
    if key not in cache:
        reference, rd = response(raw, axis, fs)
        h, delay = response(values, axis, fs)
        mask = np.abs(reference[0]) > 1e-8
        with np.errstate(divide='ignore', invalid='ignore'):
            ratio = h[:,mask]/reference[:,mask]
            errors = (np.abs(20*np.log10(np.abs(ratio))),
                      np.abs(np.angle(ratio))*180/np.pi,
                      np.abs(delay[:,mask]-rd[:,mask]),
                      np.abs(h-reference)/np.maximum(1, np.abs(reference)))
        cache[key] = errors
        # Baseline is the first valid candidate when stable; preserve row shape.
        first = values[:1]
        cache[(first.shape, first.tobytes())] = tuple(x[:1] for x in errors)
    return cache[key]


def _metrics(values, raw, axis, fs, response=_response_delay):
    errors = _point_errors(values, raw, axis, fs, response)
    return np.nan_to_num(np.c_[tuple(np.max(x, axis=1) for x in errors)], nan=1e300, posinf=1e300)


def _local_eligible(values, baseline, raw, axis, fs, response=_response_delay):
    errors = _point_errors(values, raw, axis, fs, response)
    base_errors = _point_errors([baseline], raw, axis, fs, response)
    eligible = np.ones(len(values), dtype=bool)
    for error, base, budget in zip(errors[:3], base_errors[:3], _BUDGET):
        eligible &= np.all(error <= base+budget, axis=1)
    return eligible


def select_fixed_biquad(raw, frequency_hz, q, sample_rate) -> list[float]:
    """Select a stable 5.23 candidate; no caching or application state.

    Search is bounded, not a global optimum. A stable legacy baseline is kept
    unless a candidate reduces the normalized worst error while staying within
    per-metric screening budgets on both search grids. Independent dense/local
    audits must decide adoption; they can still reveal unsampled regressions.
    """
    raw = tuple(float(x) for x in raw)
    f,q,fs = (float(x) for x in (frequency_hz,q,sample_rate))
    if (len(raw) != 5 or not all(math.isfinite(x) for x in (*raw,f,q,fs))
            or fs <= 10 or not 0 < f < fs/2 or q <= 0):
        raise ValueError("Invalid fixed-point biquad or evaluation context")
    a1,a2 = raw[3:]
    if not (1+a1+a2 > 0 and 1-a1+a2 > 0 and 1-a2 > 0):
        raise ValueError("Reference biquad must be stable")
    base = [round(quantize_5_23(x)*SCALE) for x in raw]
    # Exact through/gain sections need no search, including inverted polarity.
    if raw[1:] == (0.,0.,0.,0.):
        return [x/SCALE for x in base]
    # Preserve the rounded SOS when its reference error is already zero.
    # Never cancel matching numerator/denominator poles or bypass recovery.
    if _stable_codes(base) and (all(x*SCALE == v for x, v in zip(raw, base)) or (
            raw[0] == 1. and raw[1] == raw[3] and raw[2] == raw[4]
            and base[0] == SCALE and base[1] == base[3] and base[2] == base[4])):
        return [x/SCALE for x in base]
    codes = list(dict.fromkeys(tuple(v) for v in _candidates(raw, base)
        if min(v) >= MIN_CODE and max(v) <= MAX_CODE and _stable_codes(v)))
    if not codes:
        raise ValueError("No stable 5.23 coefficient candidate")
    values = np.asarray(codes, dtype=float)/SCALE
    coarse_axis = _axis(f,q,fs,False)
    coarse_response = _ResponseContext(coarse_axis, fs)
    metrics = _metrics(values,raw,coarse_axis,fs,coarse_response)
    base_stable = _stable_codes(base)
    baseline = _metrics([np.array(base)/SCALE],raw,coarse_axis,fs,coarse_response)[0] if base_stable else None
    eligible = np.ones(len(values), dtype=bool) if baseline is None else np.all(metrics <= baseline+_BUDGET,axis=1)
    if base_stable:
        eligible &= _local_eligible(values,np.array(base)/SCALE,raw,coarse_axis,fs,coarse_response)
        eligible[0] = True  # A zero rounded numerator has undefined delay.
    scores = np.max(metrics/_BUDGET,axis=1)
    ranked = sorted(np.flatnonzero(eligible),key=lambda i: (scores[i], int(i)))[:8]
    if base_stable and 0 not in ranked:
        ranked.append(0)
    dense_axis = _axis(f,q,fs,True)
    dense_response = _ResponseContext(dense_axis, fs)
    dense = _metrics(values[ranked],raw,dense_axis,fs,dense_response)
    base_dense = _metrics([np.array(base)/SCALE],raw,dense_axis,fs,dense_response)[0] if base_stable else None
    eligible = np.ones(len(ranked),dtype=bool) if base_dense is None else np.all(dense <= base_dense+_BUDGET,axis=1)
    if base_stable:
        eligible &= _local_eligible(values[ranked],np.array(base)/SCALE,raw,dense_axis,fs,dense_response)
        eligible[ranked.index(0)] = True
    selected = min((i for i in range(len(ranked)) if eligible[i]),
                   key=lambda i: (float(np.max(dense[i]/_BUDGET)), ranked[i]))
    return values[ranked[selected]].tolist()
