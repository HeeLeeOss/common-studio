"""Mixing: stem gain, EQ, sidechain ducking and stereo width, in pure Python.

Each function takes 48 kHz signals as the meters do (one sample sequence per channel, full scale 1.0) and returns new
lists. None of them clips: a result may go beyond full scale, which is for the stage that writes or masters it.
"""

from .ducking import DuckingConfig, apply_ducking
from .eq import EqConfig, apply_eq
from .gain import GainConfig, apply_gain
from .width import WidthConfig, apply_width

__all__ = [
    "DuckingConfig", "EqConfig", "GainConfig", "WidthConfig", "apply_ducking", "apply_eq", "apply_gain", "apply_width",
]
