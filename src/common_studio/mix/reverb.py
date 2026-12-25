"""Convolution reverb: give a signal the sound of a space, described by an impulse response.

**Formula.** With ``x`` a channel of the signal (silent after its end), ``h`` the impulse response and ``mix`` from 0 to
1:

    wet[n] = sum over k of h[k] * x[n - k]
    y[n]   = (1 - mix) * x[n] + mix * wet[n]        for 0 <= n < len(x) + len(h) - 1

So the result is ``len(h) - 1`` samples longer than the signal: the tail is kept, whatever ``mix`` is. Every channel is
convolved on its own with the one impulse response, so nothing of one channel, rounding error included, reaches
another. The response is not rescaled, so its own level sets how loud the
wet signal is, and nothing is clipped.

**Parameter.** ``mix``, no unit: 0 is the dry signal only (nothing changes, apart from the silent tail), 1 the wet
signal only.

**Impulse responses.** One enters only through the asset manifest (``common_studio.assets``), which refuses one whose
licence or record does not meet the policy. The file is UTF-8 text: lines starting with ``#`` are comments, blank lines
are ignored and every other line is one sample value, from ``-MAX_RESPONSE_SAMPLE`` to ``MAX_RESPONSE_SAMPLE``. There
are at most ``MAX_RESPONSE_SAMPLES`` of them (10 seconds), which bounds the size of the transforms and the memory they
take.

**Sample rate.** Everything here is 48 kHz. A file may say its rate with a comment line ``# sample_rate: 48000``, and one
that says any other rate is refused. A file that says nothing is taken to be at 48 kHz. The signal is a list of samples
and carries no rate, so giving one at 48 kHz is the caller's part.

**Refusals.** ``ValueError`` for a file that is not such a response, for a signal of the wrong shape, and for levels so
large that the result would not be finite.

**Method.** The convolution is done with this module's own FFT, block by block (overlap-add), so its cost grows with the
length of the signal and only slowly with the length of the response.
"""

from __future__ import annotations

import cmath
import math
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Mapping, Union

from ..assets import load_asset
from ..audio.signal import SAMPLE_RATE, require_signal

MAX_RESPONSE_SAMPLE = 16.0  # 24 dB over full scale: far above any real response, far below any overflow
MAX_RESPONSE_SAMPLES = 10 * SAMPLE_RATE
_SMALLEST_FFT = 1024
_DECLARED_RATE = re.compile(r"#\s*sample_rate\s*:(.*)", re.IGNORECASE)


@dataclass(frozen=True)
class ReverbConfig:
    mix: float

    def __post_init__(self) -> None:
        value = self.mix
        # The range is compared before converting, so a huge int is refused and NaN fails both comparisons.
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise ValueError(f"mix must be a number from 0 to 1, not {value!r}")
        object.__setattr__(self, "mix", float(value))

    @classmethod
    def from_dict(cls, settings: Mapping[str, Any]) -> "ReverbConfig":
        if not isinstance(settings, Mapping) or set(settings) != {"mix"}:
            raise ValueError("a reverb configuration is an object with the one key 'mix'")
        return cls(settings["mix"])


