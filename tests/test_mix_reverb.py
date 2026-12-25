"""AC-23, convolution reverb: the signal maths on signals generated here. No audio file is used.

Interface these tests expect from ``common_studio.mix.reverb``:

* ``ReverbConfig.from_dict(mapping)`` reads ``mix``, a number from 0 (dry only) to 1 (wet only). A missing or unknown
  key, or a value outside the range, is a ``ValueError``.
* ``apply_reverb(channels, manifest_path, impulse, config)`` takes a 48 kHz mono or stereo signal and the ``path`` of
  the impulse response in the asset manifest, which it loads with ``common_studio.assets.load_asset``. A refusal is
  an ``AssetRefused``. It returns new lists, each ``len(signal) + len(impulse) - 1`` samples long, so the tail is kept:
  ``y = (1 - mix) * x + mix * (x convolved with h)``, ``x`` being silent after its end. Every channel is convolved on
  its own with the one impulse response, which is not rescaled.
* An impulse response file is UTF-8 text: lines starting with ``#`` are comments, and every other line holds one
  sample value. A file with no sample, or a line that is not a finite number, is a ``ValueError``.
* The module documentation gives the formula.

The project's fixture impulse response is ``tests/fixtures/assets/small-hall.txt``, listed in the manifest beside it.
"""

import ast
import hashlib
import importlib
import json
import math
import random
import sys
from pathlib import Path

import pytest

from common_studio.assets import AssetRefused, load_asset
from common_studio.mix.reverb import ReverbConfig, apply_reverb

TESTS = Path(__file__).resolve().parent
ASSETS = TESTS / "fixtures" / "assets"
MANIFEST = ASSETS / "manifest.json"
FIXTURE = "small-hall.txt"
NAME = "test-room.txt"


def samples(data: bytes) -> list[float]:
    return [float(line) for line in data.decode("utf-8").splitlines() if line.strip() and not line.startswith("#")]


def manifest(folder: Path, impulse, data: bytes | None = None, **changes) -> Path:
    if data is None:
        data = "".join(f"{value!r}\n" for value in impulse).encode("utf-8")
    (folder / NAME).write_bytes(data)
    entry = {
        "path": NAME,
        "sha256": hashlib.sha256(data).hexdigest(),
        "source": "authored: a-named-person",
        "licence": "CC0-1.0",
        "checked_at": "2026-12-23",
        "checker": "a-named-person",
        **changes,
    }
    path = folder / "manifest.json"
    path.write_text(json.dumps([entry]), encoding="utf-8")
    return path


def reverb(mix):
    return ReverbConfig.from_dict({"mix": mix})


def noise(length, seed):
    rng = random.Random(seed)
    return [rng.uniform(-0.5, 0.5) for _ in range(length)]


def convolved(x, h):
    """The convolution by its definition."""
    out = [0.0] * (len(x) + len(h) - 1)
    for i, a in enumerate(x):
        for j, b in enumerate(h):
            out[i + j] += a * b
    return out


def test_a_unit_impulse_returns_the_impulse_response():
    h = samples((ASSETS / FIXTURE).read_bytes())
    (out,) = apply_reverb([[1.0]], MANIFEST, FIXTURE, reverb(1))
    assert out == pytest.approx(h, abs=1e-9)


def test_a_delayed_and_scaled_impulse_returns_the_response_delayed_and_scaled():
    h = samples((ASSETS / FIXTURE).read_bytes())
    left, right = apply_reverb([[0.0, 0.0, 0.5], [-1.0, 0.0, 0.0]], MANIFEST, FIXTURE, reverb(1))
    assert left == pytest.approx([0.0, 0.0] + [0.5 * value for value in h], abs=1e-9)
    assert right == pytest.approx([-value for value in h] + [0.0, 0.0], abs=1e-9)


@pytest.mark.parametrize("length, taps", [(1, 1), (7, 300), (255, 256), (1024, 2), (1025, 129), (5000, 700)])
def test_the_wet_signal_is_the_convolution_for_any_lengths(tmp_path, length, taps):
    x, h = noise(length, 1), noise(taps, 2)
    (out,) = apply_reverb([x], manifest(tmp_path, h), NAME, reverb(1))
    assert out == pytest.approx(convolved(x, h), abs=1e-9)


