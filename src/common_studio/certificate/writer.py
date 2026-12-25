"""The certificate writer.

``write_certificate`` either writes a whole ``provenance.json`` into the release folder or raises
``CertificateRefused`` and leaves the folder, and any certificate already in it, as they were. It refuses:

* a recording id that is not one;
* a missing or incomplete ``composition``, ``edition`` or ``lyrics`` evidence record;
* an asset that does not meet the manifest rules of ``common_studio.assets``, among them a licence that asks for
  attribution without ``creator``, ``notice`` and ``modified``, or whose bytes do not have its ``sha256``;
* a configuration that is not plain JSON data or lacks its whole-number ``seed``;
* no results, or a result whose verdict is ``blocked``;
* a master, stem or MIDI file that is missing or outside the release folder, or no stem at all;
* a credential or machine-specific path anywhere in the certificate (see ``scanner``);
* anything else that does not fit ``schema.SCHEMA``.

The messages say where the problem is and do not repeat the values, which may be the secret that was caught.

The certificate lists the assets, results and files it is given. It cannot know of one that was left out, so the caller
passes all of them. Output files are recorded relative to the release folder, with the SHA-256 of their bytes now. The
same arguments and files give the same certificate, byte for byte.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any, Mapping, Sequence, Union

from ..assets import Asset, AssetRefused, _check_attribution, _check_fields
from ..checks import StageResult
from ..environment import EnvironmentRecord
from ..ingest.evidence import check_evidence
from ..ingest.sources import RECORDS
from ..recording_id import parse_recording_id
from .scanner import scan
from .schema import CERTIFICATE_SCHEMA_ID, validate_certificate

CERTIFICATE_NAME = "provenance.json"

PathLike = Union[str, os.PathLike]


class CertificateRefused(Exception):
    """The certificate cannot be issued. Nothing was written."""


def _plain(value: Any, what: str) -> Any:
    """A copy of ``value`` as JSON will hold it."""
    def names_are_text(item: Any) -> None:
        if isinstance(item, Mapping):
            if not all(isinstance(name, str) for name in item):
                raise CertificateRefused(f"{what} has a name that is not text")
            for inner in item.values():
                names_are_text(inner)
        elif isinstance(item, (list, tuple)):
            for inner in item:
                names_are_text(inner)

    try:
        names_are_text(value)
        text = json.dumps(value, allow_nan=False, ensure_ascii=False)
        text.encode("utf-8")  # a lone surrogate cannot be written
        return json.loads(text)
    except (TypeError, ValueError, RecursionError):
        raise CertificateRefused(f"{what} is not plain JSON data") from None


def _asset(asset: Asset, number: int) -> dict[str, Any]:
    """The record of one asset, held to the same rules the loader applies."""
    entry: dict[str, Any] = {
        name: getattr(asset, name) for name in ("path", "source", "licence", "checked_at", "checker", "sha256")
    }
    if asset.basis is not None:
        entry["basis"] = asset.basis
    attribution = None if asset.attribution is None else dict(asset.attribution)
    try:
        _check_fields(asset.path, entry)
        checked = _check_attribution(asset.path, asset.licence, attribution)
    except (AssetRefused, TypeError, AttributeError):
        raise CertificateRefused(
            f"asset {number} does not meet the asset licence policy: a field or its attribution is missing or wrong"
        ) from None
    if hashlib.sha256(asset.data).hexdigest() != asset.sha256:
        raise CertificateRefused(f"asset {number}: its bytes do not have its sha256")
    if checked is not None:
        entry["attribution"] = dict(checked)
    return entry


def _output(path: PathLike, folder: Path, what: str) -> dict[str, str]:
    try:
        resolved = Path(path).resolve()
        if not resolved.is_relative_to(folder) or not resolved.is_file() or resolved == folder / CERTIFICATE_NAME:
            raise CertificateRefused(f"{what} is not a file of the release folder")
        with open(resolved, "rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
    except OSError:
        raise CertificateRefused(f"{what} cannot be read") from None
    return {"file": resolved.relative_to(folder).as_posix(), "sha256": digest}


def _write_whole(path: Path, data: bytes) -> None:
    """Put ``data`` at ``path`` in one step, so a failure leaves no part of a certificate."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".provenance-")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)


def write_certificate(
    release_dir: PathLike,
    *,
    recording_id: str,
    evidence: Mapping[str, Any],
    assets: Sequence[Asset],
    configuration: Mapping[str, Any],
    environment: EnvironmentRecord,
    results: Sequence[StageResult],
    master: PathLike,
    stems: Mapping[str, PathLike],
    midi: PathLike,
) -> Path:
    """Write ``release_dir/provenance.json`` and return its path, or raise ``CertificateRefused``."""
    try:
        parse_recording_id(recording_id)
    except (ValueError, TypeError):
        raise CertificateRefused("the recording id is not one") from None

    incomplete = check_evidence(evidence)
    if incomplete:
        named = ", ".join(name for name in RECORDS if name in incomplete)
        raise CertificateRefused(f"the evidence is missing or incomplete for: {named}")

    folder = Path(release_dir).resolve()
    if not folder.is_dir():
        raise CertificateRefused("the release folder does not exist")

    document = {
        "schema": CERTIFICATE_SCHEMA_ID,
        "recording_id": recording_id,
        "evidence": {name: evidence[name] for name in RECORDS},
        "assets": [_asset(asset, number) for number, asset in enumerate(assets, 1)],
        "configuration": configuration,
        "environment": asdict(environment),
        "results": [result.to_dict() for result in results],
        "outputs": {
            "master": _output(master, folder, "the master"),
            "midi": _output(midi, folder, "the MIDI file"),
            "stems": {name: _output(path, folder, f"stem {number}")
                      for number, (name, path) in enumerate(stems.items(), 1)},
        },
    }
    document = _plain(document, "the certificate")

    # The scan comes first: nothing below may quote a value that has not been through it.
    found = scan(document)
    if found:
        raise CertificateRefused("the certificate would publish what it must not: "
                                 + "; ".join(f"{item.kind} at {item.where}" for item in found))
    problems = validate_certificate(document)
    if problems:
        raise CertificateRefused("the certificate does not fit its schema: " + "; ".join(problems))

    text = json.dumps(document, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    path = Path(release_dir) / CERTIFICATE_NAME
    try:
        _write_whole(path, text.encode("utf-8"))
    except OSError:
        raise CertificateRefused("the certificate could not be written") from None
    return path
