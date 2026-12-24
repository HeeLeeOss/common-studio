"""The asset manifest and the loader through which every instrument, sample and impulse response enters a render.

This module follows the asset licence policy, ``policy/sourcing-and-asset-licence-policy.md``: the entry fields of
section 6, the allowed licences of section 7.1 and the refusals of section 7.2.

A manifest is a UTF-8 JSON file holding a list of entries. Each entry names its file with ``path``, written with ``/``
and relative to the manifest's folder, and has ``sha256``, ``source``, ``licence``, ``checked_at`` and ``checker``.
``public-domain`` also needs ``basis``, and a licence that asks for attribution needs ``attribution``: ``creator`` and
``notice`` as text and ``modified`` as true or false.

``load_asset`` returns the bytes it hashed, so render code uses ``Asset.data`` and does not open the file again. The
certificate writer reads ``Asset.attribution``. Anything that cannot be shown to meet the policy raises
``AssetRefused`` (section 2, the rule of doubt).

Released under the Unlicense.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Any, Mapping

from .ingest.evidence import _NOT_A_PERSON, _check_source

# The one place the allowed set is written: policy/sourcing-and-asset-licence-policy.md, section 7.1.
# Identifiers match exactly. Every licence not listed here is refused. Change the policy first (section 10).
_NO_ATTRIBUTION = frozenset({"public-domain", "CC0-1.0", "Unlicense"})
# These ask for a notice to travel with copies, so the entry must hold it.
_ATTRIBUTION = frozenset({"MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "ISC", "Zlib", "CC-BY-4.0"})
ALLOWED_LICENCES = _NO_ATTRIBUTION | _ATTRIBUTION

_REQUIRED = ("sha256", "source", "licence", "checked_at", "checker")


class AssetRefused(Exception):
    """An asset may not be used. ``entry`` is the path asked for and ``reason`` says why."""

    def __init__(self, entry: str, reason: str) -> None:
        super().__init__(f"asset {entry} refused: {reason}")
        self.entry = entry
        self.reason = reason


@dataclass(frozen=True)
class Asset:
    """An asset that passed the loader, with the bytes that were checked and its manifest record."""

    path: str
    data: bytes
    sha256: str
    source: str
    licence: str
    checked_at: str
    checker: str
    basis: str | None = None
    attribution: Mapping[str, Any] | None = None


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    # A repeated key would let a later "licence" silently replace the one a reviewer read.
    found: dict[str, Any] = {}
    for key, value in pairs:
        if key in found:
            raise ValueError(f"the key {key!r} is repeated")
        found[key] = value
    return found


def _find_entry(manifest_path: Path, path: str) -> dict[str, Any]:
    try:
        entries = json.loads(manifest_path.read_bytes().decode("utf-8"), object_pairs_hook=_unique_keys)
    except (OSError, ValueError, RecursionError) as error:
        raise AssetRefused(path, f"the manifest cannot be read: {error}") from error
    if not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        raise AssetRefused(path, "the manifest is not a list of entries")
    matches = [entry for entry in entries if entry.get("path") == path]
    if not matches:
        raise AssetRefused(path, "it has no entry in the manifest")
    if len(matches) > 1:
        raise AssetRefused(path, "the manifest lists it more than once")
    return matches[0]


def _check_fields(path: str, entry: Mapping[str, Any]) -> None:
    for field in _REQUIRED:
        value = entry.get(field)
        if _blank(value):
            raise AssetRefused(path, f"{field} is missing or blank")
        if not isinstance(value, str):
            raise AssetRefused(path, f"{field} must be text")

    licence = entry["licence"]
    if licence not in ALLOWED_LICENCES:
        raise AssetRefused(path, f"licence {licence!r} is not in the allowed set of policy section 7.1")

    checked_at = entry["checked_at"]
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", checked_at):
            raise ValueError
        _dt.date.fromisoformat(checked_at)
    except ValueError:
        raise AssetRefused(path, "checked_at must be a UTC date written YYYY-MM-DD") from None

    if _NOT_A_PERSON.search(entry["checker"].strip()):
        raise AssetRefused(path, "checker must name a real person, not a tool, a bot or 'unknown'")
    problems = _check_source(entry["source"])
    if problems:
        raise AssetRefused(path, "; ".join(problems))

    basis = entry.get("basis")
    if licence == "public-domain" and _blank(basis):
        raise AssetRefused(path, "basis is required for public-domain and is missing or blank")
    if basis is not None and not isinstance(basis, str):
        raise AssetRefused(path, "basis must be text")


def _check_attribution(path: str, licence: str, attribution: Any) -> Mapping[str, Any] | None:
    if attribution is None:
        if licence in _ATTRIBUTION:
            raise AssetRefused(path, f"attribution is required for {licence} and is missing")
        return None
    if not isinstance(attribution, dict):
        raise AssetRefused(path, "attribution must hold creator, notice and modified")
    for part in ("creator", "notice"):
        value = attribution.get(part)
        if not isinstance(value, str) or not value.strip():
            raise AssetRefused(path, f"attribution {part} is missing or blank")
    if not isinstance(attribution.get("modified"), bool):
        raise AssetRefused(path, "attribution modified must be true or false")
    return MappingProxyType({part: attribution[part] for part in ("creator", "notice", "modified")})


def _read_file(path: str, folder: Path) -> bytes:
    parts = PurePosixPath(path).parts
    if not parts or PurePosixPath(path).is_absolute() or ".." in parts or "\\" in path or ":" in path:
        raise AssetRefused(path, "path must be relative to the manifest's folder and stay inside it")
    try:
        root = folder.resolve()
        target = Path(os.path.realpath(root.joinpath(*parts)))
        if not target.is_relative_to(root):
            raise AssetRefused(path, "path leads outside the manifest's folder")
        if not target.is_file():
            raise AssetRefused(path, "the listed file does not exist or is not a regular file")
        return target.read_bytes()
    except (OSError, ValueError) as error:
        raise AssetRefused(path, f"the file cannot be read: {error}") from error


def load_asset(manifest_path: str | os.PathLike[str], path: str) -> Asset:
    """Load the asset listed as ``path`` in the manifest, or raise ``AssetRefused``."""
    manifest_path = Path(manifest_path)
    entry = _find_entry(manifest_path, path)
    _check_fields(path, entry)
    attribution = _check_attribution(path, entry["licence"], entry.get("attribution"))
    data = _read_file(path, manifest_path.parent)
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise AssetRefused(path, "the file's bytes do not match its sha256")
    return Asset(
        path=path,
        data=data,
        sha256=entry["sha256"],
        source=entry["source"],
        licence=entry["licence"],
        checked_at=entry["checked_at"],
        checker=entry["checker"],
        basis=entry.get("basis"),
        attribution=attribution,
    )
