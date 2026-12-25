"""Bring a mix to a loudness target under a true-peak ceiling, and say honestly whether that worked.

The mix is amplified and, where the gain would take a peak over the ceiling, limited (``limiter``). Limiting takes
loudness away, so the gain is searched for: each try is measured with the delivered meter. Gain alone is searched too,
because at a very low level the meter's absolute gate drops quiet passages and the reading no longer follows the gain
decibel for decibel. The gain stops at the point where the limiter would have to take ``MAX_LIMITING_DB`` off the
highest peak, counted from the level the limiter aims at, which is a little under the ceiling, and by its own estimate
of the peaks. A target that needs more is reported as not reached. Turning the whole signal down is not limiting and is
not counted.

``MasterResult.passed`` is true only when the delivered meter reads the master within ``TOLERANCE_LU`` of the target
and at or below the ceiling. The master is kept at or below the ceiling also when the target is not reached. When it is
not passed, ``message`` also says what stopped it.

A signal in which no block passes the meter's gates, such as silence, has no loudness to bring anywhere: it is returned
as it is, apart from being turned down if it is over the ceiling, and not passed. A signal the meter refuses (shorter
than 400 ms, not finite, or not one or two channels of equal length) raises ``ValueError``.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..audio import integrated_loudness, true_peak
from .config import MasterConfig
from .limiter import limit, peak_envelope

TOLERANCE_LU = 0.5
MAX_LIMITING_DB = 24.0
_AIM_LU = 0.1  # the search stops this close to the target, well inside the tolerance
_MAX_TRIES = 12
_MARGIN_DB = 0.2  # the limiter first aims this far under the ceiling, as its peak estimate is rougher than the meter
_MAX_CORRECTIONS = 4
_ABSOLUTE_GATE_LUFS = -70.0  # of BS.1770: the meter reads nothing below this


@dataclass(frozen=True)
class MasterResult:
    passed: bool
    channels: list[list[float]]
    loudness: float  # LUFS, of ``channels``
    true_peak: float  # dBTP, of ``channels``
    message: str


def _amplitude(db: float) -> float:
    return 10.0 ** (db / 20.0)


def _scaled(channels: Sequence[Sequence[float]], db: float) -> list[list[float]]:
    factor = _amplitude(db)
    return [[sample * factor for sample in channel] for channel in channels]


@dataclass(frozen=True)
class _Try:
    channels: list[list[float]]
    loudness: float
    gain: float  # dB
    at_highest: bool  # the search ran into the highest gain it was allowed and was still short of the target


def _search(render: Callable[[float], list[list[float]]], start: float, highest: float, target: float) -> _Try:
    """Of the gains tried, in dB, the one whose ``render`` reads closest to the target."""
    gain = min(start, highest)
    low, high = -math.inf, math.inf  # the closest gains seen to fall short of the target and to overshoot it
    best, best_gain, best_loudness, best_miss = None, gain, -math.inf, math.inf
    previous = None
    at_highest = False
    for _ in range(_MAX_TRIES):
        out = render(gain)
        loudness = integrated_loudness(out)
        miss = target - loudness
        if best is None or abs(miss) < best_miss:
            best, best_gain, best_loudness, best_miss = out, gain, loudness, abs(miss)
        at_highest = miss > _AIM_LU and gain >= highest
        if abs(miss) <= _AIM_LU or at_highest:
            break
        if miss > 0:
            low = gain
        else:
            high = gain
        # How much loudness a dB of gain has been buying: 1 without limiting, less the harder the limiter works.
        slope = 1.0
        if previous is not None and gain != previous[0] and math.isfinite(loudness) and math.isfinite(previous[1]):
            slope = min(max((loudness - previous[1]) / (gain - previous[0]), 0.1), 1.0)
        previous = (gain, loudness)
        gain = min(gain + (miss / slope if math.isfinite(miss) else MAX_LIMITING_DB), highest)
        if not low < gain < high:
            gain = (low + high) / 2.0
    return _Try(best, best_loudness, best_gain, at_highest)


def _bring_to(
    mix: list[list[float]], loudness: float, peak: float, config: MasterConfig
) -> tuple[list[list[float]], float, float, bool]:
    """The mix brought towards the target: the signal, its loudness, its true peak and whether the cap stopped it."""
    target = config.target_lufs
    start = target - loudness
    headroom = config.ceiling_dbtp - peak
    if start <= headroom:
        plain = _search(lambda gain: _scaled(mix, gain), start, headroom, target)
        if not plain.at_highest:
            return plain.channels, plain.loudness, true_peak(plain.channels), False
    envelope = peak_envelope(mix)
    highest_peak = 20.0 * math.log10(max(envelope))  # not silent: the mix has a loudness
    ceiling = config.ceiling_dbtp - _MARGIN_DB
    for _ in range(_MAX_CORRECTIONS):
        found = _search(
            lambda gain: limit(mix, envelope, _amplitude(gain), _amplitude(ceiling)),
            # Measured from where the limiter aims now, so a lower aim cannot make it take more than the maximum.
            start, ceiling - highest_peak + MAX_LIMITING_DB, target,
        )
        measured_peak = true_peak(found.channels)
        excess = measured_peak - config.ceiling_dbtp
        if excess <= 0:
            break
        ceiling -= excess + 0.05
        start = found.gain  # the next search begins where this one ended
    return found.channels, found.loudness, measured_peak, found.at_highest


def master(channels: Sequence[Sequence[float]], config: MasterConfig) -> MasterResult:
    """Master a 48 kHz mono or stereo mix, one sample sequence per channel. The sequences given are not changed."""
    mix = [list(channel) for channel in channels]
    loudness = integrated_loudness(mix)  # also refuses a signal of the wrong shape
    peak = true_peak(mix)
    if math.isfinite(loudness):
        out, measured, measured_peak, capped = _bring_to(mix, loudness, peak, config)
    else:
        out, measured, measured_peak, capped = mix, loudness, peak, False

    if measured_peak > config.ceiling_dbtp:
        # The ceiling holds whatever else does not: turn the whole signal down by what is left over.
        out = _scaled(out, config.ceiling_dbtp - measured_peak - 0.001)
        measured, measured_peak = integrated_loudness(out), true_peak(out)

    passed = abs(measured - config.target_lufs) <= TOLERANCE_LU and measured_peak <= config.ceiling_dbtp
    message = (
        f"target {config.target_lufs:.2f} LUFS {'reached' if passed else 'not reached'} under a ceiling of "
        f"{config.ceiling_dbtp:.2f} dBTP: measured {measured:.2f} LUFS, true peak {measured_peak:.2f} dBTP"
    )
    if not passed:
        if not math.isfinite(loudness):
            reason = "the mix has no loudness the meter can read"
        elif config.target_lufs < _ABSOLUTE_GATE_LUFS:
            reason = f"the meter reads nothing below its absolute gate of {_ABSOLUTE_GATE_LUFS:g} LUFS"
        elif capped:
            reason = f"the limiter already takes {MAX_LIMITING_DB:g} dB off the highest peak, the most it is allowed"
        else:
            reason = "no gain tried came close enough"
        message += f"; {reason}"
    return MasterResult(passed, out, measured, measured_peak, message)
