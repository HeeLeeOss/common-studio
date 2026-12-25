"""Player traits beside the main cases: repeated notes, chords and rolled chords."""

from fractions import Fraction

import pytest

from common_studio import Arrangement, BeatGrid, Note, Part
from common_studio.perform import PerformanceConfig, Performance, PerformedNote, PerformedPart, perform
from common_studio.perform.traits import MAX_UNSTEADINESS, traits


def config(given, seed=3):
    return PerformanceConfig.from_dict(
        {"melody": "melody", "tempo": 96, "tonic": 60, "seed": seed, "effects": {"traits": {"keys": given}}})


def score(notes):
    return Arrangement("fixture-edges", "plain", (Part("melody", ()), Part("keys", tuple(notes))), BeatGrid(4, 4))


@pytest.mark.parametrize("given", [{"legato": 1}, {"steadiness": 0}, {"legato": 1, "steadiness": 0, "push": 1}])
def test_repeated_notes_of_one_pitch_do_not_come_to_overlap(given):
    repeated = score(Note(Fraction(i, 2), 60, Fraction(1, 2), 80) for i in range(64))
    for seed in range(8):
        played = sorted(perform(repeated, config(given, seed)).parts[1].notes, key=lambda n: n.beat)
        for first, second in zip(played, played[1:]):
            assert first.beat + first.duration <= second.beat


def test_notes_written_together_move_together():
    chords = score(Note(i, pitch, 1, 80) for i in range(16) for pitch in (60, 64, 67))
    played = perform(chords, config({"steadiness": 0})).parts[1].notes
    starts = {}
    for note in played:
        starts.setdefault(note.written, set()).add(note.beat)
    assert all(len(found) == 1 for found in starts.values())
    assert any(beat != written for written, found in starts.items() for beat in found)


def test_a_rolled_chord_keeps_its_shape():
    rolled = tuple(PerformedNote(4 + Fraction(i, 8), 60 + i, 1, 80, Fraction(4)) for i in range(3))
    performance = Performance(96, (PerformedPart("melody"), PerformedPart("keys", rolled)))
    for seed in range(8):
        played = traits(performance, config({"steadiness": 0}, seed)).parts[1].notes
        shifts = {after.beat - before.beat for before, after in zip(rolled, played)}
        assert len(shifts) == 1 and abs(shifts.pop()) <= MAX_UNSTEADINESS
