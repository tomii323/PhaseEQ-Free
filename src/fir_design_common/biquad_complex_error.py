"""Audible-band comparison shared by Float32 and fixed-point output policies."""
from __future__ import annotations

import math

import numpy as np


def evaluation_axis(f, q, fs, low=20., high=20000.):
    high = min(high, fs/2)
    if high <= low:
        raise ValueError('Sample rate must provide an audible evaluation band')
    values = np.r_[np.geomspace(low, high, 40001),
                   f*np.exp(np.linspace(-1.2, 1.2, 12001)/max(q, 1)),
                   [low, 20, 80, 200, 500, 1000, 4000, 20000, high, f]]
    values = values[(values >= low) & (values <= high)]
    values.sort(kind='stable')
    return values[np.r_[True, values[1:] != values[:-1]]]


def response_basis(axis, fs):
    f = np.remainder(np.asarray(axis, dtype=np.longdouble), fs)
    pi = np.arccos(np.longdouble(-1))
    w = 2*pi*f/fs
    near_pi = (f >= fs/4) & (f <= 3*fs/4)
    if not np.any(near_pi):
        return None, np.sin(w), np.sin(w/2)**2, None
    offset = 2*pi*(f-fs/2)/fs
    s = np.where(near_pi, -np.sin(offset), np.sin(w))
    t, u = np.sin(w/2)**2, np.sin(offset/2)**2
    return near_pi, s, t, u


def response(values, axis, fs, basis=None):
    b0, b1, b2, a1, a2 = values
    near_pi, s, t, u = response_basis(axis, fs) if basis is None else basis
    if near_pi is None:
        n = (math.fsum((b0, b1, b2))-2*math.fsum((b0, b2))*t) + 1j*(b0-b2)*s
        d = (math.fsum((1, a1, a2))-2*(1+a2)*t) + 1j*(1-a2)*s
        with np.errstate(divide='ignore', invalid='ignore'):
            return n/d
    n = np.where(near_pi,
        -math.fsum((b0, -b1, b2))+2*math.fsum((b0, b2))*u,
        math.fsum((b0, b1, b2))-2*math.fsum((b0, b2))*t) + 1j*(b0-b2)*s
    d = np.where(near_pi,
        -math.fsum((1, -a1, a2))+2*(1+a2)*u,
        math.fsum((1, a1, a2))-2*(1+a2)*t) + 1j*(1-a2)*s
    with np.errstate(divide='ignore', invalid='ignore'):
        return n/d


def rounded_preference(raw, baseline, candidate, frequency_hz, q, sample_rate):
    """Return a baseline reason, or empty text for a lower-error candidate.

    E=max |H-H64|/max(1,|H64|) over 20 Hz–min(20 kHz, Fs/2).
    Inputs must already fit their format and be stable. Equal scores retain
    the baseline without another tolerance. This is a sampled comparison,
    not a continuous-axis proof or an audibility threshold.
    """
    axis = evaluation_axis(frequency_hz, q, sample_rate)
    basis = response_basis(axis, sample_rate)
    reference = response(raw, axis, sample_rate, basis)
    if not np.all(np.isfinite(reference)):
        raise ValueError('Nonfinite biquad reference response')
    scale = np.maximum(1, np.abs(reference))
    errors = [float(np.max(np.abs(response(v, axis, sample_rate, basis)-reference)/scale))
              for v in (baseline, candidate)]
    if not math.isfinite(errors[0]):
        raise ValueError('Nonfinite biquad rounded response')
    if not math.isfinite(errors[1]):
        return 'nonfinite_complex'
    if errors[1] == errors[0]:
        return 'complex_tie'
    return 'complex_error' if errors[1] > errors[0] else ''
