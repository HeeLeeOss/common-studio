"""The catalogue file: opening and migrating it, and appending to and reading the event log.

The catalogue is one SQLite file in WAL mode (SQLite keeps ``-wal`` and ``-shm`` files beside it while it is open).
The schema version is the file's ``user_version``; a new, empty or version-0 file is migrated on opening.

A catalogue may be shared, so it holds no absolute path: see ``Catalog.recorded_path``.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional, Sequence, Union

from .migrations import MIGRATIONS

PASSED = "passed"
FAILED = "failed"


class CatalogError(Exception):
    """The file cannot be used as a catalogue by this code."""


@dataclass(frozen=True)
class Event:
    """One stage execution. ``finished_at`` is ISO 8601 text in UTC; ``recording_id`` is None when not yet known.

    ``input_hash`` is None only for an event with no recording id whose stage had no input file to hash.
    """

    id: int
    stage: str
    recording_id: Optional[str]
    input_hash: Optional[str]
    verdict: str
    finished_at: str

    @property
    def passed(self) -> bool:
        return self.verdict == PASSED


@dataclass(frozen=True)
class LastRun:
    """What the runner needs from a stage's latest execution to decide whether to skip it."""

    id: int
    verdict: str
    state_hash: str
    outputs: tuple[tuple[str, str], ...]  # (recorded path, sha256), in the declared order


_EVENT_COLUMNS = "id, stage, recording_id, input_hash, verdict, finished_at"


def _statements(script: str) -> Iterator[str]:
    """Split a script into statements. ``executescript`` is not used: it commits the open transaction first."""
    pending = ""
    for piece in script.split(";"):
        pending += piece + ";"
        if sqlite3.complete_statement(pending):
            yield pending
            pending = ""
    if pending.strip("; \t\r\n"):
        yield pending


class Catalog:
    """Create or open the catalogue at ``path`` and bring it up to date."""

    def __init__(self, path: Union[str, os.PathLike],
                 migrations: Sequence[tuple[int, str]] = MIGRATIONS) -> None:
        if [number for number, _ in migrations] != list(range(1, len(migrations) + 1)):
            raise ValueError("migrations are numbered 1, 2, 3 ... in order")
        self._folder = Path(os.path.abspath(path)).parent
        self._db = sqlite3.connect(path, isolation_level=None)  # transactions are begun explicitly
        try:
            self._open(path, migrations)
        except BaseException:
            self._db.close()
            raise

    def _version(self) -> int:
        return self._db.execute("PRAGMA user_version").fetchone()[0]

    def _open(self, path: Union[str, os.PathLike], migrations: Sequence[tuple[int, str]]) -> None:
        latest = len(migrations)
        found = self._version()
        if found > latest:  # checked before anything is changed
            raise CatalogError(f"{os.fspath(path)}: schema version {found} is newer than this code's {latest}")
        mode = self._db.execute("PRAGMA journal_mode=WAL").fetchone()[0]
        if mode.lower() != "wal":
            raise CatalogError(f"{os.fspath(path)}: the catalogue needs WAL mode, SQLite gave {mode!r}")
        self._db.execute("PRAGMA foreign_keys=ON")
        if found == latest:
            return
        with self._transaction():
            # Read the version again under the write lock: another process may have migrated the file meanwhile.
            for number, script in migrations[self._version():]:
                for statement in _statements(script):
                    self._db.execute(statement)
                self._db.execute(f"PRAGMA user_version = {int(number)}")

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> "Catalog":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def recorded_path(self, path: Union[str, os.PathLike]) -> str:
        """How an output file is written down: relative to the catalogue's folder, with ``/`` separators.

        A file outside that folder is written as its name alone, so that no directory above the catalogue (a home
        directory holds the user's name) gets into the file.
        """
        absolute = Path(os.path.abspath(path))
        try:
            return absolute.relative_to(self._folder).as_posix()
        except ValueError:
            return absolute.name

    def append_event(self, stage: str, recording_id: Optional[str], input_hash: Optional[str], verdict: str, *,
                     state_hash: Optional[str] = None,
                     outputs: Sequence[tuple[str, str]] = ()) -> Event:
        """Append one event, finished now. ``state_hash`` (default: ``input_hash``) is what a later skip compares."""
        finished_at = datetime.now(timezone.utc).isoformat()
        with self._transaction():
            event_id = self._db.execute(
                "INSERT INTO event (stage, recording_id, input_hash, state_hash, verdict, finished_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (stage, recording_id, input_hash, state_hash or input_hash, verdict, finished_at),
            ).lastrowid
            self._db.executemany(
                "INSERT INTO event_output (event_id, position, path, sha256) VALUES (?, ?, ?, ?)",
                [(event_id, position, path, digest) for position, (path, digest) in enumerate(outputs)],
            )
        return Event(event_id, stage, recording_id, input_hash, verdict, finished_at)

    def events(self, recording_id: Optional[str] = None) -> list[Event]:
        """Events in the order they were appended: all of them, or with an id those of that recording."""
        where, args = ("", ()) if recording_id is None else (" WHERE recording_id = ?", (recording_id,))
        rows = self._db.execute(f"SELECT {_EVENT_COLUMNS} FROM event{where} ORDER BY id", args)
        return [Event(*row) for row in rows]

    def last_run(self, stage: str, recording_id: Optional[str]) -> Optional[LastRun]:
        """The latest execution of a stage for a recording (``None``: the runs with no id)."""
        row = self._db.execute(
            "SELECT id, verdict, state_hash FROM event WHERE stage = ? AND recording_id IS ? ORDER BY id DESC LIMIT 1",
            (stage, recording_id),
        ).fetchone()
        if row is None:
            return None
        outputs = self._db.execute(
            "SELECT path, sha256 FROM event_output WHERE event_id = ? ORDER BY position", (row[0],)).fetchall()
        return LastRun(*row, tuple(outputs))
