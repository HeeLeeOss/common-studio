"""AC-23, EQ: the signal maths on sines generated here. No audio file is used.

Interface these tests expect from ``common_studio.mix.eq``:

* ``EqConfig.from_dict(mapping)`` reads one peaking (bell) band: ``frequency_hz`` (its centre), ``gain_db`` (the gain
  at the centre) and ``q`` (centre over bandwidth, no unit), from ``MIN_FREQUENCY_HZ`` to ``MAX_FREQUENCY_HZ``,
  ``MIN_EQ_GAIN_DB`` to ``MAX_EQ_GAIN_DB`` and ``MIN_Q`` to ``MAX_Q``. All three are required. A missing or unknown
  key, or a value outside its range, is a ``ValueError``.
* ``apply_eq(channels, config)`` takes a 48 kHz mono or stereo signal and returns new lists of the same length. Each
  channel is filtered on its own.
* The module documentation gives the filter's formula, the units and the six constants.
"""

import importlib
import math

import pytest

from common_studio.mix.eq import (
    MAX_EQ_GAIN_DB, MAX_FREQUENCY_HZ, MAX_Q, MIN_EQ_GAIN_DB, MIN_FREQUENCY_HZ, MIN_Q, EqConfig, apply_eq,
)

RATE = 48000
BAND = {"frequency_hz": 1000, "gain_db": 6, "q": 2}


def sine(frequency, seconds=1.0, amplitude=0.1):
    return [amplitude * math.sin(2.0 * math.pi * frequency * n / RATE) for n in range(round(seconds * RATE))]


def eq(**changes):
    return EqConfig.from_dict({**BAND, **changes})


def response_db(frequency, **changes):
    """The gain a steady sine gets, read over the second half second, when the filter has settled."""
    signal = sine(frequency)
    result = apply_eq([signal], eq(**changes))[0]
    assert len(result) == len(signal)
    return 10.0 * math.log10(sum(y * y for y in result[RATE // 2:]) / sum(x * x for x in signal[RATE // 2:]))


@pytest.mark.parametrize("centre", [100, 1000, 8000])
@pytest.mark.parametrize("db", [-12.0, -3.0, 6.0, 12.0])
def test_the_centre_frequency_gets_the_gain_of_the_band(centre, db):
    assert response_db(centre, frequency_hz=centre, gain_db=db) == pytest.approx(db, abs=0.05)


@pytest.mark.parametrize("frequency", [50, 15000])
def test_frequencies_far_from_the_band_are_left_alone(frequency):
    assert response_db(frequency, gain_db=12) == pytest.approx(0.0, abs=0.2)


def test_a_higher_q_makes_a_narrower_band():
    wide, narrow = response_db(2000, gain_db=12, q=0.7), response_db(2000, gain_db=12, q=4)
    assert 0.0 < narrow < wide < 12.0
    assert wide - narrow > 2.0


def test_each_channel_is_filtered_on_its_own():
    tone, silence = sine(1000, 0.2), [0.0] * (RATE // 5)
    left, right = apply_eq([tone, silence], eq())
    assert right == pytest.approx(silence, abs=1e-12)
    assert left == pytest.approx(apply_eq([tone], eq())[0], abs=1e-12)


def test_a_gain_of_0_db_leaves_the_signal_unchanged():
    signal = [sine(1000, 0.2), sine(137, 0.2, 0.9)]
    result = apply_eq(signal, eq(gain_db=0))
    for before, after in zip(signal, result):
        assert after == pytest.approx(before, abs=1e-9)


def test_the_signal_given_is_not_changed():
    signal = [sine(1000, 0.1)]
    apply_eq(signal, eq())
    assert signal == [sine(1000, 0.1)]


def test_the_ends_of_the_ranges_are_accepted_and_give_a_finite_signal():
    assert MIN_FREQUENCY_HZ <= 100 and 8000 <= MAX_FREQUENCY_HZ < RATE / 2
    assert MIN_EQ_GAIN_DB <= -12 and 12 <= MAX_EQ_GAIN_DB
    assert 0 < MIN_Q <= 0.7 and 4 <= MAX_Q
    signal = [sine(1000, 0.1)]
    for key, ends in (("frequency_hz", (MIN_FREQUENCY_HZ, MAX_FREQUENCY_HZ)),
                      ("gain_db", (MIN_EQ_GAIN_DB, MAX_EQ_GAIN_DB)), ("q", (MIN_Q, MAX_Q))):
        for value in ends:
            assert all(map(math.isfinite, apply_eq(signal, eq(**{key: value}))[0]))


@pytest.mark.parametrize(
    "key, value",
    [("frequency_hz", MIN_FREQUENCY_HZ - 0.001), ("frequency_hz", MAX_FREQUENCY_HZ + 0.001),
     ("gain_db", MIN_EQ_GAIN_DB - 0.001), ("gain_db", MAX_EQ_GAIN_DB + 0.001), ("q", MIN_Q - 0.0001),
     ("q", MAX_Q + 0.001), ("q", 0), ("frequency_hz", math.nan), ("gain_db", math.inf), ("q", "1"),
     ("gain_db", True), ("frequency_hz", None), ("width", 1)],
)
def test_a_value_outside_its_range_is_refused(key, value):
    with pytest.raises(ValueError):
        eq(**{key: value})


@pytest.mark.parametrize("key", sorted(BAND))
def test_every_parameter_is_required(key):
    with pytest.raises(ValueError):
        EqConfig.from_dict({name: value for name, value in BAND.items() if name != key})


def test_the_formula_units_and_ranges_are_documented():
    text = importlib.import_module("common_studio.mix.eq").__doc__
    for word in ("Hz", "dB", "MIN_FREQUENCY_HZ", "MAX_FREQUENCY_HZ", "MIN_EQ_GAIN_DB", "MAX_EQ_GAIN_DB", "MIN_Q",
                 "MAX_Q"):
        assert word in text
