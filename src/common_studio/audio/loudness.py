"""Integrated loudness after ITU-R BS.1770: K-weighting, 400 ms blocks and the two gates."""

from __future__ import annotations

import math
from collections.abc import Sequence

from .signal import SAMPLE_RATE, require_signal

# The K-weighting filters at 48 kHz, with the coefficients the recommendation tabulates: (b0, b1, b2, a1, a2).
_SHELF = (1.53512485958697, -2.69169618940638, 1.19839281085285, -1.69065929318241, 0.73248077421585)
_HIGH_PASS = (1.0, -2.0, 1.0, -1.99004745483398, 0.99007225036621)

_STEP = SAMPLE_RATE // 10  # 100 ms: a new block starts this often, so blocks overlap by 75 %
_STEPS_PER_BLOCK = 4  # 400 ms
_OFFSET = -0.691
_ABSOLUTE_GATE = -70.0  # LUFS
_RELATIVE_GATE = -10.0  # LU below the mean of the blocks that pass the absolute gate
# Filter state this small is silence. Left to decay, it becomes subnormal, which is many times slower to compute with.
_NEGLIGIBLE = 1e-30


def _step_energies(samples: Sequence[float]) -> list[float]:
    """The sum of squares of the K-weighted signal over each whole 100 ms step."""
    b0, b1, b2, a1, a2 = _SHELF
    d0, d1, d2, c1, c2 = _HIGH_PASS
    s1 = s2 = h1 = h2 = 0.0  # the state of the two filters, in transposed direct form II
    energies = []
    for start in range(0, len(samples) - _STEP + 1, _STEP):
        energy = 0.0
        for x in samples[start:start + _STEP]:
            y = b0 * x + s1
            s1 = b1 * x - a1 * y + s2
            s2 = b2 * x - a2 * y
            z = d0 * y + h1
            h1 = d1 * y - c1 * z + h2
            h2 = d2 * y - c2 * z
            energy += z * z
        energies.append(energy)
        if max(abs(s1), abs(s2), abs(h1), abs(h2)) < _NEGLIGIBLE:
            s1 = s2 = h1 = h2 = 0.0
    return energies


def _loudness(power: float) -> float:
    return _OFFSET + 10.0 * math.log10(power) if power > 0.0 else -math.inf


def integrated_loudness(channels: Sequence[Sequence[float]]) -> float:
    """The gated loudness of a mono or stereo 48 kHz signal, in LUFS.

    A signal in which no block passes the gates, such as silence, reads ``-inf``. A signal shorter than
    one 400 ms block has no integrated loudness and is refused with ``ValueError``. Samples after the last
    whole block are not measured.
    """
    require_signal(channels)
    if len(channels[0]) < _STEP * _STEPS_PER_BLOCK:
        raise ValueError("integrated loudness needs at least 400 ms of signal")

    # Mono, left and right all have a channel weight of 1, so the channels' powers simply add.
    steps = [sum(energies) for energies in zip(*map(_step_energies, channels))]
    powers = [
        sum(steps[i:i + _STEPS_PER_BLOCK]) / (_STEP * _STEPS_PER_BLOCK)
        for i in range(len(steps) - _STEPS_PER_BLOCK + 1)
    ]

    powers = [p for p in powers if _loudness(p) > _ABSOLUTE_GATE]
    if not powers:
        return -math.inf
    threshold = _loudness(sum(powers) / len(powers)) + _RELATIVE_GATE
    powers = [p for p in powers if _loudness(p) > threshold]
    return _loudness(sum(powers) / len(powers))
