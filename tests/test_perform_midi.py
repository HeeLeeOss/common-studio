"""The Standard MIDI File writer, read back with the project's own MIDI parser.

``write_midi(performance, path)`` from ``common_studio.perform`` writes the file.
"""

from fractions import Fraction

import pytest

from common_studio import Arrangement, BeatGrid, Note, Part
from common_studio.ingest.midi import parse_midi
from common_studio.perform import PerformanceConfig, perform, write_midi


def fixture():
    third, half = Fraction(1, 3), Fraction(1, 2)
    tune = Part("tune", (
        Note(0, 72, 1, 101),
        Note(1, 73, third, 1),
        Note(1 + third, 74, third, 127),
        Note(1 + 2 * third, 76, third, 64),
        Note(Fraction(15, 7), 77, Fraction(3, 2), 90),
        Note(200, 79, 4, 55),
    ))
    keys = Part("keys", tuple(Note(i * half, 48 + i % 3, half, 70 + i) for i in range(16)))
    return Arrangement("fixture-midi", "plain", (tune, keys), BeatGrid(4, 4))


def performed(tempo, **settings):
    config = PerformanceConfig.from_dict({"melody": "tune", "tempo": tempo, "tonic": 60, "seed": 1, **settings})
    return perform(fixture(), config)


@pytest.mark.parametrize("settings", [{}, {"swing": 0.7, "groove": 0.6, "accent": 0.5, "melody_exempt": False}])
def test_the_parser_reads_back_pitches_velocities_onsets_and_durations(tmp_path, settings):
    performance = performed(96, **settings)
    path = tmp_path / "take.mid"
    write_midi(performance, path)
    data = path.read_bytes()
    tick = Fraction(1, int.from_bytes(data[12:14], "big"))  # beats per tick: a beat is a quarter note in 4/4

    def ordered(parts):
        return sorted((n.pitch, n.beat, n.velocity, n.duration) for p in parts for n in p.notes)

    expected = ordered(performance.parts)
    found = ordered(parse_midi(data).arrangement.parts)
    assert [(p, v) for p, _, v, _ in found] == [(p, v) for p, _, v, _ in expected]
    for (_, onset, _, duration), (_, want_onset, _, want_duration) in zip(found, expected):
        assert abs(onset - Fraction(want_onset)) <= tick
        assert abs(duration - Fraction(want_duration)) <= tick


@pytest.mark.parametrize("tempo", [60, 96, 143])
def test_the_file_carries_the_configured_tempo(tmp_path, tempo):
    path = tmp_path / "take.mid"
    write_midi(performed(tempo), path)
    data = path.read_bytes()
    at = data.index(b"\xff\x51\x03") + 3  # the set-tempo event: microseconds per quarter note
    assert abs(int.from_bytes(data[at:at + 3], "big") - 60_000_000 / tempo) <= 1
