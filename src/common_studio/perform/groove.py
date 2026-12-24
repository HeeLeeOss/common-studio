"""Groove: a lay-back on every other beat of the bar.

The second, fourth, sixth and later even-numbered beats of each bar start late by ``groove * GROOVE_MAX_LAYBACK``
beats. The other beats stay put, and time between two beats is stretched in proportion. The downbeat never moves,
and a bar of one beat has nothing to lay back. Velocities are not changed.
"""

from __future__ import annotations

from fractions import Fraction

from .config import PerformanceConfig
from .model import Performance, shape, warp

GROOVE_MAX_LAYBACK = Fraction(1, 24)  # beats


def groove(performance: Performance, config: PerformanceConfig) -> Performance:
    if not config.groove:
        return performance
    late = Fraction(str(config.groove)) * GROOVE_MAX_LAYBACK
    per_bar = performance.beats_per_bar

    def shift(beat: int) -> Fraction:
        return late if (beat % per_bar) % 2 else Fraction(0)

    def position(at: Fraction) -> Fraction:
        beat, inside = divmod(at, 1)
        return at + shift(beat) * (1 - inside) + shift(beat + 1) * inside

    return shape(performance, config, lambda note: warp(note, position))
