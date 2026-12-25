"""The mastering configuration.

=================  =====================================================  =========
key                meaning                                                default
=================  =====================================================  =========
``target_lufs``    integrated loudness of the master, in LUFS             required
``ceiling_dbtp``   highest true peak the master may have, in dBTP         required
=================  =====================================================  =========

Both are numbers from ``-LIMIT_DB`` to ``LIMIT_DB``. Anything else, an unknown or missing key included, is refused
with ``ValueError``.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Mapping

LIMIT_DB = 200.0  # far outside any real level; it keeps the gain arithmetic finite


@dataclass(frozen=True)
class MasterConfig:
    target_lufs: float
    ceiling_dbtp: float

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            # The range is compared before converting, so a huge int is refused and NaN fails both comparisons.
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not -LIMIT_DB <= value <= LIMIT_DB:
                raise ValueError(f"{field.name} must be a number from {-LIMIT_DB} to {LIMIT_DB}, not {value!r}")
            object.__setattr__(self, field.name, float(value))

    @classmethod
    def from_dict(cls, settings: Mapping[str, Any]) -> "MasterConfig":
        if not isinstance(settings, Mapping):
            raise ValueError("a mastering configuration is an object")
        known = [field.name for field in fields(cls)]
        unknown = sorted(repr(key) for key in settings if key not in known)
        if unknown:
            raise ValueError(f"unknown configuration key: {', '.join(unknown)}")
        missing = [key for key in known if key not in settings]
        if missing:
            raise ValueError(f"the configuration lacks: {', '.join(missing)}")
        return cls(**settings)
