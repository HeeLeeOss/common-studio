"""Chord roll: the notes of a chord start one after another, from the lowest up.

**Parameter**, under ``effects["chord_roll"]``:

``spread``
    How many beats after the chord's lowest note its highest note starts: a number from 0 (no roll, the default) to
    ``MAX_ROLL_SPREAD``. Anything else, and any other parameter name, is refused with ``ValueError``.

A chord is the notes of one part that the score starts together. The lowest stays put, the others follow in order of
pitch at equal steps, and notes of the same pitch stay together. Every note ends where it did. A roll takes no more
than ``ROLL_MAX_SHARE`` of the chord's shortest note, so short chords roll faster rather than losing notes. Single
notes, and notes an earlier effect added, are not moved, and the melody part is left alone while it is exempt. No
randomness is used, so the seed makes no difference. Velocities are not changed.
"""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

from .config import PerformanceConfig
from .model import Performance, PerformedPart

MAX_ROLL_SPREAD = Fraction(1, 4)  # beats
ROLL_MAX_SHARE = Fraction(1, 2)


def _spread_parameter(config: PerformanceConfig) -> Fraction:
    parameters = config.effects.get("chord_roll", {})
    unknown = sorted(repr(name) for name in parameters if name != "spread")
    if unknown:
        raise ValueError(f"effects.chord_roll has no such parameter: {', '.join(unknown)}")
    value = parameters.get("spread", 0)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= MAX_ROLL_SPREAD:
        raise ValueError(f"effects.chord_roll.spread must be a number from 0 to {MAX_ROLL_SPREAD}, not {value!r}")
    return Fraction(str(value))


def _roll_part(part: PerformedPart, spread: Fraction) -> PerformedPart:
    notes = list(part.notes)
    chords: dict[Fraction, list[int]] = {}
    for index, note in enumerate(notes):
        if note.written is not None:
            chords.setdefault(note.written, []).append(index)
    for members in chords.values():
        pitches = sorted({notes[i].pitch for i in members})
        if len(pitches) < 2:
            continue
        width = min(spread, min(notes[i].duration for i in members) * ROLL_MAX_SHARE)
        for i in members:
            late = width * pitches.index(notes[i].pitch) / (len(pitches) - 1)
            notes[i] = replace(notes[i], beat=notes[i].beat + late, duration=notes[i].duration - late)
    return replace(part, notes=tuple(notes))


def chord_roll(performance: Performance, config: PerformanceConfig) -> Performance:
    spread = _spread_parameter(config)
    if not spread:
        return performance
    parts = tuple(
        part if config.melody_exempt and part.name == config.melody else _roll_part(part, spread)
        for part in performance.parts
    )
    return replace(performance, parts=parts)
