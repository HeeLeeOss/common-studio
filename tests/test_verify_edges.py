"""Post-master verification beside the main cases: files that cannot be measured and renders that cheat."""

import math
import shutil
import wave

import pytest

from common_studio.verify import VerifyConfig, verify_master

RECORDING = "fixture-etude--plain"
CONFIG = VerifyConfig(target_lufs=-20, ceiling_dbtp=-1, tail_seconds=0.1)


def write_wav(path, rate=48000, width=3, seconds=0.5):
    peak = 2 ** (8 * width - 1) // 10
    values = (round(peak * math.sin(2 * math.pi * 997 * n / rate)) for n in range(round(seconds * rate)))
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(width)
        out.setframerate(rate)
        out.writeframes(b"".join(v.to_bytes(width, "little", signed=True) for v in values))
    return path


def render(out_dir):
    return {"bass": write_wav(out_dir / "bass.wav")}, write_wav(out_dir / "master.wav")


def failed(result):
    return {c.check for c in result.checks if not c.passed}


def messages(result):
    return " ".join(f.message for f in result.findings)


@pytest.mark.parametrize("spoil", [
    lambda path: path.unlink(),
    lambda path: path.write_bytes(b"not audio"),
    lambda path: path.write_bytes(path.read_bytes()[:-100]),
    lambda path: write_wav(path, rate=44100),
    lambda path: write_wav(path, width=2),
])
def test_a_master_that_cannot_be_measured_fails_every_check_that_needs_it(tmp_path, spoil):
    stems, master = render(tmp_path)
    spoil(master)
    result = verify_master(RECORDING, master, stems, 0.4, CONFIG, render)
    assert {"loudness", "true-peak", "duration", "reproducibility"} <= failed(result)
    assert "stem-level" not in failed(result)
    assert str(tmp_path) not in result.to_json()


def test_a_missing_stem_file_fails_and_is_named(tmp_path):
    stems, master = render(tmp_path)
    stems["bass"].unlink()
    result = verify_master(RECORDING, master, stems, 0.4, CONFIG, render)
    assert {"stem-level", "reproducibility"} <= failed(result)
    assert "bass" in messages(result) and str(tmp_path) not in result.to_json()


def test_no_stems_at_all_fails(tmp_path):
    _, master = render(tmp_path)
    result = verify_master(RECORDING, master, {}, 0.4, CONFIG, lambda out: ({}, write_wav(out / "master.wav")))
    assert "stem-level" in failed(result)


def test_a_master_shorter_than_a_loudness_block_fails_without_raising(tmp_path):
    stems, master = render(tmp_path)
    write_wav(master, seconds=0.3)
    assert "loudness" in failed(verify_master(RECORDING, master, stems, 0.2, CONFIG, render))


def test_a_render_that_hands_back_the_delivered_files_does_not_count(tmp_path):
    stems, master = render(tmp_path)
    result = verify_master(RECORDING, master, stems, 0.4, CONFIG, lambda out: (stems, master))
    assert "reproducibility" in failed(result)
    assert str(tmp_path) not in result.to_json()


def test_a_render_that_copies_nothing_or_returns_the_wrong_shape_fails(tmp_path):
    stems, master = render(tmp_path)
    for wrong in (lambda out: None, lambda out: ({"bass": out / "none.wav"}, out / "none.wav")):
        assert "reproducibility" in failed(verify_master(RECORDING, master, stems, 0.4, CONFIG, wrong))


def test_a_render_error_does_not_put_its_message_in_the_result(tmp_path):
    stems, master = render(tmp_path)

    def broken(out_dir):
        shutil.copy(tmp_path / "nowhere.wav", out_dir)

    result = verify_master(RECORDING, master, stems, 0.4, CONFIG, broken)
    assert "reproducibility" in failed(result)
    assert "nowhere" not in result.to_json()


@pytest.mark.parametrize("values", [
    (float("nan"), -1, 0), (-16, float("inf"), 0), (-16, -1, -0.1), (True, -1, 0), ("-16", -1, 0),
])
def test_a_configuration_that_makes_no_sense_is_refused(values):
    with pytest.raises(ValueError):
        VerifyConfig(*values)


@pytest.mark.parametrize("recording, seconds", [("Not An Id", 1), (RECORDING, -1), (RECORDING, float("nan"))])
def test_wrong_arguments_are_refused(tmp_path, recording, seconds):
    stems, master = render(tmp_path)
    with pytest.raises(ValueError):
        verify_master(recording, master, stems, seconds, CONFIG, render)
