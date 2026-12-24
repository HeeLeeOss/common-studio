"""The effect pipeline: one documented order, a slot per effect, and the limits that hold after any effect.

Interface these tests expect from ``common_studio.perform.pipeline``:

* ``PIPELINE`` is the tuple of slot names in the order they apply: ``swing``, ``groove``, ``accent``, ``rubato``,
  ``desync``, ``fills``, ``chord_roll`` and ``traits`` (the tuple itself fixes the order; the module docstring names
  each slot).
* ``SLOTS`` maps each name to its effect, a callable ``effect(performance, config)`` that returns a performance.
  ``perform`` looks the effect up there when it runs.
* The performance, its parts and their notes are dataclasses, so ``dataclasses.replace`` builds changed copies.
  Building an out-of-range note is allowed; the pipeline brings it back into range after each slot.
"""

from dataclasses import replace

import pytest

from common_studio.perform import PerformanceConfig, perform, pipeline

from samples import arrangement

LATER = ("rubato", "desync", "fills", "chord_roll", "traits")
EVERY = ("swing", "groove", "accent") + LATER


def config():
    return PerformanceConfig.from_dict({"melody": "melody", "tempo": 96, "tonic": 60, "seed": 5})


def notes_of(performance):
    return {p.name: sorted((n.beat, n.pitch, n.duration, n.velocity) for n in p.notes) for p in performance.parts}


def changed(performance, change):
    parts = tuple(replace(p, notes=tuple(change(n) for n in p.notes)) for p in performance.parts)
    return replace(performance, parts=parts)


def test_the_order_names_every_slot_once_and_is_documented():
    assert sorted(pipeline.PIPELINE) == sorted(EVERY)
    assert set(pipeline.SLOTS) == set(EVERY)
    for name in EVERY:
        assert name in pipeline.__doc__


@pytest.mark.parametrize("slot", LATER)
def test_each_later_slot_does_nothing_until_its_module_is_added(slot):
    performance = perform(arrangement(), config())
    assert notes_of(pipeline.SLOTS[slot](performance, config())) == notes_of(performance)


def test_effects_run_once_each_in_the_declared_order(monkeypatch):
    ran = []

    def recorder(name):
        def effect(performance, settings):
            ran.append(name)
            return performance

        return effect

    for name in EVERY:
        monkeypatch.setitem(pipeline.SLOTS, name, recorder(name))
    perform(arrangement(), config())
    assert ran == list(pipeline.PIPELINE)


@pytest.mark.parametrize("slot", LATER)
def test_replacing_one_slot_takes_effect(monkeypatch, slot):
    plain = notes_of(perform(arrangement(), config()))
    monkeypatch.setitem(
        pipeline.SLOTS, slot, lambda performance, settings: changed(performance, lambda n: replace(n, velocity=33))
    )
    shaped = notes_of(perform(arrangement(), config()))
    assert shaped == {name: [(b, p, d, 33) for b, p, d, _ in notes] for name, notes in plain.items()}


@pytest.mark.parametrize("slot", EVERY)
@pytest.mark.parametrize("velocity, limit", [(500, 127), (-500, 1), (0, 1)])
def test_no_effect_can_leave_a_note_out_of_range(monkeypatch, slot, velocity, limit):
    def rogue(performance, settings):
        return changed(performance, lambda n: replace(n, beat=n.beat - 100, velocity=velocity))

    monkeypatch.setitem(pipeline.SLOTS, slot, rogue)
    for notes in notes_of(perform(arrangement(), config())).values():
        assert notes
        for beat, _, _, played in notes:
            assert beat == 0
            assert played == limit


@pytest.mark.parametrize("slot, following", [("rubato", "desync"), ("chord_roll", "traits")])
def test_the_limits_hold_before_the_next_effect_runs(monkeypatch, slot, following):
    seen = []

    def rogue(performance, settings):
        return changed(performance, lambda n: replace(n, beat=n.beat - 100, velocity=500))

    def watcher(performance, settings):
        seen.extend((n.beat, n.velocity) for p in performance.parts for n in p.notes)
        return performance

    order = list(pipeline.PIPELINE)
    first, second = sorted((slot, following), key=order.index)
    monkeypatch.setitem(pipeline.SLOTS, first, rogue)
    monkeypatch.setitem(pipeline.SLOTS, second, watcher)
    perform(arrangement(), config())
    assert seen
    assert set(seen) == {(0, 127)}
