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
from itertools import accumulate, chain, islice, repeat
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


def _between(padded: Sequence[float], length: int, taps: Sequence[float]) -> list[float]:
    """The magnitude of one interpolated point after each of ``length`` samples.

    The 16 products are written out: on a whole piece this is where much of mastering's time goes, and a loop or
    ``sum(map(mul, ...))`` over each window takes markedly longer.
    """
    a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p = taps
    return [
        abs(a * s0 + b * s1 + c * s2 + d * s3 + e * s4 + f * s5 + g * s6 + h * s7
            + i * s8 + j * s9 + k * s10 + l * s11 + m * s12 + n * s13 + o * s14 + p * s15)
        for s0, s1, s2, s3, s4, s5, s6, s7, s8, s9, s10, s11, s12, s13, s14, s15
        # Views, not slices: sixteen copies of a whole piece would take gigabytes.
        in zip(*(islice(padded, offset, offset + length) for offset in range(2 * _HALF)))
    ]


def peak_envelope(channels: Sequence[Sequence[float]]) -> list[float]:
    """For each sample, the highest magnitude of any channel at it or up to one sample to either side of it."""
    length = len(channels[0])
    envelope = [0.0] * length
    for channel in channels:
        padded = [0.0] * (_HALF - 1) + list(channel) + [0.0] * _HALF
        # between[i] is the highest interpolated magnitude between samples i - 1 and i.
        between = [0.0, *map(max, *(_between(padded, length, taps) for taps in _PHASES))]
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
    del need  # each of these lists is as long as the piece, so none is kept longer than it is used

    release = 1.0 - math.exp(-1.0 / (RELEASE_SECONDS * SAMPLE_RATE))
    gain = hold[0]
    released = []
    for limit in hold:
        gain = min(limit, gain + (1.0 - gain) * release)
        released.append(gain)
    del hold

    # A moving average turns each step down into a ramp. Every value averaged for a sample already allows for it,
    # so the average does too.
    length = len(released)
    totals = list(accumulate(chain(repeat(released[0], LOOKAHEAD), released), initial=0.0))
    del released
    return [(totals[i + LOOKAHEAD + 1] - totals[i + 1]) / LOOKAHEAD for i in range(length)]


def limit(
    channels: Sequence[Sequence[float]], envelope: Sequence[float], drive: float, ceiling: float
) -> list[list[float]]:
    """The channels amplified by ``drive`` and held under ``ceiling``; both are plain amplitude factors.

    ``envelope`` is ``peak_envelope(channels)``, passed in so that trying several gains measures the signal once.
    """
    gains = [drive * gain for gain in _gain_curve([peak * drive for peak in envelope], ceiling)]
    return [list(map(mul, channel, gains)) for channel in channels]
