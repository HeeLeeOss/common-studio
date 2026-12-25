"""Fills: short runs of added notes where a part rests at the end of a bar.

**Parameter**, under ``effects["fills"]``:

``notes``
    The most notes a fill adds to one part in one bar: a whole number from 0 (no fills, the default) to
    ``MAX_FILL_NOTES``. Anything else, and any other parameter name, is refused with ``ValueError``.

**Where.** A part gets a fill in a bar when it plays in that bar and then rests for at least ``FILL_MIN_REST`` beats
up to the bar line. A bar the part sits out gets none, and the melody part gets none while it is exempt. The fill
takes the last ``FILL_SPAN`` beats of the bar, or the whole rest when that is shorter, cut into ``notes`` equal steps.
Bars are counted on the performed beats, so the fills follow the timing that the earlier effects gave.

**What.** Each step takes one of the pitches the part already plays, chosen by the seed from the ``FILL_CHOICES``
nearest to the note before it, and is ``FILL_SOFTER`` quieter than the note the fill follows. A pitch that would
sound a semitone, major seventh or minor ninth (in any octave) against a note of another part, an earlier fill
included, is never chosen, so fills add no blocking harmony-clash finding. A step with no pitch left stays silent.

Written notes are not changed. An added note has ``written`` set to ``None``. The same notes and seed give the same
fills, whatever order the parts and their notes are listed in. Effects that run later and move or lengthen notes are
outside this guarantee.
"""

from __future__ import annotations

import random
from dataclasses import replace
from fractions import Fraction

from .config import PerformanceConfig
from .model import Performance, PerformedNote, PerformedPart

MAX_FILL_NOTES = 4
FILL_SPAN = Fraction(2)  # beats
FILL_MIN_REST = Fraction(1)  # beats
FILL_CHOICES = 3
FILL_SOFTER = 8  # velocity steps


def _notes_parameter(config: PerformanceConfig) -> int:
    parameters = config.effects.get("fills", {})
    unknown = sorted(repr(name) for name in parameters if name != "notes")
    if unknown:
        raise ValueError(f"effects.fills has no such parameter: {', '.join(unknown)}")
    value = parameters.get("notes", 0)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_FILL_NOTES:
        raise ValueError(f"effects.fills.notes must be a whole number from 0 to {MAX_FILL_NOTES}, not {value!r}")
    return value


def _clashes(pitch: int, start: Fraction, end: Fraction, others: list[PerformedNote]) -> bool:
    return any(
        abs(pitch - other.pitch) % 12 in (1, 11) and other.beat < end and start < other.beat + other.duration
        for other in others
    )


def _fill_part(
    part: PerformedPart, others: list[PerformedNote], per_bar: int, count: int, seed: int
) -> tuple[PerformedNote, ...]:
    if not part.notes:
        return ()
    pitches = sorted({note.pitch for note in part.notes})
    last_bar = max(note.beat for note in part.notes) // per_bar
    added: list[PerformedNote] = []
    for bar in range(last_bar + 1):
        bar_start, bar_end = bar * per_bar, (bar + 1) * per_bar
        before = [note for note in part.notes if note.beat < bar_end]
        if not before:
            continue
        lead = max(before, key=lambda n: (n.beat + n.duration, n.beat, n.pitch, n.velocity))
        rest_from = lead.beat + lead.duration
        if rest_from <= bar_start or bar_end - rest_from < FILL_MIN_REST:
            continue
        start = max(rest_from, bar_end - FILL_SPAN)
        step = (bar_end - start) / count
        rng = random.Random(f"fills:{seed}:{bar}:{part.name}")  # a text seed is the same in every process
        previous = lead.pitch
        for index in range(count):
            at = start + index * step
            free = [p for p in pitches if not _clashes(p, at, at + step, others)]
            if not free:
                continue
            moving = [p for p in free if p != previous] or free
            previous = rng.choice(sorted(moving, key=lambda p: (abs(p - previous), p))[:FILL_CHOICES])
            added.append(PerformedNote(at, previous, step, max(lead.velocity - FILL_SOFTER, 1)))
    return tuple(added)


def fills(performance: Performance, config: PerformanceConfig) -> Performance:
    count = _notes_parameter(config)
    if not count:
        return performance
    parts = list(performance.parts)
    # By name, so that the order the parts are listed in does not change which fill gives way to which.
    for index in sorted(range(len(parts)), key=lambda i: parts[i].name):
        part = parts[index]
        if config.melody_exempt and part.name == config.melody:
            continue
        others = [note for i, other in enumerate(parts) if i != index for note in other.notes]
        added = _fill_part(part, others, performance.beats_per_bar, count, config.seed)
        parts[index] = replace(part, notes=part.notes + added)
    return replace(performance, parts=tuple(parts))
