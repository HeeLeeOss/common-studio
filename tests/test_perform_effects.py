"""Swing, groove and accent, and the melody exemption, on a fixture arrangement authored for these tests."""

from fractions import Fraction

import pytest

from common_studio import Arrangement, BeatGrid, Note, Part, ir_hash
from common_studio.perform import PerformanceConfig, perform

HALF = Fraction(1, 2)


def eighths(name, pitch, velocity=80):
    """Two bars of even eighth notes, all written at the same velocity."""
    return Part(name, tuple(Note(i * HALF, pitch, HALF, velocity) for i in range(16)))


def fixture():
    parts = (eighths("tune", 72), eighths("keys", 55), eighths("low", 40))
    return Arrangement("fixture-groove", "plain", parts, BeatGrid(4, 2))


def played(score=None, **settings):
    """{part name: [(onset, pitch, velocity)]} for a performance of the fixture."""
    config = PerformanceConfig.from_dict({"melody": "tune", "tempo": 100, "tonic": 60, "seed": 3, **settings})
    performance = perform(score or fixture(), config)
    return {p.name: sorted((n.beat, n.pitch, n.velocity) for n in p.notes) for p in performance.parts}


ALL = {"swing": 0.5, "groove": 0.5, "accent": 0.5}


def test_with_every_amount_at_zero_the_notes_are_as_written():
    written = {p.name: sorted((n.beat, n.pitch, n.velocity) for n in p.notes) for p in fixture().parts}
    assert played() == written
    assert played(melody_exempt=False) == written


@pytest.mark.parametrize("effect", ["swing", "groove", "accent"])
def test_each_effect_changes_the_other_parts_and_leaves_the_melody_alone(effect):
    plain, shaped = played(), played(**{effect: 0.5})
    assert shaped["tune"] == plain["tune"]
    assert shaped["keys"] != plain["keys"]
    assert shaped["low"] != plain["low"]


@pytest.mark.parametrize("effect", ["swing", "groove", "accent"])
def test_each_effect_reaches_the_melody_when_the_exemption_is_off(effect):
    plain, shaped = played(), played(melody_exempt=False, **{effect: 0.5})
    assert shaped["tune"] != plain["tune"]


def test_onsets_and_velocities_with_the_exemption_on_and_off():
    plain = played()
    exempt = played(**ALL)
    everyone = played(melody_exempt=False, **ALL)
    assert exempt["tune"] == plain["tune"]
    assert [n[0] for n in everyone["tune"]] != [n[0] for n in plain["tune"]]
    assert [n[2] for n in everyone["tune"]] != [n[2] for n in plain["tune"]]
    for name in ("keys", "low"):
        assert exempt[name] == everyone[name]
        assert exempt[name] != plain[name]


def test_swing_delays_the_off_beat_eighths_and_keeps_the_beats():
    onsets = [n[0] for n in played(swing=0.5)["keys"]]
    for beat in range(8):
        assert onsets[2 * beat] == beat
        assert beat + HALF < onsets[2 * beat + 1] < beat + 1


def test_swing_does_not_change_velocities():
    assert [n[2] for n in played(swing=0.5)["keys"]] == [80] * 16


def test_accent_makes_the_downbeat_of_each_bar_louder_than_the_off_beats():
    velocities = [n[2] for n in played(accent=0.5)["keys"]]
    for downbeat in (0, 8):
        assert all(velocities[downbeat] > velocities[i] for i in range(1, 16, 2))


@pytest.mark.parametrize("velocity", [1, 127])
def test_full_effects_keep_onsets_and_velocities_in_range(velocity):
    score = Arrangement("fixture-edge", "plain", (eighths("tune", 72, velocity), eighths("keys", 55, velocity)))
    for notes in played(score, melody_exempt=False, swing=1, groove=1, accent=1).values():
        assert len(notes) == 16
        for onset, _, played_velocity in notes:
            assert onset >= 0
            assert 1 <= played_velocity <= 127


def test_the_same_configuration_and_seed_give_the_same_notes_and_the_same_score_hash():
    score = fixture()
    before = ir_hash(score)
    assert played(score, **ALL) == played(score, **ALL)
    assert ir_hash(score) == before
