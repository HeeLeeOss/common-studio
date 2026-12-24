"""What the meters do at their edges, and the true-peak tolerance across the audio band."""

import math
import sys

import pytest

from common_studio.audio import integrated_loudness, true_peak

RATE = 48000
# The package exports the function under the module's name, so the module is taken from sys.modules.
TRUE_PEAK_MODULE = sys.modules[true_peak.__module__]


@pytest.mark.parametrize("meter", [integrated_loudness, true_peak])
@pytest.mark.parametrize(
    "channels",
    [
        [],
        [[0.0] * RATE] * 3,
        [[]],
        [[0.0] * RATE, [0.0] * (RATE - 1)],
        [[0.0] * RATE + [math.nan]],
        [[0.0] * RATE + [math.inf]],
    ],
    ids=["no-channel", "three-channels", "no-samples", "unequal", "nan", "infinity"],
)
def test_a_signal_of_the_wrong_shape_is_refused(meter, channels):
    with pytest.raises(ValueError):
        meter(channels)


@pytest.mark.parametrize("meter", [integrated_loudness, true_peak])
def test_silence_reads_minus_infinity(meter):
    assert meter([[0.0] * RATE]) == -math.inf


def test_a_signal_shorter_than_one_block_has_no_integrated_loudness():
    with pytest.raises(ValueError):
        integrated_loudness([[0.5] * (RATE * 4 // 10 - 1)])


@pytest.mark.parametrize("frequency", [997, 5000, 11025, 12000, 15000, 18000, 20000])
@pytest.mark.parametrize("degrees", [0.0, 33.0, 67.5, 90.0])
def test_true_peak_stays_within_tolerance_across_the_audio_band(frequency, degrees):
    length, fade, phase = RATE // 10, 480, math.radians(degrees)
    signal = [
        0.5 * min(1.0, n / fade, (length - 1 - n) / fade) * math.sin(2.0 * math.pi * frequency * n / RATE + phase)
        for n in range(length)
    ]
    published = 20.0 * math.log10(0.5)
    assert published - 0.4 <= true_peak([signal]) <= published + 0.2


# (frequency in Hz, width of the Gaussian envelope in samples): the narrower the envelope, the wider the
# spectrum, so each width is chosen to keep the burst's energy under Nyquist.
@pytest.mark.parametrize(
    "frequency, width", [(18000, 8), (20000, 8), (21000, 8), (21000, 16), (22000, 16), (22500, 32)]
)
def test_a_short_burst_near_the_top_of_the_band_stays_within_tolerance(frequency, width):
    # A burst has only a few crests, so unlike a steady tone it gives the sample peak no chance to land on one.
    for offset in range(8):
        for step in range(8):
            centre, phase = 100 + offset / 8, step * math.pi / 8

            def burst(t):
                envelope = 0.5 * math.exp(-0.5 * ((t - centre) / width) ** 2)
                return envelope * math.cos(2.0 * math.pi * frequency * (t - centre) / RATE + phase)

            # The peak of the continuous burst, found on a grid of a hundredth of a sample around its centre.
            expected = 20.0 * math.log10(max(abs(burst(centre + i / 100)) for i in range(-200, 201)))
            measured = true_peak([[burst(n) for n in range(200)]])
            assert expected - 0.4 <= measured <= expected + 0.2, (offset, step)


def read_without_skipping(channels, monkeypatch):
    with monkeypatch.context() as patch:
        # An unbounded filter gain makes every block loud enough to be examined.
        patch.setattr(TRUE_PEAK_MODULE, "_MAX_GAIN", math.inf)
        return true_peak(channels)


def test_skipping_quiet_blocks_gives_the_same_reading_as_examining_them_all(monkeypatch):
    # A lone sample sets the sample peak. The later tone has lower samples (0.495) but higher crests (0.7),
    # so a bound that skipped too much would miss it.
    tone = [0.7 * math.sin(math.pi * n / 2.0 + math.pi / 4.0) for n in range(600)]
    fade = [min(1.0, n / 100, (599 - n) / 100) for n in range(600)]
    channel = [0.6] + [0.0] * 2000 + [x * g for x, g in zip(tone, fade)] + [0.001] * 2000
    quiet = [0.001] * len(channel)
    for channels in ([channel], [quiet, channel], [channel, quiet]):
        assert true_peak(channels) == read_without_skipping(channels, monkeypatch)
    assert true_peak([channel]) == pytest.approx(20.0 * math.log10(0.7), abs=0.05)


def test_skipping_quiet_blocks_does_not_change_the_true_peak():
    quiet = [0.001] * 5000
    burst = [0.5, 0.5, -0.5, -0.5] * 8
    assert true_peak([quiet + burst + quiet]) == pytest.approx(true_peak([burst + quiet]), abs=0.05)
    # The second channel is wholly below the first one's peak and leaves the reading alone.
    assert true_peak([burst + quiet, quiet + quiet[:32]]) == true_peak([burst + quiet])
