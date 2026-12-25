"""EQ: one peaking (bell) band, which raises or lowers the level around a centre frequency.

**Formula.** The analogue prototype, with the centre at 1 rad/s and ``A = 10 ** (gain_db / 40)``, is
``H(s) = (s*s + s*A/q + 1) / (s*s + s/(A*q) + 1)``. At the centre its gain is ``A*A``, which is ``gain_db``, and far
below and above it is 1. It is carried to 48 kHz by the bilinear transform, with the centre pre-warped:
``s = (1 - 1/z) / (K * (1 + 1/z))`` and ``K = tan(pi * frequency_hz / 48000)``, which gives

    b0 = 1 + A*K/q + K*K      b1 = 2*(K*K - 1)      b2 = 1 - A*K/q + K*K
    a0 = 1 + K/(A*q) + K*K    a1 = b1               a2 = 1 - K/(A*q) + K*K

    y[n] = (b0*x[n] + b1*x[n-1] + b2*x[n-2] - a1*y[n-1] - a2*y[n-2]) / a0

Each channel is filtered on its own, from silence, and the result is as long as the input, so what would ring on after
the last sample is not kept. More bands are made by applying the function again.

**Parameters.**

* ``frequency_hz``: the centre, in Hz, from ``MIN_FREQUENCY_HZ`` to ``MAX_FREQUENCY_HZ``.
* ``gain_db``: the gain at the centre, in dB, from ``MIN_EQ_GAIN_DB`` to ``MAX_EQ_GAIN_DB``. 0 changes nothing.
* ``q``: no unit, from ``MIN_Q`` to ``MAX_Q``. The higher it is, the narrower the band; it is roughly the centre
  frequency over the width of the band at half the gain in dB.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from ..audio.signal import SAMPLE_RATE, require_signal
from ._config import RangedConfig

MIN_FREQUENCY_HZ = 20.0
MAX_FREQUENCY_HZ = 20000.0
MIN_EQ_GAIN_DB = -24.0
MAX_EQ_GAIN_DB = 24.0
MIN_Q = 0.1
MAX_Q = 18.0
_BLOCK = 4800
# Filter state this small is silence. Left to decay, it becomes subnormal, which is many times slower to compute with.
_NEGLIGIBLE = 1e-30


@dataclass(frozen=True)
class EqConfig(RangedConfig):
    frequency_hz: float
    gain_db: float
    q: float
    RANGES = {
        "frequency_hz": (MIN_FREQUENCY_HZ, MAX_FREQUENCY_HZ),
        "gain_db": (MIN_EQ_GAIN_DB, MAX_EQ_GAIN_DB),
        "q": (MIN_Q, MAX_Q),
    }


def _coefficients(config: EqConfig) -> tuple[float, float, float, float, float]:
    """``(b0, b1, b2, a1, a2)``, each already divided by ``a0``."""
    a = 10.0 ** (config.gain_db / 40.0)
    k = math.tan(math.pi * config.frequency_hz / SAMPLE_RATE)
    a0 = 1.0 + k / (a * config.q) + k * k
    b1 = 2.0 * (k * k - 1.0) / a0
    return (
        (1.0 + a * k / config.q + k * k) / a0, b1, (1.0 - a * k / config.q + k * k) / a0,
        b1, (1.0 - k / (a * config.q) + k * k) / a0,
    )


def apply_eq(channels: Sequence[Sequence[float]], config: EqConfig) -> list[list[float]]:
    require_signal(channels)
    b0, b1, b2, a1, a2 = _coefficients(config)
    filtered = []
    for channel in channels:
        s1 = s2 = 0.0  # transposed direct form II
        out: list[float] = []
        for start in range(0, len(channel), _BLOCK):
            for x in channel[start:start + _BLOCK]:
                y = b0 * x + s1
                s1 = b1 * x - a1 * y + s2
                s2 = b2 * x - a2 * y
                out.append(y)
            if max(abs(s1), abs(s2)) < _NEGLIGIBLE:
                s1 = s2 = 0.0
        filtered.append(out)
    return filtered
