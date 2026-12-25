"""Player traits: how each player in particular plays.

Traits are given per player, under ``effects`` in the configuration::

    {"traits": {"bass": {"push": -0.5, "steadiness": 0.8}, "keys": {"flair": 0.4}}}

==============  =======  =======  =====================================================================================
trait           range    neutral  what it changes
==============  =======  =======  =====================================================================================
``push``        -1 to 1  0        timing: onsets come ``value * MAX_PUSH`` beats earlier (later when negative)
``steadiness``  0 to 1   1        timing: each onset moves by up to ``(1 - value) * MAX_UNSTEADINESS`` beats, seeded
``flair``       0 to 1   0        velocity: each note moves up or down by up to ``value * MAX_FLAIR``, seeded
``legato``      0 to 1   0        duration: notes are ``value * MAX_LEGATO`` beats longer
``confidence``  -1 to 1  0        velocity: every note moves by ``value * MAX_CONFIDENCE``
==============  =======  =======  =====================================================================================

The maxima are ``MAX_PUSH`` (1/16 beat), ``MAX_UNSTEADINESS`` (1/16 beat), ``MAX_FLAIR`` (12 velocity steps),
``MAX_LEGATO`` (a quarter of a beat) and ``MAX_CONFIDENCE`` (16 velocity steps). A trait left out is neutral. A value
outside its range or not a number, a trait or a part that does not exist, or a part whose traits are not an object, is
refused with ``ValueError``.

A part that is named gets its traits, the melody too: ``melody_exempt`` is about the effects that apply to everyone,
and these were asked for by name. Notes an earlier effect added (``written`` is ``None``) are played like any other.

A moved note keeps its length (before ``legato``). No onset falls before beat 0: a note that would is put on beat 0.
Velocities stay from 1 to 127. Where the traits would make a note run into the next note of the same pitch in that
part, which it did not before, it is shortened to end where that note starts, so ``legato`` can add less than the
amount above to a repeated note. A MIDI file and a player cannot tell overlapping notes of one pitch apart.

The random traits are drawn from the seed, the part's name and where the note was written (where it is played, for an
added note). Notes written together therefore move together, and a rolled chord keeps its shape.
"""

from __future__ import annotations

import random
from bisect import bisect_left
from dataclasses import replace
from fractions import Fraction
from typing import Mapping

from .config import PerformanceConfig, _number
from .model import Performance, PerformedNote, PerformedPart

MAX_PUSH = Fraction(1, 16)  # beats
MAX_UNSTEADINESS = Fraction(1, 16)  # beats
MAX_FLAIR = 12  # velocity steps
MAX_LEGATO = Fraction(1, 4)  # beats
MAX_CONFIDENCE = 16  # velocity steps

_TRAITS = {  # name: (lowest, highest, neutral)
    "push": (-1, 1, 0),
    "steadiness": (0, 1, 1),
    "flair": (0, 1, 0),
    "legato": (0, 1, 0),
    "confidence": (-1, 1, 0),
}
_STEPS = 1000
_SHORTEST = Fraction(1, 960)  # beats; the pipeline's minimum duration


def _checked(part: str, given: object) -> dict[str, Fraction]:
    """One player's traits, every one present."""
    what = f"effects.traits.{part}"
    if not isinstance(given, Mapping):
        raise ValueError(f"{what} is an object of {{trait: value}}")
    unknown = sorted(set(given) - set(_TRAITS))
    if unknown:
        raise ValueError(f"{what} has no such trait: {', '.join(map(repr, unknown))}; they are {', '.join(_TRAITS)}")
    return {
        name: Fraction(str(_number(given.get(name, neutral), f"{what}.{name}", low, high)))
        for name, (low, high, neutral) in _TRAITS.items()
    }


def _draw(*key: object) -> Fraction:
    """A repeatable number from -1 to 1 for this key."""
    stream = random.Random("traits:" + ":".join(map(repr, key)))
    return Fraction(stream.randint(-_STEPS, _STEPS), _STEPS)


def _play(part: PerformedPart, traits: dict[str, Fraction], seed: int) -> PerformedPart:
    early = traits["push"] * MAX_PUSH
    wobble = (1 - traits["steadiness"]) * MAX_UNSTEADINESS
    flair = traits["flair"] * MAX_FLAIR
    longer = traits["legato"] * MAX_LEGATO
    bolder = traits["confidence"] * MAX_CONFIDENCE

    def change(note: PerformedNote) -> PerformedNote:
        # str, so that a whole number and the equal fraction give one key
        onset = str(note.beat if note.written is None else note.written)
        beat, velocity = note.beat - early, note.velocity + bolder
        if wobble:
            beat += wobble * _draw("steadiness", seed, part.name, onset)
        if flair:
            velocity += flair * _draw("flair", seed, part.name, onset, note.pitch)
        return replace(
            note,
            beat=max(beat, Fraction(0)),
            duration=note.duration + longer,
            velocity=min(max(round(velocity), 1), 127),
        )

    moved = [change(note) for note in part.notes]

    order: dict[int, list[int]] = {}  # pitch -> the indexes of its notes, by onset as it was
    for index in sorted(range(len(part.notes)), key=lambda i: part.notes[i].beat):
        order.setdefault(part.notes[index].pitch, []).append(index)
    for indexes in order.values():
        onsets = [part.notes[i].beat for i in indexes]
        for index in indexes:
            note = part.notes[index]
            following = bisect_left(onsets, note.beat + note.duration)
            if following == len(onsets):
                continue
            room = moved[indexes[following]].beat - moved[index].beat
            if moved[index].duration > room:
                moved[index] = replace(moved[index], duration=max(room, _SHORTEST))

    return replace(part, notes=tuple(moved))


def traits(performance: Performance, config: PerformanceConfig) -> Performance:
    given = config.effects.get("traits", {})
    names = [part.name for part in performance.parts]
    unknown = sorted(set(given) - set(names))
    if unknown:
        raise ValueError(f"effects.traits names no such part: {', '.join(map(repr, unknown))}")
    players = {name: _checked(name, value) for name, value in given.items()}
    parts = tuple(
        _play(part, players[part.name], config.seed) if part.name in players else part for part in performance.parts
    )
    return replace(performance, parts=parts)
