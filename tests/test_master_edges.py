"""Cases beside the main ones for mastering: the limiter itself, harsh material, and signals that need no limiting."""

import math
import random

import pytest

from common_studio.audio import true_peak
from common_studio.master import MasterConfig, master
from common_studio.master.limiter import limit, peak_envelope

RATE = 48000


def tone(amplitude, seconds=1, frequency=440):
    return [amplitude * math.sin(2.0 * math.pi * frequency * n / RATE) for n in range(round(seconds * RATE))]


def hits(seed=1):
    """A quiet tone with noise hits, which peak well above their samples once limited."""
    rng = random.Random(seed)
    channel = tone(0.06, 2, 220)
    for hit in range(4):
        for n in range(960):
            channel[hit * RATE // 2 + RATE // 4 + n] += 0.9 * math.exp(-n / 150.0) * rng.uniform(-1.0, 1.0)
    return channel


def config(target, ceiling=-1.0):
    return MasterConfig.from_dict({"target_lufs": target, "ceiling_dbtp": ceiling})


@pytest.mark.parametrize("drive", [1.0, 4.0, 30.0])
def test_the_limiter_keeps_every_sample_under_its_ceiling_and_gives_all_channels_one_gain(drive):
    left, right = hits(), tone(0.02, 2, 330)
    out_left, out_right = limit([left, right], peak_envelope([left, right]), drive, 0.5)
    assert max(map(abs, out_left)) <= 0.5 + 1e-9
    assert max(map(abs, out_right)) <= 0.5 + 1e-9
    for before_l, after_l, before_r, after_r in zip(left, out_left, right, out_right):
        if abs(before_l) > 1e-3 and abs(before_r) > 1e-3:
            assert after_l / before_l == pytest.approx(after_r / before_r)


def test_the_envelope_sees_a_peak_between_two_samples():
    # A quarter of the sample rate, sampled 45 degrees off its crests: every sample is 0.707 of the true peak.
    channel = [math.sin(math.pi / 2.0 * n + math.pi / 4.0) for n in range(400)]
    assert max(map(abs, channel)) < 0.71
    assert max(peak_envelope([channel])[50:-50]) == pytest.approx(1.0, abs=0.02)


def test_harsh_hits_are_brought_to_the_target_under_the_ceiling():
    result = master([hits()], config(-18, -2))
    assert result.passed, result.message
    assert true_peak(result.channels) <= -2


def test_a_target_that_needs_no_limiting_is_reached_by_gain_alone():
    mix = [tone(0.5), tone(0.25)]
    result = master(mix, config(-30))
    assert result.passed, result.message
    factor = result.channels[0][100] / mix[0][100]
    for before, after in zip(mix, result.channels):
        assert after == pytest.approx([sample * factor for sample in before])


def test_a_signal_too_quiet_to_have_a_loudness_is_returned_as_it_is_and_not_passed():
    mix = (tuple(tone(1e-5)),)
    result = master(mix, config(-16))
    assert result.passed is False
    assert result.channels == [list(mix[0])]
    assert result.loudness == -math.inf


@pytest.mark.parametrize("channels", [[[0.1] * 100], [], [[0.1] * RATE, [0.1] * (RATE - 1)], [[math.nan] * RATE]])
def test_a_signal_the_meter_refuses_is_refused(channels):
    with pytest.raises(ValueError):
        master(channels, config(-16))


@pytest.mark.parametrize("value", [10**400, -201, 201])
def test_a_level_far_outside_any_real_one_is_refused(value):
    with pytest.raises(ValueError):
        config(value)
