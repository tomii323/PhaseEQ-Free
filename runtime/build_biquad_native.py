"""Build the optional C99 kernel using an existing compiler; never install one."""
from __future__ import annotations

import hashlib
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FLAGS = ('-O2', '-std=c99', '-ffp-contract=off', '-fno-fast-math', '-fno-builtin')


def ensure_library() -> Path:
    source = ROOT / 'native/biquad_numeric'
    system = platform.system()
    machine = platform.machine()
    # A universal compiler launched by Rosetta may default to the host CPU.
    # Target the Python ABI explicitly and invalidate earlier build artifacts.
    target_flags = ('-arch', machine) if system == 'Darwin' else ()
    digest = hashlib.sha256(b'biquad-build-2' + repr((FLAGS, target_flags)).encode() +
        (source/'bq_numeric.c').read_bytes() + (source/'bq_numeric.h').read_bytes()).hexdigest()[:20]
    suffix = {'Darwin': '.dylib', 'Linux': '.so', 'Windows': '.dll'}[system]
    directory = ROOT / '.launcher/biquad' / (system+'-'+machine) / digest
    target = directory / ('bq_numeric'+suffix)
    if target.is_file():
        return target
    compiler = next((path for name in ('cc', 'clang', 'gcc')
                     if (path := shutil.which(name))), None)
    if compiler is None:
        raise OSError('No supported C99 compiler found')
    directory.mkdir(parents=True, exist_ok=True)
    # A failed or concurrent build must never expose a partial shared library.
    with tempfile.TemporaryDirectory(prefix='build-', dir=directory) as temporary:
        result = Path(temporary) / target.name
        shared = ['-dynamiclib'] if system == 'Darwin' else ['-shared', '-fPIC']
        command = [compiler, *FLAGS, *target_flags, *shared, str(source/'bq_numeric.c'), '-o', str(result)]
        if system != 'Darwin':
            command.append('-lm')
        subprocess.run(command, check=True, capture_output=True, timeout=60)
        result.replace(target)
    return target


if __name__ == '__main__':
    print(ensure_library())
