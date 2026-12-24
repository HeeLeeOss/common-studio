"""The signal shape the meters accept."""

from __future__ import annotations

import math
from collections.abc import Sequence

SAMPLE_RATE = 48000
"""The only sample rate the meters are defined for here, in Hz."""


def require_signal(channels: Sequence[Sequence[float]]) -> None:
    """Refuse anything but one or two non-empty channels of equal length holding finite samples."""
    if len(channels) not in (1, 2):
        raise ValueError(f"expected 1 channel (mono) or 2 (stereo), got {len(channels)}")
    length = len(channels[0])
    if length == 0:
        raise ValueError("the signal has no samples")
    if any(len(channel) != length for channel in channels):
        raise ValueError("the channels differ in length")
    # A NaN compares false with everything, so a meter would pass over it and report a plausible number.
    if not all(all(map(math.isfinite, channel)) for channel in channels):
        raise ValueError("the signal holds a sample that is not finite")
