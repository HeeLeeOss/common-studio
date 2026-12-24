"""AC-20: the asset manifest and the loader that enforces section 7 of the asset licence policy.

The interface these tests expect from ``common_studio.assets``:

* A manifest is a UTF-8 JSON file holding a list of entries, shaped like the example in section 6 of the policy.
  Each entry has ``path`` (relative to the manifest's folder), ``sha256`` (64 lower-case hex characters),
  ``source``, ``licence``, ``checked_at`` and ``checker``, plus ``basis`` for ``public-domain`` and ``attribution``
  (``creator``, ``notice``, ``modified``) where the licence asks for it.
* ``load_asset(manifest_path, path)`` returns an asset with ``path``, ``data`` (the bytes checked), ``sha256``,
  ``source``, ``licence``, ``checked_at``, ``checker``, ``basis`` and ``attribution`` (``None`` when not given).
* A refusal raises ``AssetRefused``, with ``entry`` (the entry's path) and ``reason`` (text), both in its message.
* ``ALLOWED_LICENCES`` is the one set of accepted licence identifiers.

Released under the Unlicense.
"""

import hashlib
import json
from pathlib import Path

import pytest

from common_studio import assets
from common_studio.assets import AssetRefused, load_asset

FIXTURES = Path(__file__).parent / "fixtures" / "assets"
FIXTURE_MANIFEST = FIXTURES / "manifest.json"
FIXTURE_NAMES = ("tiny-room.txt", "soft-tick.txt", "reed-pipe.txt")

NAME = "test-asset.txt"
DATA = b"Authored for the Common Studio tests.\n0.0\n0.5\n-0.5\n"

ATTRIBUTION = {"creator": "a-named-person", "notice": "Test asset by a-named-person, CC-BY-4.0.", "modified": False}
BASIS = "Dedicated in writing to the public domain worldwide by its sole author (placeholder citation)."


def make_entry(**changes) -> dict:
    entry = {
        "path": NAME,
        "sha256": hashlib.sha256(DATA).hexdigest(),
        "source": "authored: a-named-person",
        "licence": "CC0-1.0",
        "checked_at": "2026-12-23",
        "checker": "a-named-person",
    }
    entry.update(changes)
    return entry


def write_manifest(folder: Path, *entries: dict, data: bytes = DATA) -> Path:
    (folder / NAME).write_bytes(data)
    manifest = folder / "manifest.json"
    manifest.write_text(json.dumps(list(entries)), encoding="utf-8")
    return manifest


def refusal(manifest: Path, path: str = NAME) -> AssetRefused:
    with pytest.raises(AssetRefused) as info:
        load_asset(manifest, path)
    refused = info.value
    assert refused.entry == path
    assert refused.reason
    assert path in str(refused)
    assert refused.reason in str(refused)
    return refused


# --- accepted -----------------------------------------------------------------------------------------------------

def test_public_domain_with_a_basis_is_accepted(tmp_path):
    manifest = write_manifest(tmp_path, make_entry(licence="public-domain", basis=BASIS))
    asset = load_asset(manifest, NAME)
    assert asset.licence == "public-domain"
    assert asset.basis == BASIS
    assert asset.data == DATA
    assert asset.attribution is None


def test_a_dedication_is_accepted(tmp_path):
    entry = make_entry()
    asset = load_asset(write_manifest(tmp_path, entry), NAME)
    assert asset.data == DATA
    assert asset.attribution is None
    for field in ("path", "sha256", "source", "licence", "checked_at", "checker"):
        assert getattr(asset, field) == entry[field]


def test_an_attribution_licence_is_accepted_and_exposes_its_attribution(tmp_path):
    manifest = write_manifest(tmp_path, make_entry(licence="CC-BY-4.0", attribution=ATTRIBUTION))
    asset = load_asset(manifest, NAME)
    assert asset.licence == "CC-BY-4.0"
    assert dict(asset.attribution) == ATTRIBUTION
    assert asset.data == DATA


