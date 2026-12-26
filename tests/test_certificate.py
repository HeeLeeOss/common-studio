"""AC-27: the clearance certificate. The fixture release is built from small files generated in a temporary folder.

Interface these tests expect from ``common_studio.certificate``:

* ``write_certificate(release_dir, *, recording_id, evidence, assets, configuration, environment, results, master,
  stems, midi)`` writes ``release_dir/provenance.json`` and returns its path. ``evidence`` holds the ``composition``,
  ``edition`` and ``lyrics`` records, ``assets`` is a sequence of ``common_studio.assets.Asset``, ``configuration``
  is the merged configuration as plain data, with its ``seed``, ``environment`` is an ``EnvironmentRecord``,
  ``results`` is a sequence of ``common_studio.checks.StageResult``, ``master`` and ``midi`` are paths and ``stems``
  maps each part's name to a path, all three inside ``release_dir``.
* The certificate is a JSON object with ``schema`` (text), ``recording_id``, ``evidence``, ``assets`` (a list of
  objects with ``path``, ``source``, ``licence``, ``checked_at``, ``checker``, ``sha256`` and, where there is one,
  ``basis`` and ``attribution``), ``configuration``, ``environment``, ``results`` (each result's ``to_dict()``, so
  its waivers come with it) and ``outputs``: ``{"master": F, "midi": F, "stems": {name: F}}``, where ``F`` is
  ``{"file": path relative to release_dir with "/", "sha256": ...}``.
* ``validate_certificate(document)`` returns the problems a certificate has against the schema, empty when none.
* ``CertificateRefused`` is raised, and nothing is written, when the certificate cannot be issued.
"""

import copy
import hashlib
import json
from dataclasses import asdict, replace

import pytest

from common_studio import Arrangement, BeatGrid, Note, Part
from common_studio.assets import load_asset
from common_studio.certificate import CertificateRefused, validate_certificate, write_certificate
from common_studio.checks import CheckResult, StageResult, run_stage, waive
from common_studio.environment import environment_record
from common_studio.ingest.fixture_evidence import evidence
from common_studio.perform import PerformanceConfig, midi_bytes, perform

from samples import arrangement

RECORDING = "fixture-etude--plain"
REASON = "The clash is the point of this bar."
ATTRIBUTION = {"creator": "a-named-person", "notice": "Test room by a-named-person, CC-BY-4.0.", "modified": True}
BASIS = "Dedicated in writing to the public domain worldwide by its sole author (placeholder citation)."
ITEMS = ("schema", "recording_id", "evidence", "assets", "configuration", "environment", "results", "outputs")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def fixture_assets(folder):
    """Three generated assets: one under CC0, one public domain with a basis and one that needs attribution."""
    folder.mkdir()
    entries = []
    for name, licence, extra in (("tick.txt", "CC0-1.0", {}), ("pipe.txt", "public-domain", {"basis": BASIS}),
                                 ("room.txt", "CC-BY-4.0", {"attribution": ATTRIBUTION})):
        data = f"generated test asset {name}\n0.0\n0.5\n".encode()
        (folder / name).write_bytes(data)
        entries.append({"path": name, "sha256": sha256(data), "source": "authored: a-named-person",
                        "licence": licence, "checked_at": "2026-12-23", "checker": "a-named-person", **extra})
    manifest = folder / "manifest.json"
    manifest.write_text(json.dumps(entries), encoding="utf-8")
    return [load_asset(manifest, entry["path"]) for entry in entries]


def clashing_but_waived():
    low = Part("bass", (Note(0, 48, 4, 80),))
    high = Part("melody", (Note(0, 61, 4, 80),))
    waived = waive(Arrangement("fixture-etude", "plain", (low, high), BeatGrid(4, 4)), "harmony-clash", REASON,
                   by="a-named-person")
    return run_stage(waived)


def release(tmp_path):
    """The arguments of ``write_certificate`` for a small release, all of them accepted."""
    folder = tmp_path / "release"
    (folder / "stems").mkdir(parents=True)
    master = folder / "master.wav"
    master.write_bytes(b"generated master")
    stems = {}
    for name in ("melody", "bass"):
        stems[name] = folder / "stems" / f"{name}.wav"
        stems[name].write_bytes(f"generated stem of {name}".encode())
    config = PerformanceConfig.from_dict({"melody": "melody", "tempo": 96, "tonic": 62, "seed": 11})
    midi = folder / "performance.mid"
    midi.write_bytes(midi_bytes(perform(arrangement(), config)))
    verified = StageResult("post-master-verify", RECORDING, "pass", (CheckResult("loudness", "block"),))
    return {
        "release_dir": folder, "recording_id": RECORDING, "evidence": evidence("abc"),
        "assets": fixture_assets(tmp_path / "assets"), "configuration": config.to_dict(),
        "environment": environment_record(), "results": [clashing_but_waived(), verified],
        "master": master, "stems": stems, "midi": midi,
    }


def write(arguments):
    arguments = dict(arguments)
    return write_certificate(arguments.pop("release_dir"), **arguments)


def certificate(tmp_path):
    arguments = release(tmp_path)
    path = write(arguments)
    return arguments, json.loads(path.read_text(encoding="utf-8"))


