"""The meter uses only the standard library and the project's own modules, and the project declares no dependency."""

import ast
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIO = ROOT / "src" / "common_studio" / "audio"


def imported_roots(path: Path) -> set[str]:
    """The top-level names of every absolute import in ``path``. A relative import is the project's own."""
    roots = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def test_the_meter_imports_only_the_standard_library_and_the_project():
    modules = sorted(AUDIO.rglob("*.py"))
    assert modules, "there is no meter under src/common_studio/audio/"
    allowed = set(sys.stdlib_module_names) | {"common_studio"}
    for module in modules:
        assert imported_roots(module) <= allowed, f"{module.name} imports from outside the project"


def test_the_project_still_declares_no_runtime_dependency():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert (AUDIO / "__init__.py").is_file()
    assert project["dependencies"] == []
    assert project["requires-python"] == ">=3.11"
