"""The certificate beside the main cases. Credentials here are made up and put together from pieces."""

import json
from pathlib import Path

import pytest

from common_studio.certificate import SCHEMA, CertificateRefused, scan, write_certificate
from common_studio.checks import CheckResult, StageResult
from common_studio.environment import environment_record
from common_studio.ingest.fixture_evidence import evidence

FILLER = "aB3dE5gH7jK9mN1pQ2rS4tU6vW8xY0zA" * 3


def release(tmp_path):
    folder = tmp_path / "release"
    folder.mkdir()
    for name in ("master.wav", "melody.wav", "performance.mid"):
        (folder / name).write_bytes(name.encode())
    return {
        "recording_id": "fixture-etude--plain", "evidence": evidence("abc"), "assets": [],
        "configuration": {"seed": 1}, "environment": environment_record(),
        "results": [StageResult("pre-render-check", "fixture-etude--plain", "pass",
                                (CheckResult("voicing", "warn"),))],
        "master": folder / "master.wav", "stems": {"melody": folder / "melody.wav"},
        "midi": folder / "performance.mid",
    }


@pytest.mark.parametrize("text, kind", [
    ("path:/home/someone/a", "absolute-path"),
    ('"/srv/takes"', "absolute-path"),
    ("\\Users\\someone\\a", "absolute-path"),
    ("C:takes\\a", "absolute-path"),
    ("$HOME/takes", "absolute-path"),
    ("%USERPROFILE%\\takes", "absolute-path"),
    ("smb://nas/music", "absolute-path"),
    ("~", "home-path"),
    ("..", "climbing-path"),
    ("https%3A%2F%2Fsomeone%3Amade-up%40example.org", "url-credentials"),
    ("https://example.org/?next=1&amp;" + "token=made-up", "url-token"),
    ("x_" + "gh" + "s_" + FILLER[:36], "token"),
    ("sk" + "-proj-" + FILLER[:40], "token"),
    ("hf" + "_" + FILLER[:34], "token"),
    ("---- BEGIN SSH2 ENCRYPTED " + "PRIVATE KEY ----", "private-key"),
])
def test_further_forms_are_found(text, kind):
    assert kind in {found.kind for found in scan([text])}


@pytest.mark.parametrize("text", [
    "C#/E, B♭/D and G/B", "km/h", "a / b", "task-" + FILLER[:40], "?page=2", "Ratio 3:1/2", "1/4 beat",
    "main, Oct  1 2025 12:00:00", "tags/v3.12.7:0b05ead",
])
def test_ordinary_text_is_not_mistaken(text):
    assert scan({"note": text}) == []


def test_the_scan_never_repeats_what_it_found():
    token = "gl" + "pat-" + FILLER[:20]
    assert token not in repr(scan({token: {"/home/someone": token}}))
    assert "someone" not in repr(scan({"/home/someone": 1}))


@pytest.mark.parametrize("change", [
    {"results": []},
    {"results": [StageResult("post-master-verify", "fixture-etude--plain", "blocked",
                             (CheckResult("loudness", "block"),))]},
    {"stems": {}},
    {"recording_id": "Not An Id"},
    {"configuration": {"seed": True}},
    {"configuration": {"seed": 1, "gain": float("nan")}},
    {"configuration": {"seed": 1, 2: 3}},
])
def test_a_release_that_cannot_be_cleared_is_refused(tmp_path, change):
    arguments = {**release(tmp_path), **change}
    with pytest.raises(CertificateRefused):
        write_certificate(tmp_path / "release", **arguments)
    assert not (tmp_path / "release" / "provenance.json").exists()


@pytest.mark.parametrize("which", ["master", "midi"])
def test_a_file_that_is_really_somewhere_else_is_refused(tmp_path, monkeypatch, which):
    """A link inside the release that leads out of it. What ``resolve`` answers for a link is stood in for here, so
    that the test runs the same where links may not be made."""
    arguments = release(tmp_path)
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"elsewhere")
    inside = tmp_path / "release" / "link.bin"
    inside.write_bytes(b"looks like a release file")
    real = Path.resolve

    def resolve(path, strict=False):
        return real(outside if path == inside else path, strict)

    monkeypatch.setattr(Path, "resolve", resolve)
    with pytest.raises(CertificateRefused):
        write_certificate(tmp_path / "release", **{**arguments, which: inside})
    assert not (tmp_path / "release" / "provenance.json").exists()


def test_the_same_release_gives_the_same_bytes_and_no_stray_files(tmp_path):
    arguments = release(tmp_path)
    first = write_certificate(tmp_path / "release", **arguments).read_bytes()
    assert write_certificate(tmp_path / "release", **arguments).read_bytes() == first
    assert sorted(p.name for p in (tmp_path / "release").iterdir()) == [
        "master.wav", "melody.wav", "performance.mid", "provenance.json"]
    assert json.loads(first)["outputs"]["master"]["file"] == "master.wav"


def test_the_schema_uses_only_words_the_checker_knows():
    known = {"$schema", "title", "type", "const", "enum", "required", "properties", "additionalProperties",
             "minProperties", "items", "minItems", "minLength", "pattern", "allOf", "if", "then"}

    def walk(schema):
        if not isinstance(schema, dict):
            return
        assert set(schema) <= known, set(schema) - known
        for part in [*schema.get("properties", {}).values(), *schema.get("allOf", ())]:
            walk(part)
        for word in ("items", "if", "then", "additionalProperties"):
            walk(schema.get(word))

    walk(SCHEMA)
    json.dumps(SCHEMA)
