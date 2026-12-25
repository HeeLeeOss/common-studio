"""Stereo width: how far apart the two sides of a stereo signal sound.

**Formula.** ``mid = (L + R) / 2`` and ``side = (L - R) / 2``; then ``L' = mid + width * side`` and
``R' = mid - width * side``. The mid signal is kept and the side signal is scaled.

**Parameter.** ``width``, no unit, from 0 (mono: both sides are the mid) through 1 (nothing changes) to ``MAX_WIDTH``.
Above 1 a side may go beyond the level of either input.

The signal must be stereo.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..audio.signal import require_signal
from ._config import RangedConfig

MAX_WIDTH = 2.0


@dataclass(frozen=True)
class WidthConfig(RangedConfig):
    width: float
    RANGES = {"width": (0.0, MAX_WIDTH)}


def apply_width(channels: Sequence[Sequence[float]], config: WidthConfig) -> list[list[float]]:
    require_signal(channels)
    if len(channels) != 2:
        raise ValueError("stereo width needs a left and a right channel")
    pairs = [((left + right) / 2.0, config.width * (left - right) / 2.0) for left, right in zip(*channels)]
    return [[mid + side for mid, side in pairs], [mid - side for mid, side in pairs]]
