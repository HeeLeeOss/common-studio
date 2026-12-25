"""Ensemble desync: each player a little early or late, seeded and bounded.

Parameter, under ``effects`` in the configuration:

``effects["desync"]["spread_ms"]``
    The most, in milliseconds at the configured tempo, that a note may start early or late, from 0 (no desync, the
    default) to ``MAX_DESYNC_MS`` (30). Above the maximum, below 0, not a number, or any other parameter name:
    ``ValueError``.

The seed, the part's name and the onset pick the direction and distance, so parts differ from each other. Notes that
one part starts together move together. The melody part is left alone while ``melody_exempt`` is true.

An early note keeps its length. A late note keeps its end, so it is that much shorter and no note ends later than it
did. An onset never leaves its bar: on a bar line a note that would be early is late instead, and elsewhere a shift
stops at the bar line. Later effects that look at bars therefore see each part play in the same bars as before.

Where an early note would now overlap the end of the same part's previous note of that pitch, the previous note is
shortened to make room. Pitches and velocities are not changed.
"""

from __future__ import annotations

import random
from bisect import bisect_left
from dataclasses import replace
from fractions import Fraction

from .config import PerformanceConfig, _number
from .model import Performance, PerformedNote, PerformedPart

MAX_DESYNC_MS = 30
_STEPS = 1000
_SHORTEST = Fraction(1, 960)  # beats; the pipeline's minimum duration


def _spread(config: PerformanceConfig) -> Fraction:
    """The configured spread in beats."""
    parameters = config.effects.get("desync", {})
    unknown = sorted(set(parameters) - {"spread_ms"})
    if unknown:
        raise ValueError(f"effects.desync takes only spread_ms, not: {', '.join(map(repr, unknown))}")
    value = _number(parameters.get("spread_ms", 0), "effects.desync.spread_ms", 0, MAX_DESYNC_MS)
    return Fraction(str(value)) * Fraction(str(config.tempo)) / 60_000


def _loosen(part: PerformedPart, spread: Fraction, seed: int, per_bar: int) -> PerformedPart:
    shortest: dict[Fraction, Fraction] = {}  # onset -> the shortest note starting there
    for note in part.notes:
        shortest[note.beat] = min(note.duration, shortest.get(note.beat, note.duration))

    offsets = {}
    for onset, length in shortest.items():
        stream = random.Random(f"desync:{seed}:{part.name!r}:{onset}")
        offset = spread * Fraction(stream.randint(-_STEPS, _STEPS), _STEPS)
        into_bar = onset % per_bar
        if offset < 0 and not into_bar:
            offset = -offset
        latest = max(min(length, per_bar - into_bar) - _SHORTEST, Fraction(0))
        offsets[onset] = min(max(offset, -into_bar), latest)

    def move(note: PerformedNote) -> PerformedNote:
        offset = offsets[note.beat]
        return replace(note, beat=note.beat + offset, duration=note.duration - max(offset, 0))

    moved = [move(note) for note in part.notes]

    onsets: dict[int, list[Fraction]] = {}  # pitch -> onsets as they were, in order
    for note in sorted(part.notes, key=lambda n: n.beat):
        onsets.setdefault(note.pitch, []).append(note.beat)
    for index, note in enumerate(part.notes):
        later = onsets[note.pitch]
        following = bisect_left(later, note.beat + note.duration)
        if following < len(later):
            room = later[following] + offsets[later[following]] - moved[index].beat
            if moved[index].duration > room:
                moved[index] = replace(moved[index], duration=max(room, _SHORTEST))

    return replace(part, notes=tuple(moved))


def desync(performance: Performance, config: PerformanceConfig) -> Performance:
    spread = _spread(config)
    if not spread:
        return performance
    parts = tuple(
        part if config.melody_exempt and part.name == config.melody
        else _loosen(part, spread, config.seed, performance.beats_per_bar)
        for part in performance.parts
    )
    return replace(performance, parts=parts)
