"""Post-master verification exactly at and just past each limit, and the WAV headers it accepts."""

import math
import struct

import pytest

from common_studio.audio import integrated_loudness, true_peak
from common_studio.verify import VerifyConfig, verify_master

RECORDING = "fixture-etude--plain"
RATE = 48000
FRAMES = RATE // 2  # half a second
PCM_GUID = bytes.fromhex("0100000000001000800000aa00389b71")
FLOAT_GUID = bytes.fromhex("0300000000001000800000aa00389b71")


def samples(frames=FRAMES):
    return [round(2**23 / 10 * math.sin(2 * math.pi * 997 * n / RATE)) for n in range(frames)]


def chunk(name, body):
    return name + struct.pack("<I", len(body)) + body + b"\0" * (len(body) & 1)


def wav(values, tag=1, valid_bits=24, guid=PCM_GUID, before=b"", pad=True):
    """A mono 48 kHz 24-bit file, with the extensible header when ``tag`` is 0xFFFE."""
    form = struct.pack("<HHIIHH", tag, 1, RATE, RATE * 3, 3, 24)
    if tag == 0xFFFE:
        form += struct.pack("<HHI", 22, valid_bits, 4) + guid
    data = chunk(b"data", b"".join(v.to_bytes(3, "little", signed=True) for v in values))
    if not pad and len(values) % 2:
        data = data[:-1]
    body = b"WAVE" + chunk(b"fmt ", form) + before + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def check(tmp_path, content, config=None, performance=0.25):
    """Verify ``content`` as both the master and the one stem, re-rendered identically."""
    def render(out_dir):
        master, stem = out_dir / "master.wav", out_dir / "bass.wav"
        master.write_bytes(content)
        stem.write_bytes(content)
        return {"bass": stem}, master

    folder = tmp_path / "release"
    folder.mkdir(exist_ok=True)
    stems, master = render(folder)
    result = verify_master(RECORDING, master, stems, performance, config or settings(), render)
    return {c.check for c in result.checks if not c.passed}


def signal():
    return [[value / 2**23 for value in samples()]]


def settings(loudness_off=0.0, ceiling=None, tail=0.25):
    peak = true_peak(signal()) if ceiling is None else ceiling
    return VerifyConfig(integrated_loudness(signal()) + loudness_off, peak, tail)


@pytest.mark.parametrize("off", [0.5, -0.5])
def test_loudness_exactly_half_a_unit_off_passes(tmp_path, off):
    assert check(tmp_path, wav(samples()), settings(loudness_off=off)) == set()


@pytest.mark.parametrize("off", [0.501, -0.501])
def test_loudness_just_past_half_a_unit_fails(tmp_path, off):
    assert check(tmp_path, wav(samples()), settings(loudness_off=off)) == {"loudness"}


def test_a_true_peak_equal_to_the_ceiling_passes_and_a_hair_above_it_fails(tmp_path):
    peak = true_peak(signal())
    assert check(tmp_path, wav(samples()), settings(ceiling=peak)) == set()
    assert check(tmp_path, wav(samples()), settings(ceiling=peak - 1e-6)) == {"true-peak"}


# The master lasts 0.5 s. With 0.25 s of performance, these tails ask for 0.4 s and 0.6 s.
@pytest.mark.parametrize("tail", [0.15, 0.35])
def test_a_duration_exactly_a_tenth_of_a_second_off_passes(tmp_path, tail):
    assert check(tmp_path, wav(samples()), settings(tail=tail)) == set()


@pytest.mark.parametrize("tail, frames", [(0.15, FRAMES + 1), (0.35, FRAMES - 1)])
def test_a_duration_one_sample_further_off_fails(tmp_path, tail, frames):
    loudness = integrated_loudness([[v / 2**23 for v in samples(frames)]])
    assert check(tmp_path, wav(samples(frames)), VerifyConfig(loudness, 0, tail)) == {"duration"}


def test_a_limit_reached_through_float_arithmetic_still_passes(tmp_path):
    # 0.1 + 0.2 is a shade over 0.3, which puts the 0.5 s master a shade over 0.1 s short of 0.6 s.
    assert check(tmp_path, wav(samples()), settings(tail=0.1 + 0.2), performance=0.3) == set()


@pytest.mark.parametrize("content", [
    wav(samples(), tag=0xFFFE),
    wav(samples(), before=chunk(b"LIST", b"odd")),
    wav(samples(FRAMES - 1), pad=False),  # an odd number of bytes with no padding after it
], ids=["extensible", "odd-chunk-before-data", "no-final-pad"])
def test_every_ordinary_form_of_24_bit_pcm_is_read(tmp_path, content):
    assert check(tmp_path, content, VerifyConfig(settings().target_lufs, 0, 0.25)) == set()


@pytest.mark.parametrize("content", [
    wav(samples(), tag=3),
    wav(samples(), tag=0xFFFE, guid=FLOAT_GUID),
    wav(samples(), tag=0xFFFE, valid_bits=20),
    wav(samples(), before=chunk(b"data", b"\0\0\0")),
    wav(samples())[:36],
    b"RIFF\x04\0\0\0WAVE",
], ids=["float-tag", "extensible-float", "20-valid-bits", "two-data-chunks", "no-data-chunk", "no-chunks"])
def test_anything_else_is_not_measured(tmp_path, content):
    assert check(tmp_path, content) >= {"loudness", "true-peak", "duration", "stem-level"}
