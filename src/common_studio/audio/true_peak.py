"""True peak after ITU-R BS.1770: the peak of the signal oversampled by an interpolation filter.

The filter is the project's own: a sinc under a Kaiser window, split into one set of taps per position
between two input samples. The recommendation asks for at least 4x oversampling. This uses 8x, because
4x can step over a crest near the top of the audio band by more than half a decibel.

The filter is flat to well above 20 kHz and rolls off towards the 24 kHz Nyquist frequency. A short burst
with its energy just under Nyquist can therefore read low: the tolerance is tested up to 22.5 kHz only.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from operator import mul

from .signal import require_signal

OVERSAMPLING = 8
_HALF = 32  # input samples used on each side of an interpolated point
_BETA = 5.0  # the shape of the Kaiser window: lower narrows the roll-off and adds a little ripple
_BLOCK = 256  # input samples examined together


def _bessel_i0(x: float) -> float:
    """The zeroth-order modified Bessel function of the first kind, by its power series."""
    term = total = 1.0
    k = 0
    while term > total * 1e-17:
        k += 1
        term *= (x / (2.0 * k)) ** 2
        total += term
    return total


def _taps(fraction: float) -> tuple[float, ...]:
    """The taps that give the signal ``fraction`` of a sample after sample ``_HALF - 1`` of a window."""
    taps = []
    for n in range(2 * _HALF):
        t = n - (_HALF - 1) - fraction  # never zero: fraction is strictly between 0 and 1
        window = _bessel_i0(_BETA * math.sqrt(1.0 - (t / _HALF) ** 2)) / _bessel_i0(_BETA)
        taps.append(window * math.sin(math.pi * t) / (math.pi * t))
    gain = sum(taps)
    return tuple(tap / gain for tap in taps)  # unity gain at 0 Hz


# The position on the input sample itself needs no filter: it is the sample.
_PHASES = tuple(_taps(k / OVERSAMPLING) for k in range(1, OVERSAMPLING))
# No filtered value can exceed this times the largest sample in its window.
_MAX_GAIN = max(sum(map(abs, taps)) for taps in _PHASES)


def _channel_peak(samples: Sequence[float], peak: float) -> float:
    """The larger of ``peak`` and the highest magnitude of the oversampled channel."""
    # Silence on both sides, so that what rings before the first and after the last sample is measured.
    padded = [0.0] * (2 * _HALF - 1)
    padded += samples
    padded += [0.0] * (2 * _HALF - 1)
    width = 2 * _HALF
    windows = len(padded) - width + 1
    for start in range(0, windows, _BLOCK):
        stop = min(start + _BLOCK, windows)
        # Skip a block that is too quiet to raise the peak. This changes the time taken, never the result.
        if max(map(abs, padded[start:stop + width - 1])) * _MAX_GAIN <= peak:
            continue
        for i in range(start, stop):
            window = padded[i:i + width]
            for taps in _PHASES:
                value = abs(sum(map(mul, taps, window)))
                if value > peak:
                    peak = value
    return peak


def true_peak(channels: Sequence[Sequence[float]]) -> float:
    """The highest true peak of any channel of a mono or stereo 48 kHz signal, in dBTP.

    Silence reads ``-inf``.
    """
    require_signal(channels)
    # The sample peak first: it is part of the true peak, and it lets more blocks be skipped.
    peak = max(max(map(abs, channel)) for channel in channels)
    for channel in channels:
        peak = _channel_peak(channel, peak)
    return 20.0 * math.log10(peak) if peak > 0.0 else -math.inf
