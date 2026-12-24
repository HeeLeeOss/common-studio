"""The performed notes: what is actually played, as opposed to what the score says.

These are separate types from the score's ``Note`` and ``Part``. They do not validate on construction, so an effect
may build a value out of range; the pipeline brings it back after each slot (see ``pipeline``). ``beat`` and
``duration`` are in the score's beats, exact fractions, and seconds follow from ``Performance.tempo``.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from fractions import Fraction
from typing import Callable, Optional

from .config import PerformanceConfig


@dataclass(frozen=True)
class PerformedNote:
    """One played note. ``written`` is where the score put it, which stays fixed while effects move ``beat``."""

    beat: Fraction
    pitch: int
    duration: Fraction
    velocity: int
    written: Optional[Fraction] = None  # None for a note an effect added: it was never written


@dataclass(frozen=True)
class PerformedPart:
    name: str
    notes: tuple[PerformedNote, ...] = ()
    voice: Optional[str] = None
    kit: Optional[str] = None


@dataclass(frozen=True)
class Performance:
    tempo: float  # beats per minute
    parts: tuple[PerformedPart, ...] = ()
    beats_per_bar: int = 4


def shape(
    performance: Performance, config: PerformanceConfig, change: Callable[[PerformedNote], PerformedNote]
) -> Performance:
    """Apply ``change`` to every note of every part, leaving the melody part alone while it is exempt."""
    parts = tuple(
        part if config.melody_exempt and part.name == config.melody
        else replace(part, notes=tuple(change(note) for note in part.notes))
        for part in performance.parts
    )
    return replace(performance, parts=parts)


def warp(note: PerformedNote, position: Callable[[Fraction], Fraction]) -> PerformedNote:
    """Move a note's start and end through ``position``, a time map that never runs backwards.

    Mapping both ends keeps notes that touched still touching, so an effect on timing opens no gaps or overlaps.
    """
    start = position(note.beat)
    return replace(note, beat=start, duration=position(note.beat + note.duration) - start)
