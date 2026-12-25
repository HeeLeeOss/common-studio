"""What the mixing configurations share: every key is required, and every value has a range."""

from __future__ import annotations

from dataclasses import fields
from typing import Any, Mapping


class RangedConfig:
    """A base for frozen dataclasses of numbers. ``RANGES`` gives each field its lowest and highest value."""

    RANGES: dict[str, tuple[float, float]] = {}

    def __post_init__(self) -> None:
        for name, (low, high) in self.RANGES.items():
            value = getattr(self, name)
            # The range is compared before converting, so a huge int is refused and NaN fails both comparisons.
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError(f"{name} must be a number from {low} to {high}, not {value!r}")
            object.__setattr__(self, name, float(value))

    @classmethod
    def from_dict(cls, settings: Mapping[str, Any]):
        if not isinstance(settings, Mapping):
            raise ValueError("a mixing configuration is an object")
        known = [field.name for field in fields(cls)]
        unknown = sorted(repr(key) for key in settings if key not in known)
        if unknown:
            raise ValueError(f"unknown configuration key: {', '.join(unknown)}")
        missing = [key for key in known if key not in settings]
        if missing:
            raise ValueError(f"the configuration lacks: {', '.join(missing)}")
        return cls(**settings)
