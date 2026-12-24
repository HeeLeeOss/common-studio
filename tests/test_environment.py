"""The environment record: what a render ran on, as platform, sys and the project give it.

``environment_record()`` returns a record with the attributes ``operating_system``, ``architecture``,
``python_implementation``, ``python_version``, ``python_build`` and ``project_version``.
"""

import platform
import tomllib
from pathlib import Path

import pytest

from common_studio import environment
from common_studio.environment import environment_record

ROOT = Path(__file__).resolve().parent.parent
FIELDS = (
    "operating_system", "architecture", "python_implementation", "python_version", "python_build", "project_version",
)


@pytest.mark.parametrize("field", FIELDS)
def test_each_field_is_non_empty(field):
    value = getattr(environment_record(), field)
    assert value
    assert str(value).strip()


def test_the_fields_are_what_the_interpreter_reports():
    record = environment_record()
    assert platform.system() in record.operating_system
    assert platform.machine() in record.architecture
    assert record.python_implementation.lower() == platform.python_implementation().lower()
    assert record.python_version == platform.python_version()
    for part in platform.python_build():
        assert part in str(record.python_build)


def test_the_project_version_is_the_one_in_pyproject():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert environment_record().project_version == project["version"]


@pytest.mark.parametrize(
    "pyproject", [None, '[project]\nname = "another-project"\nversion = "9.9.9"\n'], ids=["absent", "another-project"]
)
def test_outside_the_source_tree_the_version_is_the_installed_distributions(pyproject, tmp_path, monkeypatch):
    # The module looks two directories above its own for pyproject.toml.
    if pyproject is not None:
        (tmp_path / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    monkeypatch.setattr(environment, "__file__", str(tmp_path / "lib" / "common_studio" / "environment.py"))
    asked = []

    def installed_version(name):
        asked.append(name)
        return "1.2.3"

    monkeypatch.setattr(environment.importlib.metadata, "version", installed_version)
    assert environment_record().project_version == "1.2.3"
    assert asked == ["common-studio"]
