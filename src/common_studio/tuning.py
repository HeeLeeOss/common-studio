"""Tuning systems: the frequency of each note for a configured tonic.

Three systems are defined, each as twelve pitch-class ratios measured from the tonic, reduced to one octave:

* ``equal``: twelve-tone equal temperament, each semitone a factor of 2 ** (1/12).
* ``just``: five-limit just intonation, with the ratios 1, 16/15, 9/8, 6/5, 5/4, 4/3, 45/32, 3/2, 8/5, 5/3, 9/5, 15/8.
* ``meantone``: quarter-comma meantone. Pure fifths are replaced by fifths of 5 ** (1/4). The notes are the chain of
  fifths from three fifths below the tonic to eight above, each reduced to one octave above the tonic.

In every system the tonic sits at its equal-tempered frequency, with A4 (MIDI note 69) at 440 Hz. A per-note offset in
cents, keyed by MIDI note number, is added to the frequency of that note in any system.

The module uses the standard library only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Mapping

A4_MIDI = 69
A4_HZ = 440.0

EQUAL = "equal"
JUST = "just"
MEANTONE = "meantone"
SYSTEMS = (EQUAL, JUST, MEANTONE)

# Ratios of the twelve pitch classes above the tonic, in semitone order, for five-limit just intonation.
JUST_RATIOS = (
    Fraction(1, 1),
    Fraction(16, 15),
    Fraction(9, 8),
    Fraction(6, 5),
    Fraction(5, 4),
    Fraction(4, 3),
    Fraction(45, 32),
    Fraction(3, 2),
    Fraction(8, 5),
    Fraction(5, 3),
    Fraction(9, 5),
    Fraction(15, 8),
)

# The chain of fifths for quarter-comma meantone runs from this fifth index to the last one; index 0 is the tonic.
MEANTONE_FIFTHS_BELOW = 3
MEANTONE_FIFTHS_ABOVE = 8
FIFTH_SEMITONES = 7  # a fifth is seven semitones
OCTAVE_CENTS = 1200.0


def _reduce_to_octave(ratio: float) -> float:
    """Scale a positive ratio by powers of two into the range [1, 2)."""
    while ratio >= 2.0:
        ratio /= 2.0
    while ratio < 1.0:
        ratio *= 2.0
    return ratio


def _meantone_ratios() -> tuple[float, ...]:
    """Octave-reduced ratio of each pitch class above the tonic, for quarter-comma meantone."""
    by_class: dict[int, float] = {}
    for index in range(-MEANTONE_FIFTHS_BELOW, MEANTONE_FIFTHS_ABOVE + 1):
        pitch_class = (FIFTH_SEMITONES * index) % 12
        by_class[pitch_class] = _reduce_to_octave(5.0 ** (index / 4.0))
    if len(by_class) != 12:
        raise AssertionError("the meantone fifth chain must reach all twelve pitch classes")
    return tuple(by_class[pitch_class] for pitch_class in range(12))


_RATIOS = {
    EQUAL: tuple(2.0 ** (k / 12.0) for k in range(12)),
    JUST: tuple(float(r) for r in JUST_RATIOS),
    MEANTONE: _meantone_ratios(),
}


def ratios(system: str) -> tuple[float, ...]:
    """The twelve ratios above the tonic, in semitone order, for ``system``."""
    if system not in _RATIOS:
        raise ValueError(f"unknown tuning system {system!r}: choose one of {', '.join(SYSTEMS)}")
    return _RATIOS[system]


def _check_midi(value: int, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 127:
        raise ValueError(f"{what} must be a MIDI note number from 0 to 127, not {value!r}")
    return value


def tonic_frequency(tonic: int) -> float:
    """The equal-tempered frequency of ``tonic``, a MIDI note number, with A4 = 440 Hz."""
    _check_midi(tonic, "tonic")
    return A4_HZ * 2.0 ** ((tonic - A4_MIDI) / 12.0)


def note_frequency(note: int, tonic: int, system: str = EQUAL, cents: float = 0.0) -> float:
    """The frequency in Hz of MIDI ``note`` in ``system``, relative to ``tonic``.

    ``cents`` is added to the frequency: it is a per-note offset, so 100.0 raises the note by one equal-tempered
    semitone's worth of cents without changing the system.
    """
    _check_midi(note, "note")
    _check_midi(tonic, "tonic")
    table = ratios(system)
    if isinstance(cents, bool) or not isinstance(cents, (int, float)) or not math.isfinite(cents):
        raise ValueError(f"cents must be a finite number, not {cents!r}")
    steps = note - tonic
    pitch_class = steps % 12
    octaves = (steps - pitch_class) // 12
    base = tonic_frequency(tonic) * 2.0 ** octaves * table[pitch_class]
    return base * 2.0 ** (cents / OCTAVE_CENTS)


@dataclass(frozen=True)
class Tuning:
    """A configured tonic and tuning system, with optional per-note cents offsets.

    ``offsets`` maps a MIDI note number to a cents offset. Notes without an entry are untouched.
    """

    system: str = EQUAL
    tonic: int = 60
    offsets: Mapping[int, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        ratios(self.system)  # raises for an unknown system
        _check_midi(self.tonic, "tonic")
        for note, cents in self.offsets.items():
            _check_midi(note, "offset note")
            if isinstance(cents, bool) or not isinstance(cents, (int, float)) or not math.isfinite(cents):
                raise ValueError(f"cents offset for note {note} must be a finite number, not {cents!r}")

    def frequency(self, note: int) -> float:
        """The frequency in Hz of MIDI ``note`` under this tuning, including its cents offset."""
        return note_frequency(note, self.tonic, self.system, float(self.offsets.get(note, 0.0)))

    def frequencies(self, notes) -> dict[int, float]:
        """The frequency in Hz of each MIDI note in ``notes``, keyed by note number."""
        return {note: self.frequency(note) for note in notes}


__all__ = [
    "A4_HZ", "A4_MIDI", "EQUAL", "JUST", "JUST_RATIOS", "MEANTONE", "SYSTEMS", "Tuning",
    "note_frequency", "ratios", "tonic_frequency",
]
