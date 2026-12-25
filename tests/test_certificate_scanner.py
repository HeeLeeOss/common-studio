"""AC-29: the certificate holds no credential and no machine-specific path.

Interface these tests expect from ``common_studio.certificate`` (beside what ``test_certificate.py`` describes):

* ``scan(value)`` looks through plain JSON data, the names in it as well as the values, and returns what it finds,
  empty when the data is clean.
* ``write_certificate`` runs it over the whole certificate first. When it finds something it raises
  ``CertificateRefused``, writes nothing, and does not repeat a credential in the message.

Every credential below is made up. Each is put together from pieces, so that no whole one stands in this file.
"""

import hashlib
import json

import pytest

from common_studio.assets import load_asset
from common_studio.certificate import CertificateRefused, scan, write_certificate
from common_studio.checks import CheckResult, Finding, StageResult
from common_studio.environment import environment_record
from common_studio.ingest.fixture_evidence import evidence

RECORDING = "fixture-etude--plain"
LETTERS = "aB3dE5gH7jK9mN1pQ2rS4tU6vW8xY0zA"  # 32 made-up characters


def made_up(length):
    return (LETTERS * 4)[:length]


PRIVATE_KEYS = [
    "-----BEGIN " + kind + "-----\n" + made_up(64) + "\n-----END " + kind + "-----"
    for kind in ("PRIVATE KEY", "RSA PRIVATE KEY", "EC PRIVATE KEY", "OPENSSH PRIVATE KEY",
                 "ENCRYPTED PRIVATE KEY", "PGP PRIVATE KEY BLOCK")
]
TOKENS = [
    "gh" + "p_" + made_up(36),
    "github" + "_pat_" + made_up(22) + "_" + made_up(59),
    "gl" + "pat-" + made_up(20),
    "AK" + "IA" + "Q3EXAMPLE7MADEUP",
    "AI" + "za" + made_up(35),
    "xo" + "xb-" + "123456789012-1234567890123-" + made_up(24),
    "sk" + "_live_" + made_up(24),
    "np" + "m_" + made_up(36),
    "pypi" + "-AgEIcHlwaS5vcmc" + made_up(64),
    "sk" + "-ant-api03-" + made_up(93),
]
URLS = [
    "https://someone:" + "made-up-word@example.org/tune",
    "https://" + made_up(20) + "@example.org/tune",
    "ftp://someone:" + "made-up-word@example.org/tune",
    "https://example.org/tune?" + "token=" + made_up(12),
    "https://example.org/tune?page=2&" + "access_token=" + made_up(12),
    "https://example.org/tune?" + "api_key=" + made_up(12),
    "https://example.org/tune?" + "X-Amz-Signature=" + made_up(32),
    "https://example.org/tune#" + "access_token=" + made_up(12),
]
ABSOLUTE_POSIX = ["/home/someone/takes/master.wav", "/tmp/render", "read from /etc/studio.conf today",
                  "--out=/var/lib/studio", "'/Users/someone/Music'", "file:///home/someone/tune.abc",
                  "-/tmp/render", "--/tmp/render"]
WINDOWS_DRIVE = ["C:\\Users\\someone\\master.wav", "D:/takes/master.wav", "saved to c:\\render", "file:///C:/takes/a",
                 "\\secret.wav", "\\Windows", "from \\takes today"]
UNC = ["\\\\server\\share\\master.wav", "copied from \\\\nas\\music", "//server/share/master.wav"]
HOME = ["~/takes/master.wav", "~someone/takes", "from ~/Music today", "~\\takes\\master.wav",
        "cd ~", "--out=~", "~", "into ~ today"]
CLIMBING = ["../master.wav", "stems/../../secrets", "..\\master.wav", "see ../notes", "takes/.."]

PLANTED = [
    pytest.param(text, id=f"{kind}-{number}")
    for kind, texts in (("private-key", PRIVATE_KEYS), ("token", TOKENS), ("url", URLS), ("posix", ABSOLUTE_POSIX),
                        ("drive", WINDOWS_DRIVE), ("unc", UNC), ("home", HOME), ("climbing", CLIMBING))
    for number, text in enumerate(texts)
]
CREDENTIALS = PRIVATE_KEYS + TOKENS + URLS

ALLOWED = [
    "src/common_studio/ingest/fixtures/slate-roof-air.abc",
    "tests/fixtures/assets/tiny-room.txt",
    "stems/melody.wav",
    "authored: src/common_studio/ingest/fixtures/slate-roof-air.abc",
    "https://example.org/tunes/slate-roof-air",
    "https://example.org/tunes?page=2&id=7",
    "https://example.org/~someone/home/tunes",
    "Scanned from https://example.org/a/b, page 3.",
    "common-studio/check-result/1",
    "3/4 time, and/or 6/8",
    "about ~3 dB quieter",
    "bars 1..8, and so on...",
    "CC-BY-4.0",
    "keys: the sketch",
    hashlib.sha256(b"a made-up file").hexdigest(),
]


