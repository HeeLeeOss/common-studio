"""The performance configuration: what it names, what it refuses, and its merged, hashable form.

Interface these tests expect from ``common_studio.perform``:

* ``PerformanceConfig.from_dict(mapping)`` reads the keys ``melody`` (a part name), ``tempo`` (beats per minute),
  ``tonic`` (a MIDI note number, as in ``common_studio.tuning``), ``seed`` (a whole number), ``melody_exempt``
  (default true) and the effect amounts ``swing``, ``groove`` and ``accent``, each from 0 (no effect, the default)
  to 1. A refusal is a ``ValueError``.
* ``config.canonical_json()`` is the text of the merged configuration (every setting, defaults included), a JSON
  object with those keys, which ``from_dict`` reads back.
* ``perform(arrangement, config)`` returns a performance with ``tempo`` and ``parts``; each part has ``name`` and
  ``notes``, and each note ``beat``, ``pitch``, ``duration`` and ``velocity``.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from common_studio import ir_hash, to_ir
from common_studio.perform import PerformanceConfig, perform

from samples import arrangement

SRC = Path(__file__).resolve().parents[1] / "src"
BASE = {"melody": "melody", "tempo": 96, "tonic": 62, "seed": 7}
FULL = {**BASE, "melody_exempt": True, "swing": 0, "groove": 0, "accent": 0}


def merged(settings):
    return PerformanceConfig.from_dict(settings).canonical_json()


def test_the_merged_form_records_every_setting_including_defaults():
    record = json.loads(merged(BASE))
    for key, value in FULL.items():
        assert record[key] == value


def test_the_merged_form_does_not_depend_on_key_order_or_on_spelled_out_defaults():
    assert merged(dict(reversed(list(BASE.items())))) == merged(BASE)
    assert merged(FULL) == merged(BASE)


def test_the_merged_form_reads_back_to_the_same_text():
    text = merged({**BASE, "swing": 0.5, "accent": 0.25, "melody_exempt": False})
    assert merged(json.loads(text)) == text


@pytest.mark.parametrize(
    "key, value",
    [("seed", 8), ("tempo", 97), ("tonic", 63), ("melody", "bass"), ("melody_exempt", False),
     ("swing", 0.5), ("groove", 0.5), ("accent", 0.5)],
)
def test_changing_any_setting_changes_the_merged_form(key, value):
    assert merged({**BASE, key: value}) != merged(BASE)


def test_the_merged_form_is_the_same_in_separate_processes():
    code = (
        "import json, sys\n"
        "from common_studio.perform import PerformanceConfig\n"
        "sys.stdout.write(PerformanceConfig.from_dict(json.loads(sys.argv[1])).canonical_json())\n"
    )
    outputs = set()
    for hash_seed in ("1", "2"):
        env = {**os.environ, "PYTHONPATH": str(SRC), "PYTHONHASHSEED": hash_seed}
        run = subprocess.run(
            [sys.executable, "-c", code, json.dumps(BASE)], env=env, capture_output=True, text=True, check=True
        )
        outputs.add(run.stdout)
    assert outputs == {merged(BASE)}


def test_a_configuration_without_a_tempo_is_refused():
    PerformanceConfig.from_dict(BASE)
    with pytest.raises(ValueError):
        PerformanceConfig.from_dict({k: v for k, v in BASE.items() if k != "tempo"})


def test_a_configuration_naming_an_unknown_part_is_refused():
    config = PerformanceConfig.from_dict({**BASE, "melody": "kazoo"})
    with pytest.raises(ValueError):
        perform(arrangement(), config)


def test_the_performance_takes_its_tempo_from_the_configuration():
    assert perform(arrangement(), PerformanceConfig.from_dict(BASE)).tempo == 96


def test_performing_leaves_the_score_its_schema_and_its_hash_unchanged():
    score = arrangement()
    ir_before, hash_before = to_ir(score), ir_hash(score)
    settings = {**BASE, "melody_exempt": False, "swing": 1, "groove": 1, "accent": 1}
    perform(score, PerformanceConfig.from_dict(settings))
    assert to_ir(score) == ir_before
    assert ir_hash(score) == hash_before
    assert score == arrangement()