def _twiddles(size: int) -> list[complex]:
    # Each factor is computed on its own: building one from the last would let the rounding error grow.
    return [cmath.exp(-2j * math.pi * k / size) for k in range(size // 2)]


def _fft(values: list[complex], twiddles: Sequence[complex]) -> None:
    """The discrete Fourier transform of ``values``, in place. Their number is a power of two (radix-2)."""
    size = len(values)
    swapped = 0
    for i in range(1, size):  # put the values in bit-reversed order
        bit = size >> 1
        while swapped & bit:
            swapped ^= bit
            bit >>= 1
        swapped |= bit
        if i < swapped:
            values[i], values[swapped] = values[swapped], values[i]
    half = 1
    while half < size:
        step = size // (2 * half)
        factors = twiddles[::step]
        for start in range(0, size, 2 * half):
            middle = start + half
            upper = values[start:middle]
            lower = [value * factor for value, factor in zip(values[middle:middle + half], factors)]
            values[start:middle] = [a + b for a, b in zip(upper, lower)]
            values[middle:middle + half] = [a - b for a, b in zip(upper, lower)]
        half *= 2


def _convolve(channels: Sequence[Sequence[float]], response: Sequence[float]) -> list[list[float]]:
    """Each channel convolved with the response, by overlap-add."""
    size = _SMALLEST_FFT
    while size < 2 * len(response):
        size *= 2
    block = size - len(response) + 1  # the most signal whose convolution fits in one transform
    twiddles = _twiddles(size)
    spectrum = [complex(value) for value in response] + [0j] * (size - len(response))
    _fft(spectrum, twiddles)

    # One transform per channel. Two real channels could share one, but each would then pick up the other's rounding
    # error, and a silent channel beside a loud one would no longer be silent.
    result = []
    for channel in channels:
        out = [0.0] * (len(channel) + len(response) - 1)
        for start in range(0, len(channel), block):
            part = channel[start:start + block]
            if not any(part):
                continue  # silence adds nothing, and stays exactly silent
            values = [complex(value) for value in part] + [0j] * (size - len(part))
            _fft(values, twiddles)
            # The inverse transform is the conjugate of the transform of the conjugate, divided by the size. The result
            # here is real, so the last conjugation changes nothing that is kept.
            values = [(a * b).conjugate() for a, b in zip(values, spectrum)]
            _fft(values, twiddles)
            for i in range(len(part) + len(response) - 1):
                out[start + i] += values[i].real / size
        result.append(out)
    return result


def _response(data: bytes) -> list[float]:
    values = []
    for number, line in enumerate(data.decode("utf-8").splitlines(), start=1):
        declared = _DECLARED_RATE.match(line)
        if declared and declared[1].strip() != str(SAMPLE_RATE):
            raise ValueError(f"impulse response line {number}: the sample rate must be {SAMPLE_RATE} Hz")
        if not line.strip() or line.startswith("#"):
            continue
        value = float(line)
        if not abs(value) <= MAX_RESPONSE_SAMPLE:  # NaN fails the comparison too
            raise ValueError(f"impulse response line {number}: a sample must be from -{MAX_RESPONSE_SAMPLE:g} "
                             f"to {MAX_RESPONSE_SAMPLE:g}")
        if len(values) >= MAX_RESPONSE_SAMPLES:
            raise ValueError(f"the impulse response is longer than {MAX_RESPONSE_SAMPLES} samples")
        values.append(value)
    if not values:
        raise ValueError("the impulse response holds no sample")
    return values


def apply_reverb(
    channels: Sequence[Sequence[float]],
    manifest_path: Union[str, "os.PathLike[str]"],
    impulse: str,
    config: ReverbConfig,
) -> list[list[float]]:
    """Reverberate a mono or stereo 48 kHz signal. ``impulse`` is the response's ``path`` in the manifest.

    Raises ``AssetRefused`` for a response the manifest loader refuses, and ``ValueError`` as the module
    documentation says. The signal given is not changed.
    """
    response = _response(load_asset(manifest_path, impulse).data)
    require_signal(channels)
    tail = [0.0] * (len(response) - 1)
    dry = [list(channel) + tail for channel in channels]
    if not config.mix:
        return dry
    wet = _convolve(channels, response)
    keep = 1.0 - config.mix
    result = [[keep * d + config.mix * w for d, w in zip(plain, heard)] for plain, heard in zip(dry, wet)]
    # The signal's samples are finite but unbounded, so their sums can still overflow.
    if not all(all(map(math.isfinite, channel)) for channel in result):
        raise ValueError("the signal is too loud to reverberate: the result would not be finite")
    return result
