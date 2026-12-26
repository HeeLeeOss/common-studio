"""Rubato and desync beside the main cases: together with the other effects, at bar lines and with uneven notes."""

from fractions import Fraction

import pytest

from common_studio import Arrangement, BeatGrid, Note, Part
from common_studio.perform import PerformanceConfig, midi_bytes, perform
from common_studio.perform.desync import MAX_DESYNC_MS
from common_studio.perform.rubato import MAX_RUBATO_SWAY

BOTH = {"rubato": {"sway": float(MAX_RUBATO_SWAY)}, "desync": {"spread_ms": MAX_DESYNC_MS}}


def config(effects=BOTH, seed=1, **settings):
    base = {"melody": "melody", "tempo": 96, "tonic": 60, "seed": seed, "effects": effects}
    return PerformanceConfig.from_dict({**base, **settings})


def score(per_bar, notes):
    return Arrangement("fixture-edges", "plain", (Part("melody", ()), Part("keys", tuple(notes))), BeatGrid(per_bar, 4))


def keys(performance):
    return performance.parts[1].notes


@pytest.mark.parametrize("per_bar", [1, 3, 4])
def test_every_note_stays_in_its_bar_with_all_timing_effects_at_their_maximum(per_bar):
    notes = [Note(Fraction(i, 2), 60 + i % 3, Fraction(1, 2), 80) for i in range(48)]
    for seed in range(12):
        performed = keys(perform(score(per_bar, notes), config(seed=seed, swing=1, groove=1, tempo=1000)))
        for note in performed:
            assert note.beat // per_bar == note.written // per_bar
            assert note.duration > 0


def test_a_chord_of_uneven_lengths_starts_together_and_a_very_short_note_keeps_its_end():
    notes = [Note(1, 60, 2, 80), Note(1, 64, Fraction(1, 500), 80)]
    for seed in range(20):
        long, short = sorted(keys(perform(score(4, notes), config(seed=seed, tempo=1000, effects={
            "desync": {"spread_ms": MAX_DESYNC_MS}}))), key=lambda n: n.pitch)
        assert long.beat == short.beat
        assert short.beat + short.duration <= 1 + Fraction(1, 500)


def test_repeated_notes_of_one_pitch_do_not_come_to_overlap():
    notes = [Note(Fraction(i, 2), 60, Fraction(1, 2), 80) for i in range(64)]
    for seed in range(8):
        performed = sorted(keys(perform(score(4, notes), config(seed=seed))), key=lambda n: n.beat)
        for first, second in zip(performed, performed[1:]):
            assert first.beat + first.duration <= second.beat
    # the conductor track and one for the keys (the empty melody has none): no overlap forced a second one
    assert midi_bytes(perform(score(4, notes), config())).count(b"MTrk") == 2


def test_a_bar_of_one_beat_sways_less_but_still_sways():
    notes = [Note(Fraction(i, 2), 60, Fraction(1, 2), 80) for i in range(16)]
    performed = keys(perform(score(1, notes), config({"rubato": {"sway": float(MAX_RUBATO_SWAY)}})))
    offsets = [abs(n.beat - n.written) for n in performed]
    assert 0 < max(offsets) <= MAX_RUBATO_SWAY / 2
