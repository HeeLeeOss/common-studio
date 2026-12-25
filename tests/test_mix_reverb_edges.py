"""Cases beside the main ones for the reverb: the FFT against its definition, long blocks, silence and stereo, sample
rates, levels that would overflow, and the fixture's bytes."""

import cmath
import hashlib
import json
import math
import random
import subprocess
from pathlib import Path

import pytest

from common_studio.mix import reverb
from common_studio.mix.reverb import (
    MAX_RESPONSE_SAMPLE, MAX_RESPONSE_SAMPLES, ReverbConfig, _fft, _twiddles, apply_reverb,
)

WET = ReverbConfig(1)


def room(folder, response):
    data = "".join(f"{value!r}\n" for value in response).encode()
    (folder / "room.txt").write_bytes(data)
    entry = {"path": "room.txt", "sha256": hashlib.sha256(data).hexdigest(), "source": "authored: a-named-person",
             "licence": "CC0-1.0", "checked_at": "2026-12-23", "checker": "a-named-person"}
    path = folder / "manifest.json"
    path.write_text(json.dumps([entry]), encoding="utf-8")
    return path


@pytest.mark.parametrize("size", [1, 2, 8, 64, 512])
def test_the_fft_is_the_discrete_fourier_transform(size):
    rng = random.Random(size)
    values = [complex(rng.uniform(-1, 1), rng.uniform(-1, 1)) for _ in range(size)]
    expected = [sum(x * cmath.exp(-2j * math.pi * k * n / size) for n, x in enumerate(values)) for k in range(size)]
    _fft(values, _twiddles(size))
    assert max(abs(a - b) for a, b in zip(values, expected)) < 1e-9


def test_many_blocks_and_both_channels_give_the_direct_convolution(tmp_path):
    rng = random.Random(9)
    response = [rng.uniform(-0.1, 0.1) for _ in range(600)]  # a transform of 2048, so blocks of 1449
    left = [rng.uniform(-0.5, 0.5) for _ in range(5000)]
    right = [0.0] * 2000 + [rng.uniform(-0.5, 0.5) for _ in range(3000)]
    out = apply_reverb([left, right], room(tmp_path, response), "room.txt", WET)
    for x, y in zip((left, right), out):
        direct = [0.0] * (len(x) + len(response) - 1)
        for i, a in enumerate(x):
            if a:
                for j, b in enumerate(response):
                    direct[i + j] += a * b
        assert y == pytest.approx(direct, abs=1e-9)


def test_silence_stays_exactly_silent(tmp_path):
    out = apply_reverb([[0.0] * 4000], room(tmp_path, [1.0, 0.5, 0.25]), "room.txt", WET)
    assert out == [[0.0] * 4002]


def test_comments_and_blank_lines_are_not_samples(tmp_path):
    manifest = room(tmp_path, [])
    data = b"# a room\r\n\r\n1.0\r\n# half\r\n0.5\r\n"
    (tmp_path / "room.txt").write_bytes(data)
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    entries[0]["sha256"] = hashlib.sha256(data).hexdigest()
    manifest.write_text(json.dumps(entries), encoding="utf-8")
    assert apply_reverb([[1.0]], manifest, "room.txt", WET)[0] == pytest.approx([1.0, 0.5])


def listed(folder, data):
    """A manifest listing a response file that holds exactly ``data``."""
    manifest = room(folder, [])
    (folder / "room.txt").write_bytes(data)
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    entries[0]["sha256"] = hashlib.sha256(data).hexdigest()
    manifest.write_text(json.dumps(entries), encoding="utf-8")
    return manifest


@pytest.mark.parametrize("declared", ["44100", "96000", "48 kHz", ""])
def test_a_response_that_says_another_sample_rate_is_refused(tmp_path, declared):
    manifest = listed(tmp_path, f"# sample_rate: {declared}\n1.0\n".encode())
    with pytest.raises(ValueError, match="sample rate"):
        apply_reverb([[1.0]], manifest, "room.txt", WET)


