"""AC-23, sidechain ducking: the signal maths on signals generated here. No audio file is used.

Interface these tests expect from ``common_studio.mix.ducking``:

* ``DuckingConfig.from_dict(mapping)`` reads ``threshold_db`` (dBFS), ``reduction_db`` (decibels taken off, not
  negative), ``attack_ms`` and ``release_ms`` (milliseconds), from ``MIN_THRESHOLD_DB`` to ``MAX_THRESHOLD_DB``, 0 to
  ``MAX_REDUCTION_DB``, ``MIN_ATTACK_MS`` to ``MAX_ATTACK_MS`` and ``MIN_RELEASE_MS`` to ``MAX_RELEASE_MS``. All four
  are required. A missing or unknown key, or a value outside its range, is a ``ValueError``.
* ``apply_ducking(channels, sidechain, config)`` takes two 48 kHz signals of one length, each mono or stereo, and
  returns ``channels`` turned down while the sidechain is above the threshold: by ``reduction_db`` once the attack is
  over, returning to no change after the release. All channels of ``channels`` get the same gain. Neither signal given
  is changed.
* The module documentation gives the formula, the units and the constants.
"""

import importlib
import math

import pytest

from common_studio.mix.ducking import (
    MAX_ATTACK_MS, MAX_REDUCTION_DB, MAX_RELEASE_MS, MAX_THRESHOLD_DB, MIN_ATTACK_MS, MIN_RELEASE_MS,
    MIN_THRESHOLD_DB, DuckingConfig, apply_ducking,
)

RATE = 48000
SETTINGS = {"threshold_db": -20, "reduction_db": 9, "attack_ms": 10, "release_ms": 100}
LENGTH = 4 * RATE


def duck(**changes):
    return DuckingConfig.from_dict({**SETTINGS, **changes})


def burst(amplitude=0.5):
    """A square wave, so that its level is the same at every sample, sounding from 1 s to 2 s."""
    return [(amplitude if n // 24 % 2 else -amplitude) if RATE <= n < 2 * RATE else 0.0 for n in range(LENGTH)]


def gains_db(config, sidechain=None):
    """The gain at every sample, read off a constant signal."""
    held = [0.5] * LENGTH
    result = apply_ducking([held], [sidechain or burst()], config)[0]
    assert len(result) == LENGTH
    return [20.0 * math.log10(sample / 0.5) for sample in result]


def test_the_signal_is_turned_down_by_the_reduction_while_the_sidechain_sounds():
    gains = gains_db(duck())
    assert gains[:RATE - 480] == pytest.approx([0.0] * (RATE - 480), abs=1e-9)
    assert gains[RATE + RATE // 4:2 * RATE] == pytest.approx([-9.0] * (RATE - RATE // 4), abs=0.1)
    assert gains[-RATE // 2:] == pytest.approx([0.0] * (RATE // 2), abs=0.01)
    assert min(gains) >= -9.0 - 1e-9 and max(gains) <= 1e-9


def test_a_longer_attack_takes_the_level_down_more_slowly():
    soon = RATE + RATE // 100  # 10 ms after the sidechain starts
    assert gains_db(duck(attack_ms=100))[soon] > gains_db(duck(attack_ms=2))[soon] + 2.0


def test_a_longer_release_brings_the_level_back_more_slowly():
    later = 2 * RATE + RATE // 10  # 100 ms after the sidechain stops
    assert gains_db(duck(release_ms=500))[later] < gains_db(duck(release_ms=20))[later] - 2.0


def test_a_sidechain_under_the_threshold_changes_nothing():
    quiet = burst(10 ** (-30 / 20))
    assert gains_db(duck(), quiet) == pytest.approx([0.0] * LENGTH, abs=1e-9)


def test_all_channels_get_one_gain_and_either_sidechain_channel_ducks():
    left, right = [0.5] * LENGTH, [-0.25] * LENGTH
    out_left, out_right = apply_ducking([left, right], [[0.0] * LENGTH, burst()], duck())
    assert [y / 0.5 for y in out_left] == pytest.approx([y / -0.25 for y in out_right], abs=1e-12)
    assert out_left[RATE + RATE // 2] == pytest.approx(0.5 * 10 ** (-9 / 20), rel=0.02)


def test_a_reduction_of_0_db_leaves_the_signal_unchanged():
    signal = [[0.3 * math.sin(n / 7.0) for n in range(LENGTH)]]
    assert apply_ducking(signal, [burst()], duck(reduction_db=0))[0] == pytest.approx(signal[0], abs=1e-12)


def test_the_signals_given_are_not_changed():
    signal, sidechain = [[0.5] * LENGTH], [burst()]
    apply_ducking(signal, sidechain, duck())
    assert signal == [[0.5] * LENGTH]
    assert sidechain == [burst()]


@pytest.mark.parametrize(
    "signal, sidechain",
    [([[0.0] * 10], [[0.0] * 9]), ([[0.0] * 10], []), ([[0.0] * 10], [[math.nan] * 10]), ([], [[0.0] * 10])],
)
def test_signals_that_do_not_fit_are_refused(signal, sidechain):
    with pytest.raises(ValueError):
        apply_ducking(signal, sidechain, duck())


def test_the_ends_of_the_ranges_are_accepted():
    assert MIN_THRESHOLD_DB <= -30 and -20 <= MAX_THRESHOLD_DB <= 0
    assert 9 <= MAX_REDUCTION_DB
    assert 0 < MIN_ATTACK_MS <= 2 and 100 <= MAX_ATTACK_MS
    assert 0 < MIN_RELEASE_MS <= 20 and 500 <= MAX_RELEASE_MS
    for key, ends in (("threshold_db", (MIN_THRESHOLD_DB, MAX_THRESHOLD_DB)), ("reduction_db", (0, MAX_REDUCTION_DB)),
                      ("attack_ms", (MIN_ATTACK_MS, MAX_ATTACK_MS)),
                      ("release_ms", (MIN_RELEASE_MS, MAX_RELEASE_MS))):
        for value in ends:
            duck(**{key: value})


@pytest.mark.parametrize(
    "key, value",
    [("threshold_db", MIN_THRESHOLD_DB - 0.001), ("threshold_db", MAX_THRESHOLD_DB + 0.001),
     ("reduction_db", -0.001), ("reduction_db", MAX_REDUCTION_DB + 0.001), ("attack_ms", MIN_ATTACK_MS - 0.0001),
     ("attack_ms", MAX_ATTACK_MS + 0.001), ("release_ms", MIN_RELEASE_MS - 0.0001),
     ("release_ms", MAX_RELEASE_MS + 0.001), ("attack_ms", 0), ("threshold_db", math.nan),
     ("release_ms", math.inf), ("reduction_db", "3"), ("reduction_db", True), ("attack_ms", None), ("ratio", 4)],
)
def test_a_value_outside_its_range_is_refused(key, value):
    with pytest.raises(ValueError):
        duck(**{key: value})


@pytest.mark.parametrize("key", sorted(SETTINGS))
def test_every_parameter_is_required(key):
    with pytest.raises(ValueError):
        DuckingConfig.from_dict({name: value for name, value in SETTINGS.items() if name != key})


def test_the_formula_units_and_ranges_are_documented():
    text = importlib.import_module("common_studio.mix.ducking").__doc__
    for word in ("dB", "ms", "MIN_THRESHOLD_DB", "MAX_THRESHOLD_DB", "MAX_REDUCTION_DB", "MIN_ATTACK_MS",
                 "MAX_ATTACK_MS", "MIN_RELEASE_MS", "MAX_RELEASE_MS"):
        assert word in text
