"""AC-25: mastering to an integrated loudness target under a true-peak ceiling, on a mix generated here.

Interface these tests expect from ``common_studio.master``:

* ``MasterConfig.from_dict(mapping)`` reads ``target_lufs`` (integrated loudness, LUFS) and ``ceiling_dbtp`` (true
  peak, dBTP). Both are required finite numbers, and anything else, an unknown key included, is a ``ValueError``.
* ``master(channels, config)`` takes a 48 kHz signal as the meters do (one sample sequence per channel) and returns a
  result with ``passed``, ``channels`` (the master), ``loudness`` and ``true_peak`` (what ``common_studio.audio``
  reads on those channels) and ``message``. The signal given is not changed.
* ``passed`` is true only when ``loudness`` is within 0.5 LU of the target and ``true_peak`` is at or below the
  ceiling. When the target cannot be reached, nothing is raised: ``passed`` is false and ``message`` names both
  measured values, each written with two decimals (``f"{value:.2f}"``).

No audio file is used or written: the mix is a quiet two-note bed with loud, very short hits on top of it.
"""

import json
import math

import pytest

from common_studio.audio import integrated_loudness, true_peak
from common_studio.master import MasterConfig, master

RATE = 48000
SECONDS = 3
TOLERANCE = 0.5  # LU


def fixture_mix() -> list[list[float]]:
    """Stereo: a bed near -24 dBFS, and twice a second a 1 kHz hit close to full scale that dies in a few ms."""
    channels = []
    for note in (220, 330):
        channels.append([0.06 * math.sin(2.0 * math.pi * note * n / RATE) for n in range(SECONDS * RATE)])
    for hit in range(SECONDS * 2):
        start = hit * RATE // 2 + RATE // 4
        for n in range(RATE // 50):
            value = 0.9 * math.exp(-n / 150.0) * math.sin(2.0 * math.pi * 1000 * n / RATE)
            for channel in channels:
                channel[start + n] += value
    return channels


MIX = fixture_mix()
TARGETS = [(-16.0, -1.0), (-18.0, -2.0), (-23.0, -6.0)]


@pytest.fixture(scope="module", params=TARGETS, ids=[f"{t}-LUFS" for t, _ in TARGETS])
def mastered(request):
    target, ceiling = request.param
    settings = json.loads(json.dumps({"target_lufs": target, "ceiling_dbtp": ceiling}))
    return target, ceiling, master(MIX, MasterConfig.from_dict(settings))


def test_the_fixture_needs_limiting_to_reach_every_target():
    """Gain alone would put the peaks well over each ceiling, so a master that passes has been limited."""
    loudness, peak = integrated_loudness(MIX), true_peak(MIX)
    for target, ceiling in TARGETS:
        assert peak + (target - loudness) > ceiling + 3.0


def test_the_master_reaches_the_target_under_the_ceiling(mastered):
    target, ceiling, result = mastered
    assert result.passed, result.message
    assert integrated_loudness(result.channels) == pytest.approx(target, abs=TOLERANCE)
    assert true_peak(result.channels) <= ceiling


def test_the_result_reports_what_the_delivered_meter_reads(mastered):
    _, _, result = mastered
    assert result.loudness == pytest.approx(integrated_loudness(result.channels), abs=1e-9)
    assert result.true_peak == pytest.approx(true_peak(result.channels), abs=1e-9)


def test_the_master_has_the_shape_of_the_mix_and_the_mix_is_not_changed(mastered):
    _, _, result = mastered
    assert [len(channel) for channel in result.channels] == [SECONDS * RATE] * 2
    assert all(math.isfinite(sample) for channel in result.channels for sample in channel)
    assert MIX == fixture_mix()


@pytest.mark.parametrize("target, ceiling", [(-6.0, -20.0), (-10.0, -30.0)])
def test_a_target_that_cannot_be_reached_fails_and_names_the_measured_values(target, ceiling):
    # A signal that never passes the ceiling cannot be this loud, whatever the limiter does.
    result = master(MIX, MasterConfig.from_dict({"target_lufs": target, "ceiling_dbtp": ceiling}))
    assert result.passed is False
    assert result.loudness == pytest.approx(integrated_loudness(result.channels), abs=1e-9)
    assert result.true_peak == pytest.approx(true_peak(result.channels), abs=1e-9)
    assert f"{result.loudness:.2f}" in result.message
    assert f"{result.true_peak:.2f}" in result.message


def test_silence_cannot_reach_a_target_and_is_not_passed():
    silence = [[0.0] * RATE, [0.0] * RATE]
    result = master(silence, MasterConfig.from_dict({"target_lufs": -16, "ceiling_dbtp": -1}))
    assert result.passed is False
    assert "-inf" in result.message


@pytest.mark.parametrize(
    "settings",
    [
        {},
        {"target_lufs": -16},
        {"ceiling_dbtp": -1},
        {"target_lufs": -16, "ceiling_dbtp": -1, "celing": -1},
        {"target_lufs": "-16", "ceiling_dbtp": -1},
        {"target_lufs": -16, "ceiling_dbtp": True},
        {"target_lufs": math.nan, "ceiling_dbtp": -1},
        {"target_lufs": -16, "ceiling_dbtp": math.inf},
        {"target_lufs": None, "ceiling_dbtp": -1},
    ],
)
def test_a_wrong_or_incomplete_configuration_is_refused(settings):
    with pytest.raises(ValueError):
        MasterConfig.from_dict(settings)
