"""Development-only C99 scoring boundary; normal scoring stays in Python."""
from __future__ import annotations

import ctypes
from functools import lru_cache
import logging
import math
import os
import struct
import subprocess

import numpy as np

_LOG = logging.getLogger(__name__)
_POINTER = ctypes.POINTER(ctypes.c_double)


class _Fixture(list):
    """Own packed storage for one search only, including its sorted coarse grid."""


def prepare(points):
    if _kernel() is None:
        return points
    result = _Fixture(points)
    result.packed = np.asarray(points, dtype=np.float64).reshape(-1, 6)
    return result


@lru_cache(maxsize=1)
def _kernel():
    # Native adoption is deferred; only explicit development comparisons opt in.
    if os.environ.get('PHASEEQ_BIQUAD_NATIVE', '0') != '1':
        return None
    try:
        from runtime.build_biquad_native import ensure_library
        library = ctypes.CDLL(str(ensure_library()))
        library.bq_environment_ok.restype = ctypes.c_int
        if not library.bq_environment_ok():
            raise ValueError('Unsupported floating-point environment')
        score = library.bq_score_float32
        score.argtypes = [_POINTER, _POINTER, ctypes.c_size_t, ctypes.c_double,
            ctypes.c_double, ctypes.c_double, ctypes.c_double, _POINTER,
            _POINTER, ctypes.POINTER(ctypes.c_size_t)]
        score.restype = ctypes.c_int
        # Retain the library owner and reject an incompatible ABI/libm at load.
        probe = (ctypes.c_double*6)(.5, .1, 1., .1, 1.01, 1.)
        values = (ctypes.c_double*5)(1.1, 0., 0., 0., 0.)
        out = (ctypes.c_double*3)()
        visited = ctypes.c_size_t()
        status = score(values, probe, 1, 1e300, 1e300, 1e300, math.log(10), out,
                       None, ctypes.byref(visited))
        hr, hi = 1.1, 0.
        rr, ri = hr/1.01, -hr*.1/1.01
        expected = (math.sqrt((hr-1)**2+(hi-.1)**2),
                    abs(10*math.log(rr*rr+ri*ri)/math.log(10)), abs(math.atan2(ri, rr)))
        if status != 0 or visited.value != 1 or struct.pack('3d', *out) != struct.pack('3d', *expected):
            raise ValueError('C99 scoring self-check failed')
        return library, score
    except (OSError, ValueError, KeyError, AttributeError, ImportError,
            subprocess.SubprocessError) as error:
        _LOG.info('Biquad C99 unavailable; using Python scoring: %s', error)
        return None


def available():
    return _kernel() is not None


def score(values, points, limit, gain_limit, phase_limit, log10_value, trace):
    kernel = _kernel()
    if kernel is None:
        return None
    packed = getattr(points, 'packed', None)
    if packed is None:
        packed = np.asarray(points, dtype=np.float64).reshape(-1, 6)
    result = (ctypes.c_double*3)()
    visited = ctypes.c_size_t()
    output = np.empty(len(points), dtype=np.float64) if trace is not None else None
    status = kernel[1]((ctypes.c_double*5)(*values), packed.ctypes.data_as(_POINTER),
        len(points), limit, gain_limit, phase_limit, log10_value, result,
        output.ctypes.data_as(_POINTER) if output is not None else None, ctypes.byref(visited))
    if status < 0:
        return None
    if trace is not None:
        trace.extend(output[:visited.value].tolist())
    return list(result)
