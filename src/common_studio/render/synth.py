"""The built-in synthesiser: pure standard-library Python, no other program and no recorded sample.

``synthesise(performance, tuning, out_dir)`` writes one mono 48 kHz, 24-bit PCM WAV stem for each part.

**Sound.** Every part uses one plain voice: the first ``len(HARMONICS)`` harmonics of the note's frequency, leaving out
any at or above half the sample rate so that nothing folds back as a false tone. There is no detune, vibrato or noise,
so a note sounds exactly at ``tuning.frequency(pitch)``. It rises over ``ATTACK`` samples, falls to ``SUSTAIN`` of its
peak over ``DECAY`` samples, holds, and dies away over ``RELEASE`` samples after the note ends. Voices and kits named
by the score do not change the sound.

**Time.** Sample 0 is beat 0 and a beat lasts ``60 / performance.tempo`` seconds. All stems have the same length: the end
of the last note of the performance, plus ``RELEASE``.

**Level.** A note at velocity 127 peaks at ``NOTE_PEAK`` of full scale. Where the notes of one part that sound together
could add up past full scale, every stem is turned down by the same factor, so their balance is kept. The factor is
worked out from the notes before any sound is made.

**Repeatability.** The same performance and tuning give the same bytes in the same environment, which the result records.
Another platform may round the last bit of a sample differently.

Stems are named ``NN-part.wav`` after their place and a cleaned form of the part's name. They appear in ``out_dir`` only
once all of them are written.
"""

from __future__ import annotations

import math
import os
import re
import tempfile
from array import array
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
from typing import Union

from ..audio import SAMPLE_RATE
from ..environment import EnvironmentRecord, environment_record
from ..perform.model import Performance, PerformedPart
from ..tuning import Tuning
from .wav import write_wav

HARMONICS = (1.0, 0.4, 0.2, 0.1)  # relative amplitude of harmonic 1, 2, 3, 4
NOTE_PEAK = 0.2  # of full scale, at velocity 127
ATTACK = 240  # samples: 5 ms
DECAY = 4800  # samples: 100 ms
SUSTAIN = 0.7  # of the peak
RELEASE = 2400  # samples: 50 ms
MAX_RENDER_SECONDS = 3600  # an hour; a longer performance is taken to be a mistake

_CEILING = 0.99
_TABLE = 4096  # entries in one cycle; read with linear interpolation


@dataclass(frozen=True)
class Synthesis:
    """The stem written for each part, by part name, and the environment that rendered them."""

    stems: dict[str, Path]
    environment: EnvironmentRecord


@dataclass(frozen=True)
class _Tone:
    start: int  # sample
    length: int  # samples the note is held
    frequency: float
    amplitude: float


@lru_cache(maxsize=None)
def _wavetable(harmonics: int) -> tuple[list[float], list[float]]:
    """One cycle of the voice and the step from each entry to the next. No value is further from 0 than 1."""
    weights = HARMONICS[:harmonics]
    scale = 1.0 / sum(weights)
    cycle = [
        scale * sum(weight * math.sin(2 * math.pi * number * i / _TABLE) for number, weight in enumerate(weights, 1))
        for i in range(_TABLE)
    ]
    return cycle, [cycle[(i + 1) % _TABLE] - cycle[i] for i in range(_TABLE)]


def _envelope(at: int) -> float:
    """The level ``at`` samples into a held note."""
    if at < ATTACK:
        return at / ATTACK
    if at < ATTACK + DECAY:
        return 1.0 - (1.0 - SUSTAIN) * (at - ATTACK) / DECAY
    return SUSTAIN