@pytest.mark.parametrize("mix", [0.0, 0.25, 0.5, 0.9, 1.0])
def test_the_dry_and_wet_levels_follow_the_mix(tmp_path, mix):
    left, right, h = noise(400, 3), noise(400, 4), noise(90, 5)
    result = apply_reverb([left, right], manifest(tmp_path, h), NAME, reverb(mix))
    for x, out in zip((left, right), result):
        dry = x + [0.0] * (len(h) - 1)
        assert out == pytest.approx([(1 - mix) * d + mix * w for d, w in zip(dry, convolved(x, h))], abs=1e-9)


def test_a_mix_of_0_leaves_the_signal_unchanged_and_adds_only_silence():
    x = noise(1000, 6)
    (out,) = apply_reverb([x], MANIFEST, FIXTURE, reverb(0))
    assert out[: len(x)] == pytest.approx(x, abs=1e-12)
    assert out[len(x):] == pytest.approx([0.0] * (len(out) - len(x)), abs=1e-12)


def test_the_signal_given_is_not_changed():
    signal = [noise(100, 7)]
    apply_reverb(signal, MANIFEST, FIXTURE, reverb(0.5))
    assert signal == [noise(100, 7)]


@pytest.mark.parametrize(
    "changes, asked",
    [({"licence": "CC-BY-NC-4.0"}, NAME), ({"sha256": "0" * 64}, NAME), ({"checker": "unknown"}, NAME),
     ({"source": ""}, NAME), ({}, "not-listed.txt")],
    ids=["refused-licence", "changed-bytes", "no-named-checker", "no-source", "not-in-the-manifest"],
)
def test_an_impulse_response_the_loader_refuses_is_never_used(tmp_path, changes, asked):
    path = manifest(tmp_path, [1.0, 0.5], **changes)
    (tmp_path / "not-listed.txt").write_text("1.0\n", encoding="utf-8")
    with pytest.raises(AssetRefused):
        apply_reverb([[1.0]], path, asked, reverb(1))
    with pytest.raises(AssetRefused):
        apply_reverb([[1.0]], path, asked, reverb(0))  # not even when none of it would be heard


@pytest.mark.parametrize("data", [b"", b"# only a comment\n", b"1.0\nloud\n", b"nan\n", b"inf\n", b"\xff\xfe\n"])
def test_a_file_that_is_not_an_impulse_response_is_refused(tmp_path, data):
    with pytest.raises(ValueError):
        apply_reverb([[1.0]], manifest(tmp_path, [], data=data), NAME, reverb(1))


@pytest.mark.parametrize("channels", [[], [[0.0], [0.0], [0.0]], [[0.0, 0.0], [0.0]], [[math.nan]], [[]]])
def test_a_signal_of_the_wrong_shape_is_refused(channels):
    with pytest.raises(ValueError):
        apply_reverb(channels, MANIFEST, FIXTURE, reverb(0.5))


@pytest.mark.parametrize(
    "settings",
    [{"mix": -0.001}, {"mix": 1.001}, {"mix": math.nan}, {"mix": math.inf}, {"mix": "1"}, {"mix": True},
     {"mix": None}, {}, {"mix": 0.5, "wet": 1}],
)
def test_a_value_outside_the_range_is_refused(settings):
    with pytest.raises(ValueError):
        ReverbConfig.from_dict(settings)


def test_the_fixture_is_a_small_text_impulse_response_dedicated_under_cc0():
    asset = load_asset(MANIFEST, FIXTURE)
    assert asset.licence == "CC0-1.0"
    assert asset.source.startswith("authored")
    assert asset.sha256 == hashlib.sha256((ASSETS / FIXTURE).read_bytes()).hexdigest()
    assert len(asset.data) <= 20_000
    assert "CC0-1.0" in asset.data.decode("ascii")
    h = samples(asset.data)
    assert 8 <= len(h) <= 2000
    assert all(math.isfinite(value) and -1.0 <= value <= 1.0 for value in h)
    quarter = len(h) // 4
    assert max(map(abs, h[-quarter:])) < max(map(abs, h[:quarter]))  # a room dies away


def test_the_formula_is_documented_and_nothing_outside_the_standard_library_is_imported():
    module = importlib.import_module("common_studio.mix.reverb")
    assert "mix" in module.__doc__
    sources = sorted(Path(module.__file__).parent.glob("*.py"))
    for source in sources:
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module]
            else:
                continue
            assert {name.split(".")[0] for name in names} <= set(sys.stdlib_module_names) | {"common_studio"}