def release(tmp_path):
    """The arguments of ``write_certificate`` for a small clean release with a fixture's real evidence records."""
    folder = tmp_path / "release"
    folder.mkdir()
    files = {}
    for name in ("master.wav", "melody.wav", "performance.mid"):
        files[name] = folder / name
        files[name].write_bytes(f"generated {name}".encode())
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "tick.txt").write_bytes(b"generated tick\n")
    entry = {"path": "tick.txt", "sha256": hashlib.sha256(b"generated tick\n").hexdigest(),
             "source": "https://example.org/assets/tick", "licence": "CC0-1.0", "checked_at": "2026-12-23",
             "checker": "a-named-person"}
    (assets / "manifest.json").write_text(json.dumps([entry]), encoding="utf-8")
    return {
        "release_dir": folder, "recording_id": RECORDING, "evidence": evidence("abc"),
        "assets": [load_asset(assets / "manifest.json", "tick.txt")], "configuration": {"seed": 4, "tempo": 96},
        "environment": environment_record(),
        "results": [StageResult("pre-render-check", RECORDING, "pass", (CheckResult("voicing", "warn"),))],
        "master": files["master.wav"], "stems": {"melody": files["melody.wav"]}, "midi": files["performance.mid"],
    }


def write(arguments):
    arguments = dict(arguments)
    return write_certificate(arguments.pop("release_dir"), **arguments)


def refused(arguments, planted):
    folder = arguments["release_dir"]
    before = sorted(p.name for p in folder.iterdir())
    with pytest.raises(CertificateRefused) as caught:
        write(arguments)
    assert sorted(p.name for p in folder.iterdir()) == before
    if planted in CREDENTIALS:
        assert planted not in str(caught.value)


@pytest.mark.parametrize("fmt", ["abc", "musicxml", "midi", "lilypond"])
def test_a_release_with_a_fixtures_real_evidence_records_passes(tmp_path, fmt):
    arguments = release(tmp_path)
    arguments["evidence"] = evidence(fmt)
    document = json.loads(write(arguments).read_text(encoding="utf-8"))
    assert document["evidence"] == evidence(fmt)
    assert not scan(document)
    assert str(tmp_path) not in json.dumps(document)


@pytest.mark.parametrize("text", PLANTED)
def test_each_listed_kind_is_found_and_nothing_is_written(tmp_path, text):
    arguments = release(tmp_path)
    assert not scan({"note": "a clean note"})
    assert scan({"note": text})
    arguments["evidence"]["edition"]["basis"] += " " + text
    refused(arguments, text)


def in_the_configuration(arguments, text):
    arguments["configuration"]["comment"] = [{"deeper": text}]


def in_a_name(arguments, text):
    arguments["configuration"][text] = 1


def in_a_result(arguments, text):
    finding = Finding("voicing", "wide-spacing", "warn", 1, text)
    arguments["results"] = [
        StageResult("pre-render-check", RECORDING, "warn", (CheckResult("voicing", "warn", (finding,)),))
    ]


def in_an_extra_evidence_field(arguments, text):
    arguments["evidence"]["composition"]["evidence_url"] = text


@pytest.mark.parametrize("plant", [in_the_configuration, in_a_name, in_a_result, in_an_extra_evidence_field])
@pytest.mark.parametrize("text", [TOKENS[0], ABSOLUTE_POSIX[0]], ids=["token", "path"])
def test_every_part_of_the_certificate_is_scanned(tmp_path, plant, text):
    arguments = release(tmp_path)
    plant(arguments, text)
    refused(arguments, text)


def test_an_earlier_certificate_is_left_alone_when_a_new_one_is_refused(tmp_path):
    arguments = release(tmp_path)
    earlier = write(arguments).read_bytes()
    arguments["configuration"]["comment"] = TOKENS[0]
    with pytest.raises(CertificateRefused):
        write(arguments)
    assert (arguments["release_dir"] / "provenance.json").read_bytes() == earlier


@pytest.mark.parametrize("text", ALLOWED)
def test_repository_relative_paths_https_urls_and_ordinary_text_are_allowed(tmp_path, text):
    arguments = release(tmp_path)
    assert not scan({"note": text, text: [text]})
    arguments["evidence"]["composition"]["basis"] += " " + text
    assert write(arguments).is_file()
