"""Stem gain: one level change for a whole signal.

**Formula.** ``y[n] = x[n] * 10 ** (gain_db / 20)`` for every sample of every channel.

**Parameter.** ``gain_db``, in dB (decibels of amplitude), from ``MIN_GAIN_DB`` to ``MAX_GAIN_DB``. 0 changes nothing.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..audio.signal import require_signal
from ._config import RangedConfig

MIN_GAIN_DB = -60.0
MAX_GAIN_DB = 24.0


@dataclass(frozen=True)
class GainConfig(RangedConfig):
    gain_db: float
    RANGES = {"gain_db": (MIN_GAIN_DB, MAX_GAIN_DB)}


def apply_gain(channels: Sequence[Sequence[float]], config: GainConfig) -> list[list[float]]:
    require_signal(channels)
    factor = 10.0 ** (config.gain_db / 20.0)
    return [[sample * factor for sample in channel] for channel in channels]