def _add(buffer: array, tone: _Tone) -> None:
    """Mix one note into a stem."""
    below_nyquist = math.ceil(SAMPLE_RATE / 2 / tone.frequency) - 1
    cycle, rise = _wavetable(min(len(HARMONICS), below_nyquist))
    step = tone.frequency * _TABLE / SAMPLE_RATE
    amplitude, start = tone.amplitude, tone.start

    def mix(first: int, last: int, level) -> None:
        for at in range(first, last):
            phase = at * step % _TABLE
            index = int(phase)
            buffer[start + at] += level(at) * (cycle[index] + (phase - index) * rise[index])

    moving = min(tone.length, ATTACK + DECAY)
    mix(0, moving, lambda at: amplitude * _envelope(at))
    held = amplitude * SUSTAIN
    for at in range(moving, tone.length):  # most of a long note, so without a call for the level
        phase = at * step % _TABLE
        index = int(phase)
        buffer[start + at] += held * (cycle[index] + (phase - index) * rise[index])
    final = amplitude * _envelope(tone.length)  # a short note dies away from wherever it had got to
    mix(tone.length, tone.length + RELEASE, lambda at: final * (1.0 - (at - tone.length) / RELEASE))


def _tones(part: PerformedPart, tempo: Fraction, tuning: Tuning) -> list[_Tone]:
    per_beat = 60 * SAMPLE_RATE / tempo
    tones = []
    for note in part.notes:
        if not (note.beat >= 0 and note.duration > 0 and 1 <= note.velocity <= 127):
            raise ValueError(f"part {part.name!r} holds a note that cannot be played: {note}")
        start = round(Fraction(note.beat) * per_beat)
        length = max(round((Fraction(note.beat) + Fraction(note.duration)) * per_beat) - start, 1)
        frequency = tuning.frequency(note.pitch)
        if not 0 < frequency < SAMPLE_RATE / 2:
            raise ValueError(f"part {part.name!r}: {frequency} Hz cannot be played at {SAMPLE_RATE} samples a second")
        if start + length > MAX_RENDER_SECONDS * SAMPLE_RATE:
            raise ValueError(f"part {part.name!r} runs past {MAX_RENDER_SECONDS} seconds")
        tones.append(_Tone(start, length, frequency, NOTE_PEAK * note.velocity / 127))
    return tones


def _highest_sum(tones: list[_Tone]) -> float:
    """The most that the amplitudes of notes sounding at one time add up to."""
    changes = sorted(
        [(t.start, t.amplitude) for t in tones] + [(t.start + t.length + RELEASE, -t.amplitude) for t in tones]
    )  # at one sample, the notes that stop are taken off before those that start are added
    highest = total = 0.0
    for _, change in changes:
        total += change
        highest = max(highest, total)
    return highest


def _file_name(number: int, part: str) -> str:
    return f"{number:02d}-{re.sub(r'[^A-Za-z0-9_-]+', '-', part).strip('-')[:40] or 'part'}.wav"


def synthesise(performance: Performance, tuning: Tuning, out_dir: Union[str, os.PathLike]) -> Synthesis:
    """Render each part of ``performance`` to its own stem in ``out_dir``.

    Raises ``ValueError``, before anything is written, for a tempo, note or part name that cannot be rendered.
    """
    names = [part.name for part in performance.parts]
    if len(set(names)) != len(names):
        raise ValueError("two parts have one name, so their stems cannot be told apart")
    if not (performance.tempo > 0 and math.isfinite(performance.tempo)):
        raise ValueError(f"the tempo must be a positive number, not {performance.tempo!r}")
    tempo = Fraction(performance.tempo)
    parts = [_tones(part, tempo, tuning) for part in performance.parts]

    length = max((t.start + t.length for tones in parts for t in tones), default=0) + RELEASE
    loudest = max(map(_highest_sum, parts), default=0.0)
    gain = _CEILING / loudest if loudest > _CEILING else 1.0

    folder = Path(out_dir)
    folder.mkdir(parents=True, exist_ok=True)
    stems = {name: folder / _file_name(number, name) for number, name in enumerate(names, 1)}
    with tempfile.TemporaryDirectory(prefix=".stems-", dir=folder) as work:
        for name, tones in zip(names, parts):
            buffer = array("d", bytes(8 * length))  # one stem at a time
            for tone in tones:
                _add(buffer, _Tone(tone.start, tone.length, tone.frequency, tone.amplitude * gain))
            write_wav(Path(work) / stems[name].name, buffer)
        for path in stems.values():
            os.replace(Path(work) / path.name, path)
    return Synthesis(stems, environment_record())
