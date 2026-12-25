"""AC-23, stereo width: the signal maths on signals generated here. No audio file is used.

Interface these tests expect from ``common_studio.mix.width``:

* ``WidthConfig.from_dict(mapping)`` reads ``width`` (no unit), a number from 0 (mono) through 1 (unchanged) to
  ``MAX_WIDTH``. A missing or unknown key, or a value outside the range, is a ``ValueError``.
* ``apply_width(channels, config)`` takes a 48 kHz stereo signal and returns new lists: with ``mid = (L + R) / 2`` and
  ``side = (L - R) / 2``, ``L' = mid + width * side`` and ``R' = mid - width * side``. A signal that is not stereo is a
  ``ValueError``.
* The module documentation gives the formula and the constant.
"""

import importlib
import math

import pytest

from common_studio.mix.width import MAX_WIDTH, WidthConfig, apply_width

LEFT = [0.5 * math.sin(n / 3.0) for n in range(500)]
RIGHT = [0.3 * math.cos(n / 11.0) for n in range(500)]


def width(value):
    return WidthConfig.from_dict({"width": value})


@pytest.mark.parametrize("amount", [0.0, 0.5, 1.5, 2.0])
def test_the_side_signal_is_scaled_and_the_mid_signal_kept(amount):
    left, right = apply_width([LEFT, RIGHT], width(amount))
    for before_l, before_r, after_l, after_r in zip(LEFT, RIGHT, left, right):
        assert (after_l + after_r) / 2 == pytest.approx((before_l + before_r) / 2, abs=1e-12)
        assert (after_l - after_r) / 2 == pytest.approx(amount * (before_l - before_r) / 2, abs=1e-12)


def test_a_width_of_0_gives_the_same_signal_on_both_sides():
    left, right = apply_width([LEFT, RIGHT], width(0))
    assert left == pytest.approx(right, abs=1e-12)


def test_a_width_of_1_leaves_the_signal_unchanged():
    left, right = apply_width([LEFT, RIGHT], width(1))
    assert left == pytest.approx(LEFT, abs=1e-12)
    assert right == pytest.approx(RIGHT, abs=1e-12)


def test_the_signal_given_is_not_changed():
    signal = [list(LEFT), list(RIGHT)]
    apply_width(signal, width(2))
    assert signal == [LEFT, RIGHT]


@pytest.mark.parametrize("channels", [[LEFT], [], [LEFT, RIGHT, LEFT], [LEFT, RIGHT[:-1]], [[math.inf], [0.0]]])
def test_a_signal_that_is_not_stereo_is_refused(channels):
    with pytest.raises(ValueError):
        apply_width(channels, width(1))


def test_the_end_of_the_range_is_accepted():
    assert MAX_WIDTH >= 2
    apply_width([LEFT, RIGHT], width(MAX_WIDTH))


@pytest.mark.parametrize(
    "settings",
    [{"width": -0.001}, {"width": MAX_WIDTH + 0.001}, {"width": math.nan}, {"width": math.inf}, {"width": "1"},
     {"width": True}, {"width": None}, {}, {"width": 1, "pan": 0}],
)
def test_a_value_outside_the_range_is_refused(settings):
    with pytest.raises(ValueError):
        WidthConfig.from_dict(settings)


def test_the_formula_and_the_range_are_documented():
    text = importlib.import_module("common_studio.mix.width").__doc__
    for word in ("mid", "side", "MAX_WIDTH"):
        assert word in text
