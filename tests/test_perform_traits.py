"""AC-18: each player's traits change the timing, duration or velocity named for them, within a named maximum.

Interface these tests expect from ``common_studio.perform.traits``:

* Traits are given per player under ``effects``: ``{"traits": {part name: {trait: value}}}``. A part or a trait that
  is not named stays as it was. A part that is named gets its traits, the melody too, whatever ``melody_exempt`` says.
* The traits, with the range of each, its neutral value and what it changes at the end of the range:

  ==============  =======  =======  ====================================================================================
  trait           range    neutral  changes
  ==============  =======  =======  ====================================================================================
  ``push``        -1 to 1  0        timing: onsets ``value * MAX_PUSH`` beats earlier (later when negative), same length
  ``steadiness``  0 to 1   1        timing: seeded, each onset moves by up to ``(1 - value) * MAX_UNSTEADINESS`` beats
  ``flair``       0 to 1   0        velocity: seeded, each note moves up or down by up to ``value * MAX_FLAIR``
  ``legato``      0 to 1   0        duration: notes are ``value * MAX_LEGATO`` beats longer
  ``confidence``  -1 to 1  0        velocity: every note moves by ``value * MAX_CONFIDENCE``
  ==============  =======  =======  ====================================================================================

* The five ``MAX_`` names are constants of the module, and its documentation names each trait and its constant.
* A value outside its range or not a number, a trait or part that does not exist, or a part whose traits are not an
  object, is refused with ``ValueError``.
* Notes an earlier effect added (``written`` is ``None``) are played with the player's traits like any other.
"""

import importlib
import json
import os
import subprocess
import sys
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest

from common_studio import Arrangement, BeatGrid, Note, Part, ir_hash, to_ir
from common_studio.perform import PerformanceConfig, PerformedNote, perform, pipeline
from common_studio.perform.traits import MAX_CONFIDENCE, MAX_FLAIR, MAX_LEGATO, MAX_PUSH, MAX_UNSTEADINESS

SRC = Path(__file__).resolve().parents[1] / "src"
NEUTRAL = {"push": 0, "steadiness": 1, "flair": 0, "legato": 0, "confidence": 0}
EXTREME = {"push": 1, "steadiness": 0, "flair": 1, "legato": 1, "confidence": 1}
SEEDS = range(8)
COUNT = 32


def fixture(velocity=64):
    """Three players with a one-beat note every other beat, the first on beat 0."""
    parts = tuple(
        Part(name, tuple(Note(2 * i, pitch, 1, velocity) for i in range(COUNT)))
        for name, pitch in (("melody", 72), ("keys", 60), ("bass", 48))
    )
    return Arrangement("fixture-traits", "plain", parts, BeatGrid(4, 4))


def config(traits=None, seed=3, **settings):
    if traits is not None:
        settings["effects"] = {"traits": traits}
    return PerformanceConfig.from_dict({"melody": "melody", "tempo": 96, "tonic": 60, "seed": seed, **settings})


def notes(performance, name="keys"):
    return next(p for p in performance.parts if p.name == name).notes


def play(trait=None, value=None, velocity=64, seed=3):
    """The keys' notes with one trait set; with no trait, as they are without any."""
    traits = None if trait is None else {"keys": {trait: value}}
    return notes(perform(fixture(velocity), config(traits, seed)))


def onsets(performed):
    return [n.beat - n.written for n in performed]


def lengths(performed):
    return [n.duration for n in performed]


def velocities(performed):
    return [n.velocity for n in performed]


def test_the_maxima_are_named_constants_and_each_trait_is_documented():
    module = importlib.import_module("common_studio.perform.traits")
    for trait in NEUTRAL:
        assert trait in module.__doc__
    for name in ("MAX_PUSH", "MAX_UNSTEADINESS", "MAX_FLAIR", "MAX_LEGATO", "MAX_CONFIDENCE"):
        assert name in module.__doc__
    assert 0 < MAX_PUSH <= Fraction(1, 4)
    assert 0 < MAX_UNSTEADINESS <= Fraction(1, 4)
    assert 0 < MAX_LEGATO <= Fraction(1, 2)
    for steps in (MAX_FLAIR, MAX_CONFIDENCE):
        assert isinstance(steps, int) and 0 < steps <= 48


