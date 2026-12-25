"""Fills: notes added from a parameter and a seed, bounded, and free of new harmony clashes.

Interface these tests expect from ``common_studio.perform.fills``:

* The parameter is ``effects["fills"]["notes"]``: the most notes a fill adds to one part in one bar, a whole number
  from 0 (no fills, the neutral setting) to ``MAX_FILL_NOTES``. Anything else, and any other parameter name, is
  refused with ``ValueError``. The module documentation names the parameter and the constant.
* Fills only add notes. The written notes stay as they were, and an added note has ``written`` set to ``None``.
* Which notes are added depends on the seed.

The fixtures are authored for these tests. Every part but the melody rests in the second half of each bar, while the
melody moves on to notes that a carelessly chosen fill would clash with.
"""

import importlib
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from common_studio import Arrangement, BeatGrid, Note, Part, ir_hash, to_ir
from common_studio.checks import check_harmony_clash
from common_studio.perform import PerformanceConfig, perform
from common_studio.perform.fills import MAX_FILL_NOTES

SRC = Path(__file__).resolve().parents[1] / "src"
SEEDS = range(12)

# One bar each: the melody's four quarter notes, then the pitches the keys and the bass hold for the first two beats.
BARS = (
    ((72, 76, 71, 77), 64, 48),
    ((74, 77, 76, 73), 65, 50),
    ((76, 79, 75, 78), 67, 52),
    ((77, 81, 76, 82), 69, 53),
    ((79, 74, 80, 73), 71, 55),
    ((76, 72, 77, 71), 64, 45),
    ((74, 71, 72, 75), 62, 47),
    ((72, 76, 79, 72), 67, 48),
)


def fixture(up=0):
    melody, keys, bass = [], [], []
    for bar, (tune, chord, root) in enumerate(BARS):
        melody += [Note(bar * 4 + i, p + up, 1, 80) for i, p in enumerate(tune)]
        keys.append(Note(bar * 4, chord + up, 2, 70))
        bass.append(Note(bar * 4, root + up, 2, 72))
    parts = (
        Part("melody", tuple(melody), voice="flute"),
        Part("keys", tuple(keys), voice="piano"),
        Part("bass", tuple(bass), kit="upright"),
    )
    return Arrangement("fixture-fills", "plain", parts, BeatGrid(4, 4))


def config(notes=None, seed=3, **settings):
    if notes is not None:
        settings["effects"] = {"fills": {"notes": notes}}
    return PerformanceConfig.from_dict({"melody": "melody", "tempo": 96, "tonic": 60, "seed": seed, **settings})


def every_note(performance):
    return Counter((p.name, n.beat, n.pitch, n.duration, n.velocity) for p in performance.parts for n in p.notes)


def added(performance):
    return [(p.name, n) for p in performance.parts for n in p.notes if n.written is None]


def as_score(performance):
    """The performed notes as an arrangement, so the delivered checker can read them."""
    parts = tuple(
        Part(p.name, tuple(Note(n.beat, n.pitch, n.duration, n.velocity) for n in p.notes))
        for p in performance.parts
    )
    return Arrangement("fixture-fills", "plain", parts, BeatGrid(performance.beats_per_bar, 4))


def clashes(performance):
    return {(f.bar, f.parts) for f in check_harmony_clash(as_score(performance)).findings}


def test_the_maximum_is_a_named_whole_number_and_is_documented():
    module = importlib.import_module("common_studio.perform.fills")
    assert isinstance(MAX_FILL_NOTES, int) and MAX_FILL_NOTES >= 1
    assert "MAX_FILL_NOTES" in module.__doc__
    assert "notes" in module.__doc__


def test_fills_add_notes_and_keep_the_written_ones():
    plain = perform(fixture(), config())
    filled = perform(fixture(), config(MAX_FILL_NOTES))
    assert added(filled)
    assert not every_note(plain) - every_note(filled)
    written = Counter(
        (p.name, n.beat, n.pitch, n.duration, n.velocity) for p in filled.parts for n in p.notes if n.written is not None
    )
    assert written == every_note(plain)


@pytest.mark.parametrize("notes", sorted({1, MAX_FILL_NOTES}))
def test_no_fill_goes_over_the_number_asked_for(notes):
    for seed in SEEDS:
        extra = added(perform(fixture(), config(notes, seed)))
        assert extra
        per_bar = Counter((name, n.beat // 4) for name, n in extra)
        assert max(per_bar.values()) <= notes <= MAX_FILL_NOTES
        for _, note in extra:
            assert note.beat >= 0 and note.duration > 0
            assert 0 <= note.pitch <= 127 and 1 <= note.velocity <= 127


def test_the_same_seed_gives_the_same_fills():
    first = perform(fixture(), config(MAX_FILL_NOTES))
    assert added(first)
    assert perform(fixture(), config(MAX_FILL_NOTES)) == first


def test_the_same_seed_gives_the_same_fills_in_separate_processes():
    code = (
        "import json, sys\n"
        "from common_studio import from_ir\n"
        "from common_studio.perform import PerformanceConfig, midi_bytes, perform\n"
        "config = PerformanceConfig.from_dict(json.loads(sys.argv[2]))\n"
        "sys.stdout.write(midi_bytes(perform(from_ir(sys.argv[1]), config)).hex())\n"
    )
    arguments = [json.dumps(to_ir(fixture())), config(MAX_FILL_NOTES).canonical_json()]
    outputs = set()
    for hash_seed in ("1", "2"):
        env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONHASHSEED": hash_seed}
        run = subprocess.run(
            [sys.executable, "-c", code, *arguments], env=env, capture_output=True, text=True, check=True
        )
        outputs.add(run.stdout)
    assert len(outputs) == 1


def test_a_different_seed_gives_different_fills():
    results = {frozenset(every_note(perform(fixture(), config(MAX_FILL_NOTES, seed))).items()) for seed in SEEDS}
    assert len(results) > 1


@pytest.mark.parametrize("up, tonic", [(0, 60), (3, 63), (6, 66)])
@pytest.mark.parametrize("amounts", [{}, {"swing": 1, "groove": 1, "accent": 1, "melody_exempt": False}])
def test_fills_add_no_new_blocking_harmony_clash(up, tonic, amounts):
    assert check_harmony_clash(fixture(up)).passed
    before = clashes(perform(fixture(up), config(tonic=tonic, **amounts)))
    for seed in SEEDS:
        filled = perform(fixture(up), config(MAX_FILL_NOTES, seed, tonic=tonic, **amounts))
        assert added(filled)
        assert not clashes(filled) - before


def test_the_neutral_setting_changes_nothing():
    assert perform(fixture(), config(0)) == perform(fixture(), config())


def test_filling_leaves_the_score_and_its_hash_unchanged():
    score = fixture()
    ir_before, hash_before = to_ir(score), ir_hash(score)
    assert added(perform(score, config(MAX_FILL_NOTES)))
    assert to_ir(score) == ir_before
    assert ir_hash(score) == hash_before
    assert score == fixture()


@pytest.mark.parametrize(
    "parameters",
    [{"notes": MAX_FILL_NOTES + 1}, {"notes": 10**30}, {"notes": -1}, {"notes": 0.5}, {"notes": True},
     {"notes": "1"}, {"notes": None}, {"notes": 1, "noets": 1}],
)
def test_an_over_limit_or_wrong_parameter_is_refused(parameters):
    perform(fixture(), config(MAX_FILL_NOTES))  # the maximum itself is accepted
    with pytest.raises(ValueError):
        perform(fixture(), config(effects={"fills": parameters}))
