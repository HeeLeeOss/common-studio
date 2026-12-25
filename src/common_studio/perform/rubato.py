"""Rubato: a seeded tempo curve that the whole ensemble follows.

Parameter, under ``effects`` in the configuration:

``effects["rubato"]["sway"]``
    The furthest, in beats, that the curve may move any moment from where it was, from 0 (no rubato, the default) to
    ``MAX_RUBATO_SWAY`` (a quarter of a beat). Above the maximum, below 0, not a number, or any other parameter name:
    ``ValueError``.

Each bar gets its own curve. The bar lines stay put, so no bar gets longer or shorter and nothing moves into another
bar. Between them a moment is pushed later or pulled earlier, most at the middle of the bar, which makes the tempo
change steadily across the bar: easing then pressing on when later, the reverse when earlier. The seed and the bar's
number pick the direction and a depth from half of ``sway`` to all of it.

Every part is moved by the same curve, the melody too whatever ``melody_exempt`` says, because a tempo belongs to
everyone playing. Starts and ends are both mapped through it, so notes that started or touched together still do. Time
never runs backwards. To keep it so, a bar of one beat sways by no more than ``MAX_RUBATO_SWAY / 2`` (an eighth of a
beat), whatever is asked. Pitches, velocities and the base tempo are not changed.
"""

from __future__ import annotations

import random
from dataclasses import replace
from fractions import Fraction

from .config import PerformanceConfig, _number
from .model import Performance, warp

MAX_RUBATO_SWAY = Fraction(1, 4)  # beats
_STEPS = 1000


def _sway(config: PerformanceConfig) -> Fraction:
    parameters = config.effects.get("rubato", {})
    unknown = sorted(set(parameters) - {"sway"})
    if unknown:
        raise ValueError(f"effects.rubato takes only sway, not: {', '.join(map(repr, unknown))}")
    value = _number(parameters.get("sway", 0), "effects.rubato.sway", 0, MAX_RUBATO_SWAY)
    return Fraction(str(value))


def rubato(performance: Performance, config: PerformanceConfig) -> Performance:
    sway = _sway(config)
    if not sway:
        return performance
    per_bar = performance.beats_per_bar
    reach = min(sway, per_bar * MAX_RUBATO_SWAY / 2)  # the curve's slope stays at least a half

    def position(at: Fraction) -> Fraction:
        bar, inside = divmod(at, per_bar)
        stream = random.Random(f"rubato:{config.seed}:{bar}")
        depth = stream.choice((-1, 1)) * Fraction(stream.randint(_STEPS // 2, _STEPS), _STEPS)
        return at + depth * reach * 4 * inside * (per_bar - inside) / per_bar**2

    parts = tuple(replace(p, notes=tuple(warp(n, position) for n in p.notes)) for p in performance.parts)
    return replace(performance, parts=parts)
