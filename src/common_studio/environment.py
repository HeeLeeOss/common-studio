"""The environment record: what a render ran on.

A byte-identical re-render is only expected in the same environment, so two records are equal exactly
when every field is. Every field is a string, so a record reads back from JSON unchanged.
"""

from __future__ import annotations

import importlib.metadata
import platform
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

_DISTRIBUTION = "common-studio"
_UNKNOWN = "unknown"  # platform gives an empty string for what it cannot determine


@dataclass(frozen=True)
class EnvironmentRecord:
    operating_system: str
    architecture: str
    python_implementation: str
    python_version: str
    python_build: str
    project_version: str


def _project_version() -> str:
    """The version in the source tree's pyproject.toml, or that of the installed distribution.

    The source tree comes first: the metadata of an editable install keeps the version it was installed at.
    """
    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    if pyproject.is_file():
        project = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {})
        if project.get("name") == _DISTRIBUTION:
            return project["version"]
    return importlib.metadata.version(_DISTRIBUTION)


def environment_record() -> EnvironmentRecord:
    """The environment of the running interpreter."""
    return EnvironmentRecord(
        operating_system=f"{platform.system() or sys.platform} {platform.release()}".strip(),
        architecture=platform.machine() or _UNKNOWN,
        python_implementation=platform.python_implementation() or sys.implementation.name,
        python_version=platform.python_version(),
        python_build=" ".join(platform.python_build()).strip() or _UNKNOWN,
        project_version=_project_version(),
    )