def test_push():
    plain = play()
    # positive: half the push is early by half the maximum, and behind the beat when negative
    for value in (0.5, -0.5):
        performed = play("push", value)
        assert onsets(performed)[1:] == [-Fraction(value) * MAX_PUSH] * (COUNT - 1)
        assert lengths(performed)[1:] == lengths(plain)[1:]
        assert velocities(performed) == velocities(plain)
    # neutral
    assert play("push", 0) == plain
    # extreme, both ways; the note on beat 0 cannot come any earlier
    early, late = play("push", 1), play("push", -1)
    assert onsets(early) == [0] + [-MAX_PUSH] * (COUNT - 1)
    assert onsets(late) == [MAX_PUSH] * COUNT
    assert early[0].beat == 0 and all(n.duration > 0 for n in early)


def test_steadiness():
    plain = play()
    # positive
    performed = play("steadiness", 0.5)
    assert any(onsets(performed))
    assert max(map(abs, onsets(performed))) <= MAX_UNSTEADINESS / 2
    assert velocities(performed) == velocities(plain)
    # neutral: perfectly steady
    assert play("steadiness", 1) == plain
    # extreme
    for seed in SEEDS:
        loose = play("steadiness", 0, seed=seed)
        assert MAX_UNSTEADINESS / 2 < max(map(abs, onsets(loose))) <= MAX_UNSTEADINESS
        assert all(n.beat >= 0 and n.duration > 0 for n in loose)


def test_flair():
    plain = play()
    # positive
    performed = play("flair", 0.5)
    changes = [v - 64 for v in velocities(performed)]
    assert any(changes)
    assert max(map(abs, changes)) <= MAX_FLAIR / 2 + 0.5  # velocities are whole numbers
    assert onsets(performed) == onsets(plain) and lengths(performed) == lengths(plain)
    # neutral
    assert play("flair", 0) == plain
    # extreme
    changes = [v - 64 for v in velocities(play("flair", 1))]
    assert MAX_FLAIR / 2 < max(map(abs, changes)) <= MAX_FLAIR
    assert min(changes) < 0 < max(changes)
    for edge in (1, 127):
        assert all(1 <= v <= 127 for v in velocities(play("flair", 1, velocity=edge)))


def test_legato():
    plain = play()
    # positive
    performed = play("legato", 0.5)
    assert lengths(performed) == [1 + MAX_LEGATO / 2] * COUNT
    assert onsets(performed) == onsets(plain) and velocities(performed) == velocities(plain)
    # neutral
    assert play("legato", 0) == plain
    # extreme
    assert lengths(play("legato", 1)) == [1 + MAX_LEGATO] * COUNT


def test_confidence():
    plain = play()
    # positive: louder when confident, softer when not
    for value in (0.5, -0.5):
        performed = play("confidence", value)
        assert all(abs((v - 64) - value * MAX_CONFIDENCE) <= 0.5 for v in velocities(performed))
        assert onsets(performed) == onsets(plain) and lengths(performed) == lengths(plain)
    # neutral
    assert play("confidence", 0) == plain
    # extreme, held inside the MIDI range
    assert velocities(play("confidence", 1)) == [64 + MAX_CONFIDENCE] * COUNT
    assert velocities(play("confidence", -1)) == [64 - MAX_CONFIDENCE] * COUNT
    assert velocities(play("confidence", 1, velocity=127)) == [127] * COUNT
    assert velocities(play("confidence", -1, velocity=1)) == [1] * COUNT


@pytest.mark.parametrize("velocity", [1, 127])
def test_every_trait_at_its_extreme_together_stays_in_range(velocity):
    for push in (1, -1):
        for seed in SEEDS:
            traits = {name: {**EXTREME, "push": push} for name in ("melody", "keys", "bass")}
            performance = perform(fixture(velocity), config(traits, seed))
            for part in performance.parts:
                assert all(n.beat >= 0 and n.duration > 0 and 1 <= n.velocity <= 127 for n in part.notes)


