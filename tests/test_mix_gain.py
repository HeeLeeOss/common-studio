"""AC-23, stem gain: the signal maths on signals generated here. No audio file is used.

Interface these tests expect from ``common_studio.mix.gain``:

* ``GainConfig.from_dict(mapping)`` reads ``gain_db`` (decibels), a number from ``MIN_GAIN_DB`` to ``MAX_GAIN_DB``. A
  missing or unknown key, or a value outside the range, is a ``ValueError``.
* ``apply_gain(channels, config)`` takes one sample sequence per channel (mono or stereo, 48 kHz, full scale 1.0) and
  returns new lists: ``y = x * 10 ** (gain_db / 20)``. The signal given is not changed.
* The module documentation gives the formula, the unit and the two constants.
"""

import importlib
import math

import pytest

from common_studio.mix.gain import MAX_GAIN_DB, MIN_GAIN_DB, GainConfig, apply_gain

SIGNAL = [[0.5, -0.25, 0.125, 0.0, 1.0], [0.1, 0.2, -0.3, 0.4, -0.5]]


def gain(value):
    return GainConfig.from_dict({"gain_db": value})


@pytest.mark.parametrize("db", [-24.0, -6.0, 3.0, 12.0])
def test_every_sample_is_multiplied_by_the_amplitude_of_the_gain(db):
    result = apply_gain(SIGNAL, gain(db))
    factor = 10.0 ** (db / 20.0)
    for before, after in zip(SIGNAL, result):
        assert after == pytest.approx([sample * factor for sample in before], abs=1e-12)


def test_a_mono_signal_is_accepted():
    assert apply_gain([[0.5, -0.5]], gain(-20.0))[0] == pytest.approx([0.05, -0.05])


def test_no_gain_leaves_the_signal_unchanged():
    result = apply_gain(SIGNAL, gain(0))
    for before, after in zip(SIGNAL, result):
        assert after == pytest.approx(before, abs=1e-12)


def test_the_signal_given_is_not_changed():
    signal = [list(channel) for channel in SIGNAL]
    result = apply_gain(signal, gain(-6))
    assert signal == SIGNAL
    assert result[0] is not signal[0]


def test_the_ends_of_the_range_are_accepted():
    assert MIN_GAIN_DB <= -24 < 0 < 12 <= MAX_GAIN_DB
    for value in (MIN_GAIN_DB, MAX_GAIN_DB):
        apply_gain(SIGNAL, gain(value))


@pytest.mark.parametrize(
    "settings",
    [{"gain_db": MIN_GAIN_DB - 0.001}, {"gain_db": MAX_GAIN_DB + 0.001}, {"gain_db": math.nan},
     {"gain_db": math.inf}, {"gain_db": 10**400}, {"gain_db": "0"}, {"gain_db": True}, {"gain_db": None}, {},
     {"gain_db": 0, "gain": 0}],
)
def test_a_value_outside_the_range_is_refused(settings):
    with pytest.raises(ValueError):
        GainConfig.from_dict(settings)


@pytest.mark.parametrize("channels", [[], [[0.0], [0.0], [0.0]], [[0.0, 0.0], [0.0]], [[math.nan]]])
def test_a_signal_of_the_wrong_shape_is_refused(channels):
    with pytest.raises(ValueError):
        apply_gain(channels, gain(0))


def test_the_formula_and_the_range_are_documented():
    text = importlib.import_module("common_studio.mix.gain").__doc__
    for word in ("10 ** (gain_db / 20)", "dB", "MIN_GAIN_DB", "MAX_GAIN_DB"):
        assert word in text
