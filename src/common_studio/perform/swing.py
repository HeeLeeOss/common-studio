"""Swing: the second half of each beat starts late.

Time inside a beat is stretched so that the half-beat point moves later by ``swing * SWING_MAX_DELAY`` beats while the
beats themselves stay put. At 1 the off-beat eighth of a quarter-note beat falls two thirds of the way through, the
triplet feel. Notes between those points move in proportion, so their order is kept. Velocities are not changed.
"""

from __future__ import annotations

from fractions import Fraction

from .config import PerformanceConfig
from .model import Performance, shape, warp

SWING_MAX_DELAY = Fraction(1, 6)  # beats
_HALF = Fraction(1, 2)


def swing(performance: Performance, config: PerformanceConfig) -> Performance:
    if not config.swing:
        return performance
    middle = _HALF + Fraction(str(config.swing)) * SWING_MAX_DELAY

    def position(beat: Fraction) -> Fraction:
        whole, inside = divmod(beat, 1)
        if inside <= _HALF:
            return whole + inside / _HALF * middle
        return whole + middle + (inside - _HALF) / _HALF * (1 - middle)

    return shape(performance, config, lambda note: warp(note, position))
