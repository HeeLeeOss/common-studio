"""The synthesiser beside the main cases: level, length, high notes and what it refuses."""

import math
import wave

import pytest

from common_studio.perform import Performance, PerformedNote, PerformedPart
from common_studio.render import MAX_RENDER_SECONDS, synthesise
from common_studio.tuning import Tuning

RATE = 48000


def performance(*parts, tempo=60):
    return Performance(tempo, tuple(PerformedPart(name, tuple(notes)) for name, notes in parts))


def read(path):
    with wave.open(str(path), "rb") as wav:
        data = wav.readframes(wav.getnframes())
    return [int.from_bytes(data[i:i + 3], "little", signed=True) / 2**23 for i in range(0, len(data), 3)]


def amplitude(samples, frequency):
    """The strength of one frequency, under a window that keeps others from leaking into it."""
    count = len(samples)
    real = imaginary = 0.0
    for n, value in enumerate(samples):
        weighted = value * (0.5 - 0.5 * math.cos(2 * math.pi * n / count))
        real += weighted * math.cos(2 * math.pi * frequency * n / RATE)
        imaginary += weighted * math.sin(2 * math.pi * frequency * n / RATE)
    return 4 * math.hypot(real, imaginary) / count


def test_many_notes_at_once_are_turned_down_together_and_never_clip(tmp_path):
    chord = [PerformedNote(0, 48 + i, 1, 127) for i in range(24)]
    one = [PerformedNote(0, 60, 1, 127)]
    quiet = synthesise(performance(("one", one)), Tuning(), tmp_path / "alone")
    loud = synthesise(performance(("chord", chord), ("one", one)), Tuning(), tmp_path / "together")
    assert max(map(abs, read(loud.stems["chord"]))) <= 0.99
    alone, beside = read(quiet.stems["one"]), read(loud.stems["one"])
    factor = max(map(abs, beside)) / max(map(abs, alone))
    assert factor == pytest.approx(0.99 / (24 * 0.2), rel=1e-4)


def test_notes_that_only_follow_one_another_are_not_turned_down(tmp_path):
    notes = [PerformedNote(i, 60, 1 / 2, 127) for i in range(12)]
    samples = read(synthesise(performance(("keys", notes)), Tuning(), tmp_path).stems["keys"])
    assert 0.1 < max(map(abs, samples)) <= 0.2


def test_all_stems_have_one_length_that_covers_the_release(tmp_path):
    result = synthesise(
        performance(("short", [PerformedNote(0, 60, 1, 90)]), ("long", [PerformedNote(0, 48, 3, 90)])),
        Tuning(), tmp_path)
    assert {len(read(path)) for path in result.stems.values()} == {3 * RATE + 2400}


def test_a_high_note_leaves_out_the_harmonics_that_would_fold_back(tmp_path):
    note = 120  # 8372 Hz: its third harmonic, 25116 Hz, would fold back to 22884 Hz
    stem = synthesise(performance(("keys", [PerformedNote(0, note, 1, 127)])), Tuning(), tmp_path).stems["keys"]
    samples = read(stem)[12000:21600]
    frequency = Tuning().frequency(note)
    assert amplitude(samples, frequency) > 0.05
    assert amplitude(samples, RATE - 3 * frequency) < 1e-4


@pytest.mark.parametrize("wrong", [
    performance(("keys", [PerformedNote(-1, 60, 1, 90)])),
    performance(("keys", [PerformedNote(0, 60, 0, 90)])),
    performance(("keys", [PerformedNote(0, 60, 1, 128)])),
    performance(("keys", [PerformedNote(0, 200, 1, 90)])),
    performance(("keys", [PerformedNote(MAX_RENDER_SECONDS, 60, 1, 90)])),
    performance(("keys", []), ("keys", [])),
    performance(("keys", []), tempo=0),
    performance(("fine", [PerformedNote(0, 60, 1, 90)]), ("wrong", [PerformedNote(0, 60, -1, 90)])),
])
def test_what_cannot_be_rendered_is_refused_and_nothing_is_written(tmp_path, wrong):
    with pytest.raises(ValueError):
        synthesise(wrong, Tuning(), tmp_path / "stems")
    assert not (tmp_path / "stems").exists()


def test_a_failure_part_way_leaves_no_stem_behind(tmp_path, monkeypatch):
    from common_studio.render import synth

    written = []

    def failing(path, samples):
        if written:
            raise OSError("the disk is full")
        written.append(path)
        path.write_bytes(b"first")

    monkeypatch.setattr(synth, "write_wav", failing)
    with pytest.raises(OSError):
        synthesise(performance(("a", []), ("b", [])), Tuning(), tmp_path)
    assert written and list(tmp_path.iterdir()) == []
