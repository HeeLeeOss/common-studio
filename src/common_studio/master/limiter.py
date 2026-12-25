"""A look-ahead peak limiter for a 48 kHz mono or stereo signal.

All channels get the same gain, so the stereo image does not move. The gain at a sample is never more than what that
sample, and the signal just beside it, needs to stay under the ceiling. It comes down over ``LOOKAHEAD`` samples before
a peak and recovers with a time constant of ``RELEASE_SECONDS``.

Peaks between samples are estimated with a short 4x interpolator. It is quicker and rougher than the delivered meter,
so whether the ceiling was kept is for the meter to say, not for this module.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Sequence
from itertools import accumulate
from operator import mul

from ..audio import SAMPLE_RATE

LOOKAHEAD = SAMPLE_RATE // 500  # 2 ms
RELEASE_SECONDS = 0.05
_HALF = 8  # input samples used on each side of an interpolated point


def _taps(fraction: float) -> tuple[float, ...]:
    """A sinc under a Hann window, for the point ``fraction`` of a sample after sample ``_HALF - 1`` of a window."""
    taps = []
    for n in range(2 * _HALF):
        t = n - (_HALF - 1) - fraction  # never zero: fraction is strictly between 0 and 1
        taps.append((0.5 + 0.5 * math.cos(math.pi * t / _HALF)) * math.sin(math.pi * t) / (math.pi * t))
    gain = sum(taps)
    return tuple(tap / gain for tap in taps)


_PHASES = tuple(_taps(k / 4) for k in (1, 2, 3))


def peak_envelope(channels: Sequence[Sequence[float]]) -> list[float]:
    """For each sample, the highest magnitude of any channel at it or up to one sample to either side of it."""
    length = len(channels[0])
    envelope = [0.0] * length
    for channel in channels:
        padded = [0.0] * (_HALF - 1) + list(channel) + [0.0] * _HALF
        # between[i] is the highest interpolated magnitude between samples i - 1 and i.
        between = [0.0] * (length + 1)
        for i in range(length):
            window = padded[i:i + 2 * _HALF]
            between[i + 1] = max(abs(sum(map(mul, taps, window))) for taps in _PHASES)
        envelope = list(map(max, envelope, map(abs, channel), between, between[1:]))
    return envelope


def _gain_curve(envelope: Sequence[float], ceiling: float) -> list[float]:
    need = [ceiling / peak if peak > ceiling else 1.0 for peak in envelope]

    # The lowest gain needed from each sample to LOOKAHEAD - 1 samples ahead of it.
    hold = [1.0] * len(need)
    ahead: deque[int] = deque()
    for i in range(len(need) - 1, -1, -1):
        while ahead and need[ahead[-1]] >= need[i]:
            ahead.pop()
        ahead.append(i)
        if ahead[0] >= i + LOOKAHEAD:
            ahead.popleft()
        hold[i] = need[ahead[0]]

    release = 1.0 - math.exp(-1.0 / (RELEASE_SECONDS * SAMPLE_RATE))
    gain = hold[0]
    released = []
    for limit in hold:
        gain = min(limit, gain + (1.0 - gain) * release)
        released.append(gain)

    # A moving average turns each step down into a ramp. Every value averaged for a sample already allows for it,
    # so the average does too.
    totals = list(accumulate([released[0]] * LOOKAHEAD + released, initial=0.0))
    return [(totals[i + LOOKAHEAD + 1] - totals[i + 1]) / LOOKAHEAD for i in range(len(released))]


def limit(
    channels: Sequence[Sequence[float]], envelope: Sequence[float], drive: float, ceiling: float
) -> list[list[float]]:
    """The channels amplified by ``drive`` and held under ``ceiling``; both are plain amplitude factors.

    ``envelope`` is ``peak_envelope(channels)``, passed in so that trying several gains measures the signal once.
    """
    gains = [drive * gain for gain in _gain_curve([peak * drive for peak in envelope], ceiling)]
    return [list(map(mul, channel, gains)) for channel in channels]
