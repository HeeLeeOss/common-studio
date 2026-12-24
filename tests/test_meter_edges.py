"""What the meters do at their edges, and the true-peak tolerance across the audio band."""

import math

import pytest

from common_studio.audio import integrated_loudness, true_peak

RATE = 48000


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


def test_skipping_quiet_blocks_does_not_change_the_true_peak():
    quiet = [0.001] * 5000
    burst = [0.5, 0.5, -0.5, -0.5] * 8
    assert true_peak([quiet + burst + quiet]) == pytest.approx(true_peak([burst + quiet]), abs=0.05)
    # The second channel is wholly below the first one's peak and leaves the reading alone.
    assert true_peak([burst + quiet, quiet + quiet[:32]]) == true_peak([burst + quiet])
