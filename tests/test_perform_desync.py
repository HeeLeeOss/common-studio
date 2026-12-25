"""AC-17, ensemble desync: each player a little early or late, seeded and bounded.

Interface these tests expect from ``common_studio.perform.desync``:

* The parameter is ``effects["desync"]["spread_ms"]``: the most, in milliseconds at the configured tempo, that a note
  may start early or late, from 0 (no desync, the neutral setting) to ``MAX_DESYNC_MS``. Anything else, and any other
  parameter name, is refused with ``ValueError``. The module documentation names the parameter and the constant.
* Which way and how far depends on the seed, and differs from part to part. Notes that one part starts together stay
  together.
* A note never ends later than it did, so nothing is carried over a bar line into what follows.
* The melody part is left alone while it is exempt. Pitches and velocities are not changed.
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
from common_studio.perform.desync import MAX_DESYNC_MS

SRC = Path(__file__).resolve().parents[1] / "src"
TOLERANCE = Fraction(1, 10**9)
SEEDS = range(8)


def fixture():
    """A melody and two other parts that all start a note on every beat; the keys play two-note chords."""
    tune = tuple(Note(i, 72, 1, 80) for i in range(32))
    keys = tuple(Note(i, pitch, 1, 70) for i in range(32) for pitch in (60, 64))
    bass = tuple(Note(i, 48, 1, 72) for i in range(32))
    return Arrangement("fixture-desync", "plain",
                       (Part("melody", tune), Part("keys", keys), Part("bass", bass)), BeatGrid(4, 4))


def config(spread=None, seed=3, tempo=96, **settings):
    if spread is not None:
        settings["effects"] = {"desync": {"spread_ms": spread}}
    return PerformanceConfig.from_dict({"melody": "melody", "tempo": tempo, "tonic": 60, "seed": seed, **settings})


def notes(performance, name):
    return sorted((n.written, n.pitch, n.beat, n.duration, n.velocity) for p in performance.parts
                  if p.name == name for n in p.notes)


def offsets(performance, name):
    return [beat - written for written, _, beat, _, _ in notes(performance, name)]


def test_the_maximum_is_a_named_constant_and_is_documented():
    module = importlib.import_module("common_studio.perform.desync")
    assert 5 <= MAX_DESYNC_MS <= 100
    assert "MAX_DESYNC_MS" in module.__doc__
    assert "spread_ms" in module.__doc__


@pytest.mark.parametrize("tempo", [60, 180])
@pytest.mark.parametrize("share", [0.25, 1])
def test_no_note_starts_further_from_its_place_than_the_spread_or_ends_later(tempo, share):
    spread = float(MAX_DESYNC_MS) * share
    limit = Fraction(spread) * tempo / 60_000 + TOLERANCE  # beats
    for seed in SEEDS:
        performance = perform(fixture(), config(spread, seed, tempo))
        for name in ("keys", "bass"):
            assert any(offsets(performance, name))
            assert max(map(abs, offsets(performance, name))) <= limit
            for written, _, beat, duration, _ in notes(performance, name):
                assert beat >= 0 and duration > 0
                assert beat + duration <= written + 1 + TOLERANCE
                assert beat + duration >= written + 1 - limit


def test_some_notes_come_early_and_some_late():
    found = [value for seed in SEEDS for value in offsets(perform(fixture(), config(float(MAX_DESYNC_MS), seed)), "bass")]
    assert min(found) < 0 < max(found)


def test_parts_drift_apart_and_the_notes_of_a_chord_stay_together():
    performance = perform(fixture(), config(float(MAX_DESYNC_MS)))
    keys = notes(performance, "keys")
    for low, high in zip(keys[::2], keys[1::2]):
        assert low[0] == high[0] and low[2] == high[2]
    assert offsets(performance, "keys")[::2] != offsets(performance, "bass")


def test_the_melody_is_left_alone_only_while_it_is_exempt():
    spread = float(MAX_DESYNC_MS)
    assert notes(perform(fixture(), config(spread)), "melody") == notes(perform(fixture(), config()), "melody")
    assert any(offsets(perform(fixture(), config(spread, melody_exempt=False)), "melody"))


def test_only_timing_changes():
    plain, loose = perform(fixture(), config()), perform(fixture(), config(float(MAX_DESYNC_MS)))
    for name in ("melody", "keys", "bass"):
        assert [(n[0], n[1], n[4]) for n in notes(loose, name)] == [(n[0], n[1], n[4]) for n in notes(plain, name)]


def test_the_same_seed_gives_the_same_timing():
    spread = float(MAX_DESYNC_MS)
    first = perform(fixture(), config(spread))
    assert any(offsets(first, "keys"))
    assert perform(fixture(), config(spread)) == first


def test_the_same_seed_gives_the_same_timing_in_separate_processes():
    code = (
        "import json, sys\n"
        "from common_studio import from_ir\n"
        "from common_studio.perform import PerformanceConfig, midi_bytes, perform\n"
        "config = PerformanceConfig.from_dict(json.loads(sys.argv[2]))\n"
        "sys.stdout.write(midi_bytes(perform(from_ir(sys.argv[1]), config)).hex())\n"
    )
    arguments = [json.dumps(to_ir(fixture())), config(float(MAX_DESYNC_MS)).canonical_json()]
    outputs = set()
    for hash_seed in ("1", "2"):
        env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONHASHSEED": hash_seed}
        run = subprocess.run(
            [sys.executable, "-c", code, *arguments], env=env, capture_output=True, text=True, check=True
        )
        outputs.add(run.stdout)
    assert len(outputs) == 1


def test_a_different_seed_gives_different_timing():
    found = {tuple(offsets(perform(fixture(), config(float(MAX_DESYNC_MS), seed)), "keys")) for seed in SEEDS}
    assert len(found) > 1


def test_the_neutral_setting_changes_nothing():
    assert perform(fixture(), config(0)) == perform(fixture(), config())


def test_both_effects_at_neutral_together_change_nothing():
    neutral = {"rubato": {"sway": 0}, "desync": {"spread_ms": 0}}
    assert perform(fixture(), config(effects=neutral)) == perform(fixture(), config())


def test_the_score_and_its_hash_are_untouched():
    score = fixture()
    ir_before, hash_before = to_ir(score), ir_hash(score)
    assert any(offsets(perform(score, config(float(MAX_DESYNC_MS))), "keys"))
    assert to_ir(score) == ir_before
    assert ir_hash(score) == hash_before
    assert score == fixture()


@pytest.mark.parametrize(
    "parameters",
    [{"spread_ms": float(MAX_DESYNC_MS) + 0.001}, {"spread_ms": 10**30}, {"spread_ms": -0.001}, {"spread_ms": True},
     {"spread_ms": "0"}, {"spread_ms": None}, {"spread_ms": 0, "spread": 0}],
)
def test_an_over_limit_or_wrong_parameter_is_refused(parameters):
    perform(fixture(), config(float(MAX_DESYNC_MS)))  # the maximum itself is accepted
    with pytest.raises(ValueError):
        perform(fixture(), config(effects={"desync": parameters}))
