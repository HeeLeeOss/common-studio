"""Accent: velocity follows the metre.

At an amount of 1 a note on the first beat of a bar gains ``DOWNBEAT_GAIN``, a note on any other beat gains
``BEAT_GAIN``, and a note between beats loses ``OFFBEAT_CUT``; smaller amounts scale these. The position is the one
written in the score, so swing and groove do not turn an on-beat note into an off-beat one. Timing is not changed.
"""

from __future__ import annotations

from dataclasses import replace

from .config import PerformanceConfig
from .model import Performance, PerformedNote, shape

DOWNBEAT_GAIN = 16
BEAT_GAIN = 4
OFFBEAT_CUT = 10


def accent(performance: Performance, config: PerformanceConfig) -> Performance:
    if not config.accent:
        return performance

    def change(note: PerformedNote) -> PerformedNote:
        at = note.beat if note.written is None else note.written
        if at % performance.beats_per_bar == 0:
            step = DOWNBEAT_GAIN
        elif at % 1 == 0:
            step = BEAT_GAIN
        else:
            step = -OFFBEAT_CUT
        return replace(note, velocity=note.velocity + round(config.accent * step))

    return shape(performance, config, change)