def test_a_response_that_says_48_khz_is_accepted(tmp_path):
    manifest = listed(tmp_path, b"#Sample_Rate : 48000\n1.0\n")
    assert apply_reverb([[1.0]], manifest, "room.txt", WET) == [[pytest.approx(1.0)]]


def test_the_fixture_says_its_sample_rate():
    fixture = Path(__file__).parent / "fixtures" / "assets" / "small-hall.txt"
    assert "# sample_rate: 48000" in fixture.read_text(encoding="ascii").splitlines()


@pytest.mark.parametrize("sample", [MAX_RESPONSE_SAMPLE * 1.001, -1e308])
def test_a_response_sample_too_large_to_be_real_is_refused(tmp_path, sample):
    with pytest.raises(ValueError, match="from -16 to 16"):
        apply_reverb([[1.0]], room(tmp_path, [1.0, sample]), "room.txt", WET)


def test_the_largest_response_sample_is_accepted(tmp_path):
    out = apply_reverb([[0.5]], room(tmp_path, [MAX_RESPONSE_SAMPLE]), "room.txt", WET)
    assert out == [[pytest.approx(0.5 * MAX_RESPONSE_SAMPLE)]]


@pytest.mark.parametrize("mix", [0.5, 1])
def test_a_signal_whose_reverb_would_overflow_is_refused_not_returned_as_infinity(tmp_path, mix):
    manifest = room(tmp_path, [16.0, 16.0])
    with pytest.raises(ValueError, match="not be finite"):
        apply_reverb([[1e308, 1e308]], manifest, "room.txt", ReverbConfig(mix))


def test_git_never_converts_the_line_endings_of_the_fixture():
    # Its sha256 is of exact bytes, so a CRLF checkout must not rewrite it.
    root = Path(__file__).resolve().parents[1]
    said = subprocess.run(
        ["git", "check-attr", "text", "--", "tests/fixtures/assets/small-hall.txt"],
        cwd=root, capture_output=True, text=True, check=True,
    ).stdout
    assert said.strip().endswith("text: unset")


@pytest.mark.parametrize("quiet", [0, 1], ids=["left-silent", "right-silent"])
def test_a_silent_channel_beside_a_loud_one_stays_exactly_silent(tmp_path, quiet):
    rng = random.Random(4)
    manifest = room(tmp_path, [rng.uniform(-0.5, 0.5) for _ in range(700)])
    loud = [rng.uniform(-1, 1) for _ in range(6000)]
    channels = [loud, loud]
    channels[quiet] = [0.0] * len(loud)
    out = apply_reverb(channels, manifest, "room.txt", WET)
    assert out[quiet] == [0.0] * (len(loud) + 699)
    # The loud channel is what it would be alone, to the last bit.
    assert out[1 - quiet] == apply_reverb([loud], manifest, "room.txt", WET)[0]


def test_a_response_two_seconds_long_is_convolved_correctly(tmp_path):
    echoes = {0: 1.0, 48_000: 0.5, 95_999: -0.25}
    response = [echoes.get(n, 0.0) for n in range(96_000)]
    (out,) = apply_reverb([[0.5, -0.5]], room(tmp_path, response), "room.txt", WET)
    expected = [0.0] * 96_001
    for at, level in echoes.items():
        expected[at] += 0.5 * level
        expected[at + 1] -= 0.5 * level
    assert out == pytest.approx(expected, abs=1e-9)


def test_the_length_limit_is_ten_seconds():
    assert MAX_RESPONSE_SAMPLES == 10 * 48_000


def test_a_response_over_the_length_limit_is_refused_and_one_at_it_is_not(tmp_path, monkeypatch):
    # A small limit, so that the test need not transform ten seconds.
    monkeypatch.setattr(reverb, "MAX_RESPONSE_SAMPLES", 100)
    (out,) = apply_reverb([[1.0]], room(tmp_path, [0.5] * 100), "room.txt", WET)
    assert len(out) == 100
    with pytest.raises(ValueError, match="longer than 100 samples"):
        apply_reverb([[1.0]], room(tmp_path, [0.5] * 101), "room.txt", WET)
