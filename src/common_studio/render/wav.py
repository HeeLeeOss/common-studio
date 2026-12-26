"""The WAV writer: mono, 48 kHz, 24-bit PCM, through the standard ``wave`` module.

The same samples always give the same bytes: the file holds a plain header and the samples, no time or name.
"""

from __future__ import annotations

import sys
import wave
from array import array
from os import PathLike
from typing import Sequence, Union

from ..audio import SAMPLE_RATE

_FULL_SCALE = 2**23 - 1
_BLOCK = 1 << 16  # samples converted together, to keep the working copies small


def _pcm24(samples: Sequence[float]) -> bytearray:
    """Little-endian 24-bit samples from fractions of full scale, which must lie from -1 to 1."""
    words = array("i", [round(value * _FULL_SCALE) for value in samples])
    if sys.byteorder == "big":
        words.byteswap()
    data = bytearray(words.tobytes())
    del data[3::words.itemsize]  # the top byte of each 32-bit word only repeats the sign
    return data


def write_wav(path: Union[str, PathLike], samples: Sequence[float]) -> None:
    """Write one channel of samples, full scale 1.0, to ``path``."""
    with open(path, "wb") as handle, wave.open(handle, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(3)
        out.setframerate(SAMPLE_RATE)
        out.setnframes(len(samples))
        for start in range(0, len(samples), _BLOCK):
            out.writeframesraw(_pcm24(samples[start:start + _BLOCK]))
