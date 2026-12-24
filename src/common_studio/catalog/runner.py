"""The stage runner: run registered stages in order and skip only those whose inputs and outputs are unchanged.

A stage is skipped when all of these hold, otherwise it runs:

* its last execution for this recording passed with the same input hash;
* every declared output is the recorded one and its file still has its recorded hash;
* no stage registered before it has run since that execution. So a re-run invalidates everything after it, also when
  the run that caused it stopped part way.

The input hash covers the contents of the declared input files (an upstream output is declared as an input of the
stage that reads it), the score hash, the waivers, the stage's configuration, seed and asset hashes, and the project
version.

A run with no recording id (an ingest) works on a file that has no id yet, so its event names that file instead: the
event's input hash is the hash of the stage's **first declared input**, whatever else the stage declares (evidence,
settings). When there is no such file to hash, the event's input hash is None; a combined hash is never recorded in
its place. The full hash is still kept for the skip decision.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Optional, Union

from ..model import Waiver
from ..recording_id import parse_recording_id
from .db import FAILED, PASSED, Catalog

INPUT_HASH_SCHEMA = "common-studio/stage-input/1"
_DISTRIBUTION = "common-studio"

PathLike = Union[str, os.PathLike]


def project_version() -> str:
    """The project version: from ``pyproject.toml`` in a source checkout, else from the installed package."""
    pyproject = Path(__file__).resolve().parents[3] / "pyproject.toml"
    if pyproject.is_file():
        project = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {})
        if project.get("name") == _DISTRIBUTION:
            return project["version"]
    return importlib.metadata.version(_DISTRIBUTION)


@dataclass(frozen=True)
class StageContext:
    """What a stage is called with."""

    recording_id: Optional[str]
    inputs: tuple[Path, ...]
    outputs: tuple[Path, ...]
    config: Any
    seed: Optional[int]


@dataclass(frozen=True)
class RunResult:
    """``stage`` names the stage that failed and ``error`` holds what it raised; both are None when all passed."""

    passed: bool
    stage: Optional[str] = None
    ran: tuple[str, ...] = ()
    skipped: tuple[str, ...] = ()
    error: Optional[Exception] = None


@dataclass(frozen=True)
class _Stage:
    name: str
    func: Callable[[StageContext], object]
    inputs: tuple[Path, ...]
    outputs: tuple[Path, ...]
    config: str  # canonical JSON
    seed: Optional[int]
    assets: tuple[tuple[str, str], ...]


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _file_hash(path: Path) -> Optional[str]:
    """The sha256 of a file, or None when there is no readable file at the path."""
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            while block := handle.read(1 << 20):
                digest.update(block)
    except OSError:
        return None
    return digest.hexdigest()


def _absolute(path: Path) -> str:
    return os.path.abspath(path)


class StageRunner:
    """Stages run in the order they are registered. ``version`` defaults to the project version."""

    def __init__(self, catalog: Catalog, version: Optional[str] = None) -> None:
        self.catalog = catalog
        self.version = project_version() if version is None else version
        self._stages: list[_Stage] = []

    def register(self, name: str, func: Callable[[StageContext], object], inputs: Iterable[PathLike] = (),
                 outputs: Iterable[PathLike] = (), config: Optional[Mapping[str, Any]] = None,
                 seed: Optional[int] = None, assets: Optional[Mapping[str, str]] = None) -> None:
        """Add a stage. ``config`` is a JSON-able mapping and ``assets`` maps an asset's name to its sha256.

        The order of ``inputs`` matters for a stage run with no recording id: the first one is the file being
        ingested, and its hash is what the event records.
        """
        if not isinstance(name, str) or not name:
            raise ValueError("a stage has a name")
        if any(stage.name == name for stage in self._stages):
            raise ValueError(f"stage {name!r} is already registered")
        if not callable(func):
            raise TypeError(f"stage {name!r} needs a callable")
        if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
            raise TypeError("a seed is a whole number")
        stage = _Stage(name, func, tuple(Path(p) for p in inputs), tuple(Path(p) for p in outputs),
                       _canonical(None if config is None else dict(config)), seed,
                       tuple(sorted((assets or {}).items())))
        # A file has one producer: a second writer would leave the first stage's recorded hash never matching.
        taken = {_absolute(p) for other in self._stages for p in other.outputs + other.inputs}
        written = [_absolute(p) for p in stage.outputs]
        if len(set(written)) != len(written) or taken & set(written) \
                or set(written) & {_absolute(p) for p in stage.inputs}:
            raise ValueError(f"stage {name!r}: an output is a new file, not an input or another stage's file")
        self._stages.append(stage)

    def run(self, recording_id: Optional[str], score_hash: Optional[str] = None,
            waivers: Iterable[Waiver] = ()) -> RunResult:
        """Run or skip every stage in order, stopping at the first failure.

        A stage fails by raising, or when a declared input is missing before it or a declared output after it.
        Each execution appends one event. An interrupt is recorded as a failure and then raised again.
        """
        if recording_id is not None:
            parse_recording_id(recording_id)
        recorded_waivers = sorted(_canonical(w.to_dict()) for w in waivers)
        ran: list[str] = []
        skipped: list[str] = []
        upstream = 0  # the latest event id among the stages before this one
        for stage in self._stages:
            input_hashes = [_file_hash(p) for p in stage.inputs]
            state_hash = hashlib.sha256(_canonical({
                "schema": INPUT_HASH_SCHEMA,
                "inputs": input_hashes,
                "score": score_hash,
                "waivers": recorded_waivers,
                "config": stage.config,
                "seed": stage.seed,
                "assets": stage.assets,
                "version": self.version,
            }).encode("utf-8")).hexdigest()

            last = self.catalog.last_run(stage.name, recording_id)
            if (last is not None and last.verdict == PASSED and last.state_hash == state_hash
                    and last.id > upstream and None not in input_hashes and self._outputs_match(stage, last.outputs)):
                skipped.append(stage.name)
                upstream = last.id
                continue

            input_hash: Optional[str] = state_hash
            if recording_id is None:
                input_hash = input_hashes[0] if input_hashes else None
            ran.append(stage.name)
            try:
                outputs = self._execute(stage, recording_id)
            except BaseException as error:
                self.catalog.append_event(stage.name, recording_id, input_hash, FAILED, state_hash=state_hash)
                if not isinstance(error, Exception):
                    raise
                return RunResult(False, stage.name, tuple(ran), tuple(skipped), error)
            upstream = self.catalog.append_event(
                stage.name, recording_id, input_hash, PASSED, state_hash=state_hash, outputs=outputs).id
        return RunResult(True, None, tuple(ran), tuple(skipped))

    def _outputs_match(self, stage: _Stage, recorded: tuple[tuple[str, str], ...]) -> bool:
        return [name for name, _ in recorded] == [self.catalog.recorded_path(p) for p in stage.outputs] and all(
            _file_hash(path) == digest for path, (_, digest) in zip(stage.outputs, recorded))

    def _execute(self, stage: _Stage, recording_id: Optional[str]) -> list[tuple[str, str]]:
        """Call the stage and return the (recorded path, sha256) of each declared output."""
        for path in stage.inputs:
            if not path.is_file():
                raise FileNotFoundError(f"stage {stage.name!r}: input {path} is missing")
        stage.func(StageContext(recording_id, stage.inputs, stage.outputs, json.loads(stage.config), stage.seed))
        outputs = []
        for path in stage.outputs:
            digest = _file_hash(path)
            if digest is None:
                raise FileNotFoundError(f"stage {stage.name!r}: output {path} was not written")
            outputs.append((self.catalog.recorded_path(path), digest))
        return outputs
