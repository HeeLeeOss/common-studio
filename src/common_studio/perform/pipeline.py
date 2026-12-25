"""The effect pipeline: one fixed order, one named slot per effect.

The slots apply in this order (``PIPELINE``):

1. ``swing``: the second half of each beat starts late (``swing`` module).
2. ``groove``: a lay-back on every other beat of the bar (``groove`` module).
3. ``accent``: velocity follows the metre (``accent`` module).
4. ``rubato``: a tempo curve all parts follow (``rubato`` module).
5. ``desync``: parts start a little apart (``desync`` module).
6. ``fills``: added notes where a part rests (``fills`` module).
7. ``chord_roll``: chords roll from the lowest note up (``chord_roll`` module).
8. ``traits``: each player's own timing, length and loudness (``traits`` module).

A slot that is not yet added changes nothing, and refuses parameters given for it under ``effects`` rather than
ignoring them. To add an effect, write its module and replace its own entry in ``SLOTS``; its parameters are read from
``config.effects``. An effect is ``effect(performance, config)`` and returns a performance.

After every slot the pipeline restores these limits: no onset before beat 0, velocity a whole number from 1 to 127,
and a duration of at least ``MIN_DURATION``.
"""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction
from typing import Callable

from ..model import Arrangement
from .accent import accent
from .chord_roll import chord_roll
from .config import LATER_SLOTS, PerformanceConfig
from .desync import desync
from .fills import fills
from .groove import groove
from .model import Performance, PerformedNote, PerformedPart
from .rubato import rubato
from .swing import swing
from .traits import traits

Effect = Callable[[Performance, PerformanceConfig], Performance]

MIN_DURATION = Fraction(1, 960)  # beats


def _not_yet_added(name: str) -> Effect:
    def effect(performance: Performance, config: PerformanceConfig) -> Performance:
        if name in config.effects:
            raise ValueError(f"the {name} effect is not available yet, so its parameters cannot be applied")
        return performance

    return effect


PIPELINE = ("swing", "groove", "accent") + LATER_SLOTS

SLOTS: dict[str, Effect] = {
    "swing": swing,
    "groove": groove,
    "accent": accent,
    **{name: _not_yet_added(name) for name in LATER_SLOTS},
    "rubato": rubato,
    "desync": desync,
    "fills": fills,
    "chord_roll": chord_roll,
    "traits": traits,
}


def _limit_note(note: PerformedNote) -> PerformedNote:
    return replace(
        note,
        beat=max(Fraction(note.beat), Fraction(0)),
        duration=max(Fraction(note.duration), MIN_DURATION),
        velocity=min(max(round(note.velocity), 1), 127),
    )


def _limit(performance: Performance) -> Performance:
    parts = tuple(replace(p, notes=tuple(_limit_note(n) for n in p.notes)) for p in performance.parts)
    return replace(performance, parts=parts)


def perform(arrangement: Arrangement, config: PerformanceConfig) -> Performance:
    """Perform an arrangement. The arrangement is only read.

    Raises ``ValueError`` when the configuration names a melody part the arrangement does not have.
    """
    names = [part.name for part in arrangement.parts]
    if config.melody not in names:
        raise ValueError(f"unknown melody part {config.melody!r}; the arrangement has: {', '.join(names) or 'none'}")
    performance = Performance(
        config.tempo,
        tuple(
            PerformedPart(
                part.name,
                tuple(PerformedNote(n.beat, n.pitch, n.duration, n.velocity, n.beat) for n in part.notes),
                part.voice,
                part.kit,
            )
            for part in arrangement.parts
        ),
        arrangement.grid.beats_per_bar,
    )
    for name in PIPELINE:
        performance = _limit(SLOTS[name](performance, config))
    return performance