def snapshot(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def refused(arguments):
    before = snapshot(arguments["release_dir"])
    with pytest.raises(CertificateRefused):
        write(arguments)
    assert snapshot(arguments["release_dir"]) == before


def test_the_certificate_is_provenance_json_in_the_release_folder_and_fits_the_schema(tmp_path):
    arguments = release(tmp_path)
    path = write(arguments)
    assert path == arguments["release_dir"] / "provenance.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    assert set(ITEMS) <= set(document)
    assert document["recording_id"] == RECORDING
    assert isinstance(document["schema"], str) and document["schema"]
    assert not validate_certificate(document)


def test_it_records_the_three_evidence_records(tmp_path):
    arguments, document = certificate(tmp_path)
    assert document["evidence"] == arguments["evidence"]
    assert set(document["evidence"]) == {"composition", "edition", "lyrics"}


def test_it_records_every_asset_with_what_its_licence_asks_for(tmp_path):
    arguments, document = certificate(tmp_path)
    recorded = {entry["path"]: entry for entry in document["assets"]}
    assert sorted(recorded) == ["pipe.txt", "room.txt", "tick.txt"]
    for asset in arguments["assets"]:
        for field in ("source", "licence", "checked_at", "checker", "sha256"):
            assert recorded[asset.path][field] == getattr(asset, field)
    assert recorded["pipe.txt"]["basis"] == BASIS
    assert recorded["tick.txt"].get("basis") is None
    assert recorded["room.txt"]["attribution"] == ATTRIBUTION
    assert recorded["tick.txt"].get("attribution") is None


def test_it_records_the_merged_configuration_with_its_seed_and_the_environment(tmp_path):
    arguments, document = certificate(tmp_path)
    assert document["configuration"] == arguments["configuration"]
    assert document["configuration"]["seed"] == 11
    assert document["environment"] == asdict(arguments["environment"])


def test_it_records_every_result_with_its_waivers(tmp_path):
    arguments, document = certificate(tmp_path)
    assert document["results"] == [result.to_dict() for result in arguments["results"]]
    waivers = [waiver for result in document["results"] for waiver in result["waivers"]]
    assert [waiver["reason"] for waiver in waivers] == [REASON]


def test_it_records_the_hash_of_the_master_each_stem_and_the_midi_file(tmp_path):
    arguments, document = certificate(tmp_path)
    folder, outputs = arguments["release_dir"], document["outputs"]
    expected = {"master": arguments["master"], "midi": arguments["midi"]}
    for name, path in expected.items():
        assert outputs[name] == {"file": path.relative_to(folder).as_posix(), "sha256": sha256(path.read_bytes())}
    assert outputs["stems"] == {
        name: {"file": f"stems/{name}.wav", "sha256": sha256(path.read_bytes())}
        for name, path in arguments["stems"].items()
    }


@pytest.mark.parametrize("attribution", [None, {**ATTRIBUTION, "creator": " "}, {**ATTRIBUTION, "notice": ""}, {}])
def test_an_attribution_only_asset_without_attribution_is_refused(tmp_path, attribution):
    arguments = release(tmp_path)
    arguments["assets"] = [
        replace(a, attribution=attribution) if a.licence == "CC-BY-4.0" else a for a in arguments["assets"]
    ]
    refused(arguments)


@pytest.mark.parametrize("record", ["composition", "edition", "lyrics"])
def test_a_release_with_a_missing_or_incomplete_evidence_record_is_refused(tmp_path, record):
    arguments = release(tmp_path)
    complete = arguments["evidence"]
    arguments["evidence"] = {name: value for name, value in complete.items() if name != record}
    refused(arguments)
    arguments["evidence"] = {**complete, record: {**complete[record], "checker": ""}}
    refused(arguments)


def test_a_configuration_without_its_seed_is_refused(tmp_path):
    arguments = release(tmp_path)
    del arguments["configuration"]["seed"]
    refused(arguments)


@pytest.mark.parametrize("which", ["master", "midi", "stem"])
def test_a_release_file_that_is_missing_or_outside_the_release_is_refused(tmp_path, which):
    arguments = release(tmp_path)
    outside = tmp_path / "elsewhere.bin"
    outside.write_bytes(b"not part of the release")
    for path in (arguments["release_dir"] / "absent.bin", outside):
        changed = dict(arguments)
        if which == "stem":
            changed["stems"] = {**arguments["stems"], "bass": path}
        else:
            changed[which] = path
        refused(changed)


def test_the_schema_notices_every_missing_item(tmp_path):
    _, document = certificate(tmp_path)

    def broken(change):
        other = copy.deepcopy(document)
        change(other)
        return validate_certificate(other)

    for item in ITEMS:
        assert broken(lambda d: d.pop(item)), item
    for record in ("composition", "edition", "lyrics"):
        assert broken(lambda d: d["evidence"].pop(record)), record
    for field in ("source", "licence", "checked_at", "checker", "sha256"):
        assert broken(lambda d: d["assets"][0].pop(field)), field
    assert broken(lambda d: next(a for a in d["assets"] if a["path"] == "room.txt").pop("attribution"))
    assert broken(lambda d: d["configuration"].pop("seed"))
    assert broken(lambda d: d["environment"].pop("python_version"))
    for output in ("master", "midi", "stems"):
        assert broken(lambda d: d["outputs"].pop(output)), output
    assert broken(lambda d: d["outputs"]["master"].update(sha256="0" * 63))
    assert broken(lambda d: d["outputs"]["stems"]["bass"].pop("sha256"))
