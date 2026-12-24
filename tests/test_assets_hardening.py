"""AC-20: further refusals of the asset loader, for manifests and entries that cannot be trusted.

Released under the Unlicense.
"""

import hashlib
import json

import pytest

from common_studio.assets import AssetRefused, load_asset

DATA = b"Authored for the Common Studio tests.\n"


def entry(**changes) -> dict:
    fields = {
        "path": "a.txt",
        "sha256": hashlib.sha256(DATA).hexdigest(),
        "source": "authored: a-named-person",
        "licence": "CC0-1.0",
        "checked_at": "2026-12-23",
        "checker": "a-named-person",
    }
    fields.update(changes)
    return fields


def load(folder, text: str, path: str = "a.txt"):
    (folder / "a.txt").write_bytes(DATA)
    (folder / "manifest.json").write_text(text, encoding="utf-8")
    return load_asset(folder / "manifest.json", path)


@pytest.mark.parametrize(
    ("changes", "word"),
    [
        ({"checked_at": "23/12/2026"}, "checked_at"),
        ({"checked_at": "2026-02-30"}, "checked_at"),
        ({"checker": "unknown"}, "checker"),
        ({"source": "http://example.org/a.txt"}, "https"),
        ({"source": "https://example.org/a.txt?token=x"}, "token"),
        ({"licence": "cc0-1.0"}, "licence"),
        ({"licence": ["CC0-1.0"]}, "licence"),
        ({"attribution": "a-named-person"}, "attribution"),
    ],
)
def test_a_bad_field_is_refused(changes, word, tmp_path):
    with pytest.raises(AssetRefused) as info:
        load(tmp_path, json.dumps([entry(**changes)]))
    assert word in info.value.reason


@pytest.mark.parametrize("path", ["../a.txt", "/etc/hostname", "sub\\a.txt", ""])
def test_a_path_that_is_not_inside_the_folder_is_refused(path, tmp_path):
    with pytest.raises(AssetRefused) as info:
        load(tmp_path, json.dumps([entry(path=path)]), path)
    assert "path" in info.value.reason


def test_a_link_leading_outside_the_folder_is_refused(tmp_path):
    folder = tmp_path / "assets"
    folder.mkdir()
    (tmp_path / "outside.txt").write_bytes(DATA)
    try:
        (folder / "link.txt").symlink_to(tmp_path / "outside.txt")
    except OSError:
        pytest.skip("this system does not allow symbolic links")
    with pytest.raises(AssetRefused) as info:
        load(folder, json.dumps([entry(path="link.txt")]), "link.txt")
    assert "outside" in info.value.reason


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "{}",
        '["a.txt"]',
        json.dumps([entry(), entry()]),
        json.dumps([entry()]).replace('"licence"', '"licence": "GPL-3.0-only", "licence"'),
    ],
    ids=["not-json", "not-a-list", "not-entries", "listed-twice", "repeated-key"],
)
def test_a_manifest_that_cannot_be_trusted_is_refused(text, tmp_path):
    with pytest.raises(AssetRefused):
        load(tmp_path, text)


def test_the_attribution_cannot_be_changed_after_loading(tmp_path):
    attribution = {"creator": "a-named-person", "notice": "A notice.", "modified": False}
    asset = load(tmp_path, json.dumps([entry(licence="MIT", attribution=attribution)]))
    with pytest.raises(TypeError):
        asset.attribution["notice"] = "changed"
