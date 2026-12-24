"""True peak on 48 kHz signals generated here: EBU Tech 3341 signals 15 to 19. No audio file is used.

``true_peak(channels)`` takes one sample sequence per channel (one for mono, left and right for stereo), at
48 kHz with full scale at 1.0, and returns the highest true peak of any channel in dBTP.
"""

import math

import pytest

from common_studio.audio import true_peak

RATE = 48000
FADE = 480  # 10 ms in and out, so that an abrupt start or end adds no peak of its own


def sine(divisor: int, peak: float, degrees: float) -> list[float]:
    """Half a second of a sine at RATE / divisor Hz with the given amplitude and starting phase."""
    length = RATE // 2
    phase = math.radians(degrees)
    return [
        peak * min(1.0, n / FADE, (length - 1 - n) / FADE) * math.sin(2.0 * math.pi * n / divisor + phase)
        for n in range(length)
    ]


# number: (rate divisor, amplitude, phase in degrees, published true peak in dBTP)
TECH_3341 = {
    15: (4, 0.50, 0.0, -6.0),
    16: (4, 0.50, 45.0, -6.0),
    17: (6, 0.50, 60.0, -6.0),
    18: (8, 0.50, 67.5, -6.0),
    19: (4, 1.41, 45.0, 3.0),
}


def assert_within_tolerance(measured: float, published: float) -> None:
    assert published - 0.4 <= measured <= published + 0.2


@pytest.mark.parametrize("number", sorted(TECH_3341))
def test_tech_3341_signal_reads_its_published_value_in_stereo(number):
    divisor, peak, degrees, published = TECH_3341[number]
    channel = sine(divisor, peak, degrees)
    assert_within_tolerance(true_peak([channel, list(channel)]), published)


@pytest.mark.parametrize("number", sorted(TECH_3341))
def test_tech_3341_signal_reads_its_published_value_in_mono(number):
    divisor, peak, degrees, published = TECH_3341[number]
    assert_within_tolerance(true_peak([sine(divisor, peak, degrees)]), published)


@pytest.mark.parametrize("side", [0, 1], ids=["left", "right"])
def test_the_louder_channel_sets_the_true_peak(side):
    channels = [sine(4, 0.10, 45.0), sine(4, 0.10, 45.0)]
    channels[side] = sine(4, 0.50, 45.0)
    assert_within_tolerance(true_peak(channels), -6.0)
