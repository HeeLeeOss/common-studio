"""The performance configuration, kept apart from the score representation.

Keys read by ``PerformanceConfig.from_dict``:

=================  ============================================================================  =========
key                meaning                                                                       default
=================  ============================================================================  =========
``melody``         name of the melody part                                                       required
``tempo``          base tempo in beats per minute, ``MIN_TEMPO`` to ``MAX_TEMPO``                required
``tonic``          MIDI note number of the tonic, as in ``common_studio.tuning``                 required
``seed``           whole number, 0 to ``MAX_SEED``, for effects that use randomness              0
``melody_exempt``  whether swing, groove, accent, desync, fills and chord roll skip the melody   true
``swing``          amount from 0 (none) to 1                                                     0
``groove``         amount from 0 (none) to 1                                                     0
``accent``         amount from 0 (none) to 1                                                     0
``effects``        parameters of the later slots, ``{slot name: {parameter: value}}``            empty
=================  ============================================================================  =========

``effects`` lets a later effect module take its own parameters without any change here. This module checks only that
each key is a later slot and that the values are plain JSON data; the effect checks its own names and maxima.

The effects added that way, each described with its maximum in its own module:

* ``effects.rubato.sway``: see ``common_studio.perform.rubato`` (``MAX_RUBATO_SWAY``).
* ``effects.desync.spread_ms``: see ``common_studio.perform.desync`` (``MAX_DESYNC_MS``).
* ``effects.fills.notes``: see ``common_studio.perform.fills`` (``MAX_FILL_NOTES``).
* ``effects.chord_roll.spread``: see ``common_studio.perform.chord_roll`` (``MAX_ROLL_SPREAD``).
* ``effects.traits.<part>``: see ``common_studio.perform.traits`` (``MAX_PUSH`` and the other maxima there).

Each is neutral by default, which changes nothing. Desync, fills and chord roll follow ``melody_exempt``; rubato moves
every part, the melody too, and traits apply to each part named, the melody too.

Anything wrong, including an unknown key, is refused with ``ValueError``. Whether ``melody`` names a part of the
arrangement is checked by ``perform``, which is the first place both are known.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, fields
from typing import Any, Iterator, Mapping

MIN_TEMPO = 4  # the slowest whole tempo whose microseconds per beat fit the three bytes of a MIDI tempo event
MAX_TEMPO = 1000
MAX_SEED = 2**63 - 1  # not negative: ``random.Random`` gives a seed and its negation the same sequence

AMOUNTS = ("swing", "groove", "accent")
LATER_SLOTS = ("rubato", "desync", "fills", "chord_roll", "traits")


class _ReadOnly(Mapping):
    """A mapping with no way to change it, which unlike ``MappingProxyType`` can still be copied and pickled."""

    def __init__(self, items: dict) -> None:
        self._items = items

    def __getitem__(self, key: str) -> Any:
        return self._items[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)


def _number(value: Any, what: str, low: float, high: float) -> float:
    # The range is tested before converting, so a huge int is refused here and NaN fails both comparisons.
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ValueError(f"{what} must be a number from {low} to {high}, not {value!r}")
    return float(value) + 0.0  # one spelling for 1 and 1.0, and for 0 and -0.0


def _whole(value: Any, what: str, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= high:
        raise ValueError(f"{what} must be a whole number from 0 to {high}, not {value!r}")
    return value


def _freeze(value: Any, what: str) -> Any:
    """A read-only copy of plain JSON data, with one spelling for each number."""
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise ValueError(f"{what}: names are text")
        return _ReadOnly({key: _freeze(item, f"{what}.{key}") for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item, what) for item in value)
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return int(value) if value.is_integer() else value
    raise ValueError(f"{what} is not plain JSON data: {value!r}")


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def _effects(value: Any) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ValueError("effects is an object of {slot name: parameters}")
    unknown = sorted(repr(name) for name in value if name not in LATER_SLOTS)
    if unknown:
        raise ValueError(f"effects names no such slot: {', '.join(unknown)}; the slots are {', '.join(LATER_SLOTS)}")
    for name, parameters in value.items():
        if not isinstance(parameters, Mapping):
            raise ValueError(f"effects.{name} is an object of parameters")
    # An empty entry means the same as no entry, so it is dropped to keep one merged form.
    return _freeze({name: parameters for name, parameters in value.items() if parameters}, "effects")


@dataclass(frozen=True)
class PerformanceConfig:
    """How to perform an arrangement. Every value is checked and normalised when the object is built."""

    melody: str
    tempo: float
    tonic: int
    seed: int = 0
    melody_exempt: bool = True
    swing: float = 0.0
    groove: float = 0.0
    accent: float = 0.0
    effects: Mapping[str, Any] = field(default_factory=dict, hash=False)

    def __post_init__(self) -> None:
        if not isinstance(self.melody, str) or not self.melody.strip():
            raise ValueError("melody is the name of a part")
        if not isinstance(self.melody_exempt, bool):
            raise ValueError("melody_exempt is true or false")
        checked: dict[str, Any] = {
            "tempo": _number(self.tempo, "tempo", MIN_TEMPO, MAX_TEMPO),
            "tonic": _whole(self.tonic, "tonic", 127),
            "seed": _whole(self.seed, "seed", MAX_SEED),
            "effects": _effects(self.effects),
        }
        for name in AMOUNTS:
            checked[name] = _number(getattr(self, name), name, 0, 1)
        for name, value in checked.items():
            object.__setattr__(self, name, value)

    @classmethod
    def from_dict(cls, settings: Mapping[str, Any]) -> "PerformanceConfig":
        if not isinstance(settings, Mapping):
            raise ValueError("a performance configuration is an object")
        known = {f.name for f in fields(cls)}
        unknown = sorted(repr(key) for key in settings if key not in known)
        if unknown:
            raise ValueError(f"unknown configuration key: {', '.join(unknown)}")
        missing = [key for key in ("melody", "tempo", "tonic") if key not in settings]
        if missing:
            raise ValueError(f"the configuration lacks: {', '.join(missing)}")
        return cls(**settings)

    def to_dict(self) -> dict[str, Any]:
        """The merged configuration: every setting, defaults included, as plain data."""
        return {f.name: _thaw(getattr(self, f.name)) for f in fields(self)}

    def canonical_json(self) -> str:
        """The one text form of the merged configuration, for hashing and for the certificate."""
        return json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
