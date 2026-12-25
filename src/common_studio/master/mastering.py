"""Bring a mix to a loudness target under a true-peak ceiling, and say honestly whether that worked.

The mix is amplified and, where the gain would take a peak over the ceiling, limited (``limiter``). Limiting takes
loudness away, so the gain is searched for: each try is measured with the delivered meter. The gain stops at the point
where the limiter would have to take ``MAX_LIMITING_DB`` off the highest peak; a target that needs more is reported as
not reached.

``MasterResult.passed`` is true only when the delivered meter reads the master within ``TOLERANCE_LU`` of the target
and at or below the ceiling. The master is kept at or below the ceiling also when the target is not reached.

A signal in which no block passes the meter's gates, such as silence, has no loudness to bring anywhere: it is returned
as it is, apart from being turned down if it is over the ceiling, and not passed. A signal the meter refuses (shorter
than 400 ms, not finite, or not one or two channels of equal length) raises ``ValueError``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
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


def _search(
    mix: Sequence[Sequence[float]], envelope: Sequence[float], start: float, highest: float, ceiling: float,
    target: float,
) -> list[list[float]]:
    """The limited signal, among the gains tried, whose loudness is closest to the target. Gains are in dB."""
    gain = min(start, highest)
    low, high = -math.inf, math.inf  # the closest gains seen to fall short of the target and to overshoot it
    best, best_miss = None, math.inf
    previous = None
    for _ in range(_MAX_TRIES):
        out = limit(mix, envelope, _amplitude(gain), _amplitude(ceiling))
        loudness = integrated_loudness(out)
        miss = target - loudness
        if best is None or abs(miss) < best_miss:
            best, best_miss = out, abs(miss)
        if abs(miss) <= _AIM_LU or (miss > 0 and gain >= highest):
            break
        if miss > 0:
            low = gain
        else:
            high = gain
        # How much loudness a dB of gain has been buying: 1 without limiting, less the harder the limiter works.
        slope = 1.0
        if previous is not None and gain != previous[0]:
            slope = min(max((loudness - previous[1]) / (gain - previous[0]), 0.1), 1.0)
        previous = (gain, loudness)
        gain = min(gain + (miss / slope if math.isfinite(miss) else MAX_LIMITING_DB), highest)
        if not low < gain < high:
            gain = (low + high) / 2.0
    return best


def _bring_to(mix: Sequence[Sequence[float]], loudness: float, peak: float, config: MasterConfig) -> list[list[float]]:
    start = config.target_lufs - loudness
    headroom = config.ceiling_dbtp - peak
    if start <= headroom:
        return _scaled(mix, start)  # gain alone does it, so nothing needs limiting
    envelope = peak_envelope(mix)
    ceiling = config.ceiling_dbtp - _MARGIN_DB
    for _ in range(_MAX_CORRECTIONS):
        out = _search(mix, envelope, start, headroom + MAX_LIMITING_DB, ceiling, config.target_lufs)
        excess = true_peak(out) - config.ceiling_dbtp
        if excess <= 0:
            break
        ceiling -= excess + 0.05
    return out


def master(channels: Sequence[Sequence[float]], config: MasterConfig) -> MasterResult:
    """Master a 48 kHz mono or stereo mix, one sample sequence per channel. The sequences given are not changed."""
    mix = [list(channel) for channel in channels]
    loudness = integrated_loudness(mix)  # also refuses a signal of the wrong shape
    peak = true_peak(mix)
    out = _bring_to(mix, loudness, peak, config) if math.isfinite(loudness) else mix

    measured_peak = true_peak(out)
    if measured_peak > config.ceiling_dbtp:
        # The ceiling holds whatever else does not: turn the whole signal down by what is left over.
        out = _scaled(out, config.ceiling_dbtp - measured_peak - 0.001)
        measured_peak = true_peak(out)
    measured = integrated_loudness(out)

    passed = abs(measured - config.target_lufs) <= TOLERANCE_LU and measured_peak <= config.ceiling_dbtp
    message = (
        f"target {config.target_lufs:.2f} LUFS {'reached' if passed else 'not reached'} under a ceiling of "
        f"{config.ceiling_dbtp:.2f} dBTP: measured {measured:.2f} LUFS, true peak {measured_peak:.2f} dBTP"
    )
    return MasterResult(passed, out, measured, measured_peak, message)
