"""Cases beside the main ones for mastering: the limiter itself, harsh material, and signals that need no limiting."""

import math
import random

import pytest

from common_studio.audio import integrated_loudness, true_peak
from common_studio.master import MasterConfig, master, mastering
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


def loud_then_soft():
    """A second of tone, then three seconds 8 dB quieter: below about -66 LUFS overall, only the first second clears the gate."""
    return [tone(0.1, 1) + tone(0.1 * 10 ** (-8 / 20), 3)]


@pytest.mark.parametrize("target", [-67, -68, -69])
def test_a_very_low_target_is_reached_although_the_gate_drops_the_quiet_passage(target):
    mix = loud_then_soft()
    # Gain by the plain difference would miss: the quiet passage falls under the gate and the reading rises.
    plain = 10 ** ((target - integrated_loudness(mix)) / 20)
    assert abs(integrated_loudness([[sample * plain for sample in mix[0]]]) - target) > 0.5
    result = master(mix, config(target))
    assert result.passed, result.message


def test_a_target_under_the_absolute_gate_fails_and_says_why():
    result = master(loud_then_soft(), config(-90))
    assert result.passed is False
    assert "absolute gate" in result.message


def test_a_target_beyond_the_limiting_cap_fails_and_names_the_cap(monkeypatch):
    monkeypatch.setattr(mastering, "MAX_LIMITING_DB", 1.0)
    result = master([hits()], config(-12))
    assert result.passed is False
    assert "takes 1 dB off the highest peak, the most it is allowed" in result.message
    monkeypatch.undo()
    assert master([hits()], config(-12)).passed  # the cap, not the limiter, was what stopped it


def test_a_ceiling_the_limiter_misses_is_corrected_from_the_meter(monkeypatch):
    # A detector blind to peaks between samples lets the first try over the ceiling.
    ceilings = []

    def spy(channels, envelope, drive, ceiling):
        ceilings.append(ceiling)
        return limit(channels, envelope, drive, ceiling)

    monkeypatch.setattr(mastering, "peak_envelope", lambda channels: [max(map(abs, frame)) for frame in zip(*channels)])
    monkeypatch.setattr(mastering, "limit", spy)
    result = master([hits()], config(-18, -2))
    assert len(set(ceilings)) > 1  # the ceiling was lowered and the search run again
    assert result.passed, result.message
    assert true_peak(result.channels) <= -2


def test_the_ceiling_holds_even_if_the_limiter_does_not_limit_at_all(monkeypatch):
    monkeypatch.setattr(
        mastering, "limit",
        lambda channels, envelope, drive, ceiling: [[sample * drive for sample in channel] for channel in channels],
    )
    result = master([hits()], config(-12, -2))
    assert result.passed is False
    assert true_peak(result.channels) <= -2
    assert result.true_peak == pytest.approx(true_peak(result.channels), abs=1e-9)
    assert result.loudness == pytest.approx(integrated_loudness(result.channels), abs=1e-9)


@pytest.mark.parametrize("blind", [False, True], ids=["first-aim", "after-the-aim-is-lowered"])
def test_the_limiter_never_takes_more_than_the_maximum_off_the_highest_peak(monkeypatch, blind):
    taken = []  # dB off the highest peak, for every try

    def spy(channels, envelope, drive, ceiling):
        taken.append(20 * math.log10(max(envelope) * drive / ceiling))
        return limit(channels, envelope, drive, ceiling)

    if blind:  # makes the first try exceed the ceiling, so that the limiter is sent lower
        monkeypatch.setattr(
            mastering, "peak_envelope", lambda channels: [max(map(abs, frame)) for frame in zip(*channels)]
        )
    monkeypatch.setattr(mastering, "limit", spy)
    monkeypatch.setattr(mastering, "MAX_LIMITING_DB", 3.0)
    result = master([hits()], config(-10, -2))
    assert result.passed is False
    assert "3 dB" in result.message
    assert max(taken) == pytest.approx(3.0, abs=1e-9)
    if blind:
        assert len(taken) > 1