@pytest.mark.parametrize("licence", ["Unlicense", "MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "ISC", "Zlib"])
def test_every_other_licence_of_section_7_1_is_accepted(licence, tmp_path):
    manifest = write_manifest(tmp_path, make_entry(licence=licence, attribution=ATTRIBUTION))
    assert load_asset(manifest, NAME).licence == licence


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_the_authored_fixtures_load_from_their_manifest(name):
    asset = load_asset(FIXTURE_MANIFEST, name)
    assert asset.data == (FIXTURES / name).read_bytes()
    assert asset.licence == "CC0-1.0"


def test_the_requested_entry_is_the_one_loaded(tmp_path):
    other = b"A second authored test asset.\n"
    (tmp_path / "other.txt").write_bytes(other)
    second = make_entry(path="other.txt", sha256=hashlib.sha256(other).hexdigest(), licence="Unlicense")
    manifest = write_manifest(tmp_path, make_entry(), second)
    asset = load_asset(manifest, "other.txt")
    assert (asset.path, asset.data, asset.licence) == ("other.txt", other, "Unlicense")


# --- refused licences ---------------------------------------------------------------------------------------------

REFUSED = {
    "non-commercial": "CC-BY-NC-4.0",
    "no-derivatives": "CC-BY-ND-4.0",
    "share-alike": "CC-BY-SA-4.0",
    "copyleft-gpl": "GPL-3.0-only",
    "copyleft-lgpl": "LGPL-2.1-or-later",
    "copyleft-agpl": "AGPL-3.0-only",
    "copyleft-mpl": "MPL-2.0",
    "custom": "LicenseRef-studio-eula",
    "royalty-free": "royalty-free",
    "unknown": "unknown",
    "unlisted": "Example-Freeware-1.0",
}


@pytest.mark.parametrize("licence", REFUSED.values(), ids=REFUSED.keys())
def test_a_refused_licence_names_the_entry_and_the_licence(licence, tmp_path):
    # A basis and an attribution are given, so the licence is the only thing wrong.
    manifest = write_manifest(tmp_path, make_entry(licence=licence, basis=BASIS, attribution=ATTRIBUTION))
    reason = refusal(manifest).reason
    assert licence in reason
    assert "licence" in reason.lower()


# --- missing fields -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("field", ["sha256", "source", "licence", "checked_at", "checker"])
@pytest.mark.parametrize("how", ["absent", "null", "blank"])
def test_a_missing_required_field_is_refused_and_named(field, how, tmp_path):
    entry = make_entry()
    if how == "absent":
        del entry[field]
    else:
        entry[field] = None if how == "null" else "   "
    assert field in refusal(write_manifest(tmp_path, entry)).reason


@pytest.mark.parametrize("basis", [None, "", "   "])
def test_public_domain_without_a_basis_is_refused(basis, tmp_path):
    entry = make_entry(licence="public-domain")
    if basis is not None:
        entry["basis"] = basis
    assert "basis" in refusal(write_manifest(tmp_path, entry)).reason


@pytest.mark.parametrize("licence", ["CC-BY-4.0", "MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0"])
def test_a_missing_attribution_is_refused(licence, tmp_path):
    manifest = write_manifest(tmp_path, make_entry(licence=licence))
    assert "attribution" in refusal(manifest).reason


@pytest.mark.parametrize("part", ["creator", "notice", "modified"])
def test_an_incomplete_attribution_is_refused(part, tmp_path):
    attribution = {key: value for key, value in ATTRIBUTION.items() if key != part}
    manifest = write_manifest(tmp_path, make_entry(licence="CC-BY-4.0", attribution=attribution))
    reason = refusal(manifest).reason
    assert "attribution" in reason
    assert part in reason


# --- the bytes and the manifest -----------------------------------------------------------------------------------

def test_bytes_that_do_not_match_the_sha256_are_refused(tmp_path):
    manifest = write_manifest(tmp_path, make_entry(), data=DATA + b"0.1\n")
    assert "sha256" in refusal(manifest).reason


def test_a_file_changed_after_a_load_is_refused(tmp_path):
    manifest = write_manifest(tmp_path, make_entry())
    load_asset(manifest, NAME)
    (tmp_path / NAME).write_bytes(DATA.replace(b"0.5", b"0.6"))
    assert "sha256" in refusal(manifest).reason


def test_an_asset_that_is_not_in_the_manifest_is_refused(tmp_path):
    manifest = write_manifest(tmp_path, make_entry())
    (tmp_path / "unlisted.txt").write_bytes(DATA)
    refusal(manifest, "unlisted.txt")


def test_a_listed_file_that_does_not_exist_is_refused(tmp_path):
    manifest = write_manifest(tmp_path, make_entry())
    (tmp_path / NAME).unlink()
    refusal(manifest)


# --- one place for the allowed set --------------------------------------------------------------------------------

def test_the_allowed_set_is_the_one_section_7_1_gives():
    assert set(assets.ALLOWED_LICENCES) == {
        "public-domain", "CC0-1.0", "Unlicense", "MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "ISC", "Zlib",
        "CC-BY-4.0",
    }


def test_the_code_names_the_policy_section_it_follows():
    source = Path(assets.__file__).read_text(encoding="utf-8")
    assert "sourcing-and-asset-licence-policy.md" in source
    assert "7.1" in source
