"""Integrated loudness (ITU-R BS.1770) on 48 kHz signals generated here. No audio file is used.

``integrated_loudness(channels)`` takes one sample sequence per channel (one for mono, left and right for
stereo), at 48 kHz with full scale at 1.0, and returns LUFS.
"""

import cmath
import math

import pytest

from common_studio.audio import integrated_loudness

RATE = 48000
TOLERANCE = 0.1  # LU


def amplitude(dbfs: float) -> float:
    return 10.0 ** (dbfs / 20.0)


def sine(frequency: int, seconds: float, dbfs: float = 0.0) -> list[float]:
    """A sine of whole-number frequency. One second holds whole cycles, so it is computed once and repeated."""
    peak = amplitude(dbfs)
    second = [peak * math.sin(2.0 * math.pi * frequency * n / RATE) for n in range(RATE)]
    length = round(seconds * RATE)
    return (second * (length // RATE + 1))[:length]


def tones(*segments: tuple[float, float]) -> list[float]:
    """Consecutive 1000 Hz tones, each given as (seconds, peak level in dBFS)."""
    signal: list[float] = []
    for seconds, dbfs in segments:
        signal += sine(1000, seconds, dbfs)
    return signal


# EBU Tech 3341, signals 1 to 5: the same 1000 Hz tone in phase on both channels, with its published value.
TECH_3341 = {
    1: ([(20, -23.0)], -23.0),
    2: ([(20, -33.0)], -33.0),
    3: ([(10, -36.0), (60, -23.0), (10, -36.0)], -23.0),
    4: ([(10, -72.0), (10, -36.0), (60, -23.0), (10, -36.0), (10, -72.0)], -23.0),
    5: ([(20, -26.0), (20.1, -20.0), (20, -26.0)], -23.0),
}


@pytest.mark.parametrize("number", sorted(TECH_3341))
def test_tech_3341_signal_reads_its_published_value(number):
    segments, published = TECH_3341[number]
    channel = tones(*segments)
    assert integrated_loudness([channel, list(channel)]) == pytest.approx(published, abs=TOLERANCE)


def test_full_scale_997_hz_sine_in_a_mono_signal_reads_minus_3_01():
    assert integrated_loudness([sine(997, 20)]) == pytest.approx(-3.01, abs=TOLERANCE)


@pytest.mark.parametrize("side", [0, 1], ids=["left", "right"])
def test_full_scale_997_hz_sine_in_one_channel_of_stereo_reads_minus_3_01(side):
    channels = [[0.0] * (20 * RATE), [0.0] * (20 * RATE)]
    channels[side] = sine(997, 20)
    assert integrated_loudness(channels) == pytest.approx(-3.01, abs=TOLERANCE)


# The two K-weighting filters at 48 kHz, as BS.1770 tabulates them: (b, a).
SHELF = ((1.53512485958697, -2.69169618940638, 1.19839281085285), (1.0, -1.69065929318241, 0.73248077421585))
HIGH_PASS = ((1.0, -2.0, 1.0), (1.0, -1.99004745483398, 0.99007225036621))


def defined_loudness(frequency: int, dbfs: float) -> float:
    """The loudness the definition gives a steady sine in one channel."""
    z = cmath.exp(-2j * math.pi * frequency / RATE)
    gain = 1.0
    for b, a in (SHELF, HIGH_PASS):
        gain *= abs((b[0] + b[1] * z + b[2] * z * z) / (a[0] + a[1] * z + a[2] * z * z))
    return -0.691 + 10.0 * math.log10((amplitude(dbfs) * gain) ** 2 / 2.0)


@pytest.mark.parametrize("frequency", [40, 100, 2000, 10000])
def test_k_weighting_shapes_the_reading_across_frequencies(frequency):
    measured = integrated_loudness([sine(frequency, 10, -20.0)])
    assert measured == pytest.approx(defined_loudness(frequency, -20.0), abs=TOLERANCE)


def test_blocks_under_the_absolute_gate_do_not_lower_the_relative_gate():
    # Without the absolute gate, the long silence would pull the relative threshold under the -38 dBFS tone.
    channel = tones((20, -23.0), (5, -38.0)) + [0.0] * (100 * RATE)
    assert integrated_loudness([channel, list(channel)]) == pytest.approx(-23.0, abs=TOLERANCE)