def test_every_trait_at_neutral_changes_nothing():
    traits = {name: NEUTRAL for name in ("melody", "keys", "bass")}
    assert perform(fixture(), config(traits)) == perform(fixture(), config())


def test_traits_belong_to_the_player_named_even_the_exempt_melody():
    plain = perform(fixture(), config())
    for name in ("melody", "keys"):
        performance = perform(fixture(), config({name: {"confidence": 1}}, melody_exempt=True))
        for other in ("melody", "keys", "bass"):
            assert (notes(performance, other) != notes(plain, other)) == (other == name)


def test_a_note_an_earlier_effect_added_gets_the_players_traits(monkeypatch):
    def add(performance, settings):
        extra = PerformedNote(Fraction(101), 60, Fraction(1, 2), 64)
        return replace(performance, parts=tuple(replace(p, notes=p.notes + (extra,)) for p in performance.parts))

    monkeypatch.setitem(pipeline.SLOTS, "fills", add)
    performance = perform(fixture(), config({"keys": {**EXTREME, "steadiness": 1, "flair": 0}}))
    added = [n for n in notes(performance) if n.written is None]
    assert added == [PerformedNote(101 - MAX_PUSH, 60, Fraction(1, 2) + MAX_LEGATO, 64 + MAX_CONFIDENCE)]


@pytest.mark.parametrize("trait", ["steadiness", "flair"])
def test_random_traits_repeat_for_a_seed_and_differ_between_seeds(trait):
    value = EXTREME[trait]
    first = play(trait, value)
    assert first != play()
    assert play(trait, value) == first
    assert len({tuple((n.beat, n.velocity) for n in play(trait, value, seed=seed)) for seed in SEEDS}) > 1


def test_the_same_seed_gives_the_same_bytes_in_separate_processes():
    code = (
        "import json, sys\n"
        "from common_studio import from_ir\n"
        "from common_studio.perform import PerformanceConfig, midi_bytes, perform\n"
        "config = PerformanceConfig.from_dict(json.loads(sys.argv[2]))\n"
        "sys.stdout.write(midi_bytes(perform(from_ir(sys.argv[1]), config)).hex())\n"
    )
    settings = config({name: EXTREME for name in ("keys", "bass")})
    arguments = [json.dumps(to_ir(fixture())), settings.canonical_json()]
    outputs = set()
    for hash_seed in ("1", "2"):
        env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONHASHSEED": hash_seed}
        run = subprocess.run(
            [sys.executable, "-c", code, *arguments], env=env, capture_output=True, text=True, check=True
        )
        outputs.add(run.stdout)
    assert len(outputs) == 1


def test_the_score_and_its_hash_are_untouched():
    score = fixture()
    ir_before, hash_before = to_ir(score), ir_hash(score)
    assert notes(perform(score, config({"keys": EXTREME}))) != notes(perform(score, config()))
    assert to_ir(score) == ir_before
    assert ir_hash(score) == hash_before
    assert score == fixture()


@pytest.mark.parametrize(
    "traits",
    [{"keys": {"push": 1.001}}, {"keys": {"push": -1.001}}, {"keys": {"steadiness": 1.001}},
     {"keys": {"steadiness": -0.001}}, {"keys": {"flair": 1.001}}, {"keys": {"flair": -0.001}},
     {"keys": {"legato": 1.001}}, {"keys": {"legato": -0.001}}, {"keys": {"confidence": 1.001}},
     {"keys": {"confidence": -1.001}}, {"keys": {"flair": 10**30}}, {"keys": {"push": True}},
     {"keys": {"legato": "0"}}, {"keys": {"confidence": None}}, {"keys": {"swagger": 0}}, {"oboe": {"push": 0}},
     {"keys": 1}, {"push": 1}],
)
def test_an_over_limit_or_wrong_trait_is_refused(traits):
    perform(fixture(), config({"keys": EXTREME}))  # the ends of the ranges are accepted
    with pytest.raises(ValueError):
        perform(fixture(), config(traits))
