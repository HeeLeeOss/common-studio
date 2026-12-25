"""Sidechain ducking: turn one signal down while another is sounding, for example the backing under a lead.

**Formula.** With gains in dB and ``n`` counted in samples at 48 kHz:

* The sidechain is *active* at ``n`` when any of its channels has ``|sidechain| > 10 ** (threshold_db / 20)`` at ``n``
  or within the ``HOLD_MS`` ms before it. The hold keeps a wave's zero crossings from reading as silence.
* The wanted gain is ``w[n] = -reduction_db`` when active and 0 otherwise.
* The gain follows it: ``g[n] = w[n] + (g[n-1] - w[n]) * exp(-1 / (48000 * t / 1000))``, starting from ``g = 0``,
  where ``t`` is ``attack_ms`` while the gain is going down and ``release_ms`` while it is coming back.
* ``y[n] = x[n] * 10 ** (g[n] / 20)``, with the same ``g[n]`` for every channel.

``attack_ms`` and ``release_ms`` are time constants: after that long the gain has covered about 63 % of the way, in dB.
The release starts ``HOLD_MS`` after the sidechain falls under the threshold. There is no look-ahead.

**Parameters.**

* ``threshold_db``: in dBFS (dB relative to full scale), from ``MIN_THRESHOLD_DB`` to ``MAX_THRESHOLD_DB``.
* ``reduction_db``: how far the signal is turned down, in dB, from 0 (nothing changes) to ``MAX_REDUCTION_DB``.
* ``attack_ms``: in ms, from ``MIN_ATTACK_MS`` to ``MAX_ATTACK_MS``.
* ``release_ms``: in ms, from ``MIN_RELEASE_MS`` to ``MAX_RELEASE_MS``.

The signal and the sidechain are each mono or stereo and must be of one length.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from ..audio.signal import SAMPLE_RATE, require_signal
from ._config import RangedConfig

MIN_THRESHOLD_DB = -60.0
MAX_THRESHOLD_DB = 0.0
MAX_REDUCTION_DB = 36.0
MIN_ATTACK_MS = 0.1
MAX_ATTACK_MS = 500.0
MIN_RELEASE_MS = 1.0
MAX_RELEASE_MS = 2000.0
HOLD_MS = 10.0  # covers half a cycle down to 50 Hz
_NEGLIGIBLE_DB = 1e-12


@dataclass(frozen=True)
class DuckingConfig(RangedConfig):
    threshold_db: float
    reduction_db: float
    attack_ms: float
    release_ms: float
    RANGES = {
        "threshold_db": (MIN_THRESHOLD_DB, MAX_THRESHOLD_DB),
        "reduction_db": (0.0, MAX_REDUCTION_DB),
        "attack_ms": (MIN_ATTACK_MS, MAX_ATTACK_MS),
        "release_ms": (MIN_RELEASE_MS, MAX_RELEASE_MS),
    }


def _step(milliseconds: float) -> float:
    return math.exp(-1000.0 / (milliseconds * SAMPLE_RATE))


def _gains(sidechain: Sequence[Sequence[float]], config: DuckingConfig) -> list[float]:
    """The amplitude factor at every sample."""
    threshold = 10.0 ** (config.threshold_db / 20.0)
    attack, release = _step(config.attack_ms), _step(config.release_ms)
    hold = round(HOLD_MS * SAMPLE_RATE / 1000.0)
    held = 0
    gain = 0.0  # dB
    gains = []
    for frame in zip(*sidechain):
        if max(map(abs, frame)) > threshold:
            held = hold + 1
        wanted = -config.reduction_db if held else 0.0
        if held:
            held -= 1
        gain = wanted + (gain - wanted) * (attack if wanted < gain else release)
        if -_NEGLIGIBLE_DB < gain < 0.0 and not wanted:
            gain = 0.0
        gains.append(10.0 ** (gain / 20.0))
    return gains


def apply_ducking(
    channels: Sequence[Sequence[float]], sidechain: Sequence[Sequence[float]], config: DuckingConfig
) -> list[list[float]]:
    require_signal(channels)
    require_signal(sidechain)
    if len(channels[0]) != len(sidechain[0]):
        raise ValueError("the signal and the sidechain differ in length")
    gains = _gains(sidechain, config)
    return [[sample * gain for sample, gain in zip(channel, gains)] for channel in channels]
