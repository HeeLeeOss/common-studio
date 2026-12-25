"""Chord roll: the notes of a chord start one after another, from the lowest up, within a bounded spread.

Interface these tests expect from ``common_studio.perform.chord_roll``:

* The parameter is ``effects["chord_roll"]["spread"]``: how many beats after the chord's lowest note its highest note
  starts, from 0 (no roll, the neutral setting) to ``MAX_ROLL_SPREAD`` beats, itself at most 1 beat. Its float value
  is accepted. Anything else, and any other parameter name, is refused with ``ValueError``. The module documentation
  names the parameter and the constant.
* A chord is two or more notes of one part that start together. The lowest stays put, each higher note starts later
  than the one below it, and every note ends where it did. Single notes are not moved.
* The roll uses no randomness, so the seed makes no difference to it.

The fixture is authored for these tests.
"""

import importlib
from fractions import Fraction

import pytest

from common_studio import Arrangement, BeatGrid, Note, Part, ir_hash, to_ir
from common_studio.perform import PerformanceConfig, perform
from common_studio.perform.chord_roll import MAX_ROLL_SPREAD

TOLERANCE = Fraction(1, 10**9)  # a spread given as a float need not be the exact fraction
CHORDS = ((67, 60, 64), (65, 69, 60, 72), (59, 67), (64, 60, 67))  # deliberately not in pitch order


def fixture():
    keys = tuple(Note(i * 2, p, 2, 70) for i, chord in enumerate(CHORDS) for p in chord)
    tune = tuple(Note(i, 76, 1, 80) for i in range(8))
    return Arrangement("fixture-roll", "plain", (Part("melody", tune), Part("keys", keys)), BeatGrid(4, 4))


def config(spread=None, seed=3):
    settings = {"melody": "melody", "tempo": 96, "tonic": 60, "seed": seed}
    if spread is not None:
        settings["effects"] = {"chord_roll": {"spread": spread}}
    return PerformanceConfig.from_dict(settings)


def played(performance, name):
    return sorted((n.written, n.pitch, n.beat, n.duration, n.velocity) for p in performance.parts
                  if p.name == name for n in p.notes)


def test_the_maximum_is_a_named_constant_and_is_documented():
    module = importlib.import_module("common_studio.perform.chord_roll")
    assert 0 < MAX_ROLL_SPREAD <= 1
    assert "MAX_ROLL_SPREAD" in module.__doc__
    assert "spread" in module.__doc__


@pytest.mark.parametrize("share", [0.5, 1])
def test_each_chord_rolls_upwards_within_the_spread_and_ends_where_it_did(share):
    spread = float(MAX_ROLL_SPREAD) * share
    performance = perform(fixture(), config(spread))
    notes = played(performance, "keys")
    assert len(notes) == sum(map(len, CHORDS))
    for i, chord in enumerate(CHORDS):
        start = Fraction(i * 2)
        rolled = [n for n in notes if n[0] == start]
        assert [n[1] for n in rolled] == sorted(chord)
        onsets = [n[2] for n in rolled]
        assert onsets[0] == start
        assert all(low < high for low, high in zip(onsets, onsets[1:]))
        assert abs(onsets[-1] - start - Fraction(spread)) <= TOLERANCE
        assert onsets[-1] - start <= MAX_ROLL_SPREAD + TOLERANCE
        for _, _, onset, duration, velocity in rolled:
            assert onset + duration == start + 2
            assert velocity == 70


def test_single_notes_are_not_moved():
    rolled = perform(fixture(), config(float(MAX_ROLL_SPREAD)))
    assert played(rolled, "melody") == played(perform(fixture(), config()), "melody")


def test_the_same_seed_gives_the_same_roll_and_so_does_another_seed():
    spread = float(MAX_ROLL_SPREAD)
    first = perform(fixture(), config(spread))
    assert first != perform(fixture(), config())
    assert perform(fixture(), config(spread)) == first
    assert perform(fixture(), config(spread, seed=4)) == first


def test_the_neutral_setting_changes_nothing():
    assert perform(fixture(), config(0)) == perform(fixture(), config())


def test_rolling_leaves_the_score_and_its_hash_unchanged():
    score = fixture()
    ir_before, hash_before = to_ir(score), ir_hash(score)
    perform(score, config(float(MAX_ROLL_SPREAD)))
    assert to_ir(score) == ir_before
    assert ir_hash(score) == hash_before
    assert score == fixture()


@pytest.mark.parametrize(
    "parameters",
    [{"spread": float(MAX_ROLL_SPREAD) + 0.001}, {"spread": 10**30}, {"spread": -0.001}, {"spread": True},
     {"spread": "0"}, {"spread": None}, {"spread": 0, "sprade": 0}],
)
def test_an_over_limit_or_wrong_parameter_is_refused(parameters):
    perform(fixture(), config(float(MAX_ROLL_SPREAD)))  # the maximum itself is accepted
    settings = {"melody": "melody", "tempo": 96, "tonic": 60, "effects": {"chord_roll": parameters}}
    with pytest.raises(ValueError):
        perform(fixture(), PerformanceConfig.from_dict(settings))
