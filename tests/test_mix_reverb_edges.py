"""Cases beside the main ones for the reverb: the FFT against its definition, long blocks, silence and stereo."""

import cmath
import hashlib
import json
import math
import random

import pytest

from common_studio.mix.reverb import ReverbConfig, _fft, _twiddles, apply_reverb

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
