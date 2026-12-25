"""AC-17, rubato: a seeded tempo curve that the whole ensemble follows, bounded and leaving the bar lines alone.

Interface these tests expect from ``common_studio.perform.rubato``:

* The parameter is ``effects["rubato"]["sway"]``: the furthest, in beats, that the curve may move any moment from where
  it was, from 0 (no rubato, the neutral setting) to ``MAX_RUBATO_SWAY``, itself at most half a beat. Its float value
  is accepted. Anything else, and any other parameter name, is refused with ``ValueError``. The module documentation
  names the parameter and the constant.
* One curve moves every part, the melody included whatever ``melody_exempt`` says, so notes that started or touched
  together still do. It never runs backwards, and bar lines do not move.
* The curve depends on the seed.
"""

import importlib
import json
import os
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

from common_studio import Arrangement, BeatGrid, Note, Part, ir_hash, to_ir
from common_studio.perform import PerformanceConfig, perform
from common_studio.perform.rubato import MAX_RUBATO_SWAY

SRC = Path(__file__).resolve().parents[1] / "src"
TOLERANCE = Fraction(1, 10**9)
SEEDS = range(8)
BARS = 8
HALF = Fraction(1, 2)


def fixture(per_bar=4):
    """Every part plays unbroken eighth notes, so each note ends where the next begins."""
    parts = tuple(
        Part(name, tuple(Note(i * HALF, pitch, HALF, 80) for i in range(BARS * per_bar * 2)))
        for name, pitch in (("melody", 72), ("keys", 60), ("bass", 48))
    )
    return Arrangement("fixture-rubato", "plain", parts, BeatGrid(per_bar, 2))


def config(sway=None, seed=3, **settings):
    if sway is not None:
        settings["effects"] = {"rubato": {"sway": sway}}
    return PerformanceConfig.from_dict({"melody": "melody", "tempo": 96, "tonic": 60, "seed": seed, **settings})


def timing(performance):
    return {p.name: sorted((n.written, n.beat, n.duration) for n in p.notes) for p in performance.parts}


def moved(performance):
    """How far each note of one part starts from where it was written."""
    return [beat - written for written, beat, _ in timing(performance)["keys"]]


def test_the_maximum_is_a_named_constant_and_is_documented():
    module = importlib.import_module("common_studio.perform.rubato")
    assert 0 < MAX_RUBATO_SWAY <= HALF
    assert "MAX_RUBATO_SWAY" in module.__doc__
    assert "sway" in module.__doc__


@pytest.mark.parametrize("share", [0.25, 1])
@pytest.mark.parametrize("per_bar", [3, 4])
def test_no_moment_moves_further_than_the_sway(share, per_bar):
    sway = float(MAX_RUBATO_SWAY) * share
    for seed in SEEDS:
        offsets = moved(perform(fixture(per_bar), config(sway, seed)))
        assert any(offsets)
        assert max(map(abs, offsets)) <= Fraction(sway) + TOLERANCE


@pytest.mark.parametrize("per_bar", [1, 3, 4])
def test_the_curve_is_the_same_for_every_part_and_never_runs_backwards_or_moves_a_bar_line(per_bar):
    for seed in SEEDS:
        performance = perform(fixture(per_bar), config(float(MAX_RUBATO_SWAY), seed))
        parts = timing(performance)
        assert parts["melody"] == parts["keys"] == parts["bass"]
        notes = parts["keys"]
        for written, beat, duration in notes:
            assert duration > 0
            if written % per_bar == 0:
                assert beat == written
        for (_, start, length), (_, following, _) in zip(notes, notes[1:]):
            assert abs(start + length - following) <= TOLERANCE
        end_written, end_beat, end_length = notes[-1]
        assert abs(end_beat + end_length - BARS * per_bar) <= TOLERANCE


def test_the_melody_follows_the_curve_although_it_is_exempt_from_other_effects():
    performance = perform(fixture(), config(float(MAX_RUBATO_SWAY), melody_exempt=True))
    assert timing(performance)["melody"] != timing(perform(fixture(), config()))["melody"]


def test_only_timing_changes():
    plain = perform(fixture(), config())
    swayed = perform(fixture(), config(float(MAX_RUBATO_SWAY)))
    for before, after in zip(plain.parts, swayed.parts):
        assert sorted((n.written, n.pitch, n.velocity) for n in after.notes) == sorted(
            (n.written, n.pitch, n.velocity) for n in before.notes)
    assert swayed.tempo == plain.tempo


def test_the_same_seed_gives_the_same_curve():
    sway = float(MAX_RUBATO_SWAY)
    first = perform(fixture(), config(sway))
    assert any(moved(first))
    assert perform(fixture(), config(sway)) == first


def test_the_same_seed_gives_the_same_curve_in_separate_processes():
    code = (
        "import json, sys\n"
        "from common_studio import from_ir\n"
        "from common_studio.perform import PerformanceConfig, midi_bytes, perform\n"
        "config = PerformanceConfig.from_dict(json.loads(sys.argv[2]))\n"
        "sys.stdout.write(midi_bytes(perform(from_ir(sys.argv[1]), config)).hex())\n"
    )
    arguments = [json.dumps(to_ir(fixture())), config(float(MAX_RUBATO_SWAY)).canonical_json()]
    outputs = set()
    for hash_seed in ("1", "2"):
        env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONHASHSEED": hash_seed}
        run = subprocess.run(
            [sys.executable, "-c", code, *arguments], env=env, capture_output=True, text=True, check=True
        )
        outputs.add(run.stdout)
    assert len(outputs) == 1


def test_a_different_seed_gives_a_different_curve():
    curves = {tuple(moved(perform(fixture(), config(float(MAX_RUBATO_SWAY), seed)))) for seed in SEEDS}
    assert len(curves) > 1


def test_the_neutral_setting_changes_nothing():
    assert perform(fixture(), config(0)) == perform(fixture(), config())


def test_the_score_and_its_hash_are_untouched():
    score = fixture()
    ir_before, hash_before = to_ir(score), ir_hash(score)
    assert any(moved(perform(score, config(float(MAX_RUBATO_SWAY)))))
    assert to_ir(score) == ir_before
    assert ir_hash(score) == hash_before
    assert score == fixture()


@pytest.mark.parametrize(
    "parameters",
    [{"sway": float(MAX_RUBATO_SWAY) + 0.001}, {"sway": 10**30}, {"sway": -0.001}, {"sway": True}, {"sway": "0"},
     {"sway": None}, {"sway": 0, "swya": 0}, {"depth": 1}],
)
def test_an_over_limit_or_wrong_parameter_is_refused(parameters):
    perform(fixture(), config(float(MAX_RUBATO_SWAY)))  # the maximum itself is accepted
    with pytest.raises(ValueError):
        perform(fixture(), config(effects={"rubato": parameters}))
