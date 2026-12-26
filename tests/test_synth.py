"""AC-21: the built-in synthesiser. Every WAV is written to a temporary folder and measured here.

Interface these tests expect from ``common_studio.render``:

* ``synthesise(performance, tuning, out_dir)`` writes one 48 kHz, 24-bit PCM WAV stem, mono or stereo, for each part
  of the ``Performance`` into the folder ``out_dir`` and nothing else there. ``tuning`` is a
  ``common_studio.tuning.Tuning``.
* The result has ``stems``, a mapping from part name to the path of its stem, and ``environment``, the
  ``EnvironmentRecord`` of the render.
* Time 0 of a stem is beat 0 and a beat lasts ``60 / performance.tempo`` seconds. A stem lasts at least until its
  part's last note ends, and no stem runs more than two seconds past the end of the performance.
* A note sounds at ``tuning.frequency(pitch)``.
"""

import math
import os
import subprocess
import sys
import wave
from dataclasses import fields
from operator import mul
from pathlib import Path

import pytest

from common_studio.environment import EnvironmentRecord, environment_record
from common_studio.perform import PerformanceConfig, Performance, PerformedNote, PerformedPart, perform
from common_studio.render import synthesise
from common_studio.tuning import EQUAL, JUST, MEANTONE, Tuning

from samples import arrangement

ROOT = Path(__file__).resolve().parents[1]
RATE = 48000
FIELDS = (
    "operating_system", "architecture", "python_implementation", "python_version", "python_build", "project_version",
)


def performed():
    config = PerformanceConfig.from_dict({"melody": "melody", "tempo": 96, "tonic": 60, "seed": 7, "swing": 0.5})
    return perform(arrangement(), config)


def one_part(*notes, tempo=60, name="keys"):
    return Performance(tempo, (PerformedPart(name, notes),))


def read(path):
    """The first channel of a stem as fractions of full scale, after checking the format."""
    with wave.open(str(path), "rb") as wav:
        assert (wav.getframerate(), wav.getsampwidth(), wav.getcomptype()) == (RATE, 3, "NONE")
        channels = wav.getnchannels()
        assert channels in (1, 2)
        data = wav.readframes(wav.getnframes())
        assert len(data) == 3 * channels * wav.getnframes()
    step = 3 * channels
    return [int.from_bytes(data[i:i + 3], "little", signed=True) / 2**23 for i in range(0, len(data), step)]


def correlation(signal, window, lag):
    first, second = signal[:window], signal[lag:lag + window]
    energy = math.sqrt(sum(map(mul, first, first)) * sum(map(mul, second, second)))
    return sum(map(mul, first, second)) / energy if energy else 0.0


def pitch(signal):
    """The frequency at which a steady tone repeats, from its autocorrelation."""
    scores = [correlation(signal, 2400, lag) for lag in range(1001)]
    peaks = [lag for lag in range(20, 1000) if scores[lag - 1] <= scores[lag] >= scores[lag + 1]]
    assert peaks, "the signal does not repeat"
    best = max(scores[lag] for lag in peaks)
    period = next(lag for lag in peaks if scores[lag] >= 0.9 * best)
    # Measured again over ever more periods, each time starting from the last answer, to well under a cent.
    count = 1
    while True:
        near = round(period * count)
        lag = max(range(near - 3, near + 4), key=lambda at: correlation(signal, 4800, at))
        low, mid, high = (correlation(signal, 4800, lag + d) for d in (-1, 0, 1))
        bend = low - 2 * mid + high
        period = (lag + (0.5 * (low - high) / bend if bend else 0.0)) / count
        if period * count * 2 > 9600:
            return RATE / period
        count *= 2


@pytest.fixture(scope="module")
def rendered(tmp_path_factory):
    folder = tmp_path_factory.mktemp("stems")
    return folder, synthesise(performed(), Tuning(tonic=60), folder)


def test_there_is_one_stem_for_each_part_and_nothing_else_is_written(rendered):
    folder, result = rendered
    assert sorted(result.stems) == ["bass", "melody"]
    written = {path.resolve() for path in folder.rglob("*") if path.is_file()}
    assert written == {Path(path).resolve() for path in result.stems.values()}
    assert len(written) == 2


def test_each_stem_is_48_khz_24_bit_pcm_lasting_as_long_as_its_notes(rendered):
    _, result = rendered
    performance = performed()
    second_per_beat = 60 / performance.tempo
    end = max(float(n.beat + n.duration) for part in performance.parts for n in part.notes) * second_per_beat
    for part in performance.parts:
        samples = read(result.stems[part.name])
        last = max(float(n.beat + n.duration) for n in part.notes) * second_per_beat
        assert last - 1 / RATE <= len(samples) / RATE <= end + 2
        assert max(map(abs, samples)) > 0.01
    assert read(result.stems["bass"]) != read(result.stems["melody"])


@pytest.mark.parametrize("tuning, note", [
    (Tuning(), 36),
    (Tuning(), 60),
    (Tuning(), 69),
    (Tuning(), 84),
    (Tuning(JUST, 62), 66),  # 13.7 cents below the equal-tempered note
    (Tuning(JUST, 60), 70),
    (Tuning(MEANTONE, 60), 67),  # 3.4 cents below
    (Tuning(MEANTONE, 57), 68),
    (Tuning(EQUAL, 60, {69: 30.0}), 69),
])
def test_a_note_sounds_at_the_frequency_the_tuning_gives(tmp_path, tuning, note):
    performance = one_part(PerformedNote(0, note, 1, 90))
    samples = read(synthesise(performance, tuning, tmp_path).stems["keys"])
    measured = pitch(samples[RATE // 10:])
    assert abs(1200 * math.log2(measured / tuning.frequency(note))) < 2.0


def test_each_note_starts_on_its_beat_at_its_own_pitch(tmp_path):
    # At 120 beats a minute, beat 1 is half a second in and beat 3 a second and a half.
    performance = one_part(PerformedNote(1, 60, 1, 90), PerformedNote(3, 67, 2, 90), tempo=120)
    samples = read(synthesise(performance, Tuning(), tmp_path).stems["keys"])
    assert max(map(abs, samples[:RATE // 2 - 48])) == 0
    assert max(map(abs, samples[RATE // 2:RATE // 2 + 2400])) > 0.01
    assert abs(1200 * math.log2(pitch(samples[RATE // 2 + 2400:]) / Tuning().frequency(60))) < 5
    assert abs(1200 * math.log2(pitch(samples[3 * RATE // 2 + 4800:]) / Tuning().frequency(67))) < 5


def test_a_part_without_notes_still_has_its_stem_and_it_is_silent(tmp_path):
    performance = Performance(96, (PerformedPart("keys", (PerformedNote(0, 60, 1, 90),)), PerformedPart("rest")))
    result = synthesise(performance, Tuning(), tmp_path)
    assert sorted(result.stems) == ["keys", "rest"]
    assert not any(read(result.stems["rest"]))


def test_a_part_name_cannot_place_a_stem_outside_the_folder(tmp_path):
    folder = tmp_path / "stems"
    folder.mkdir()
    names = ("../outside", "a/b", "a\\b", "a_b")
    parts = tuple(PerformedPart(name, (PerformedNote(0, 60 + i, 1, 90),)) for i, name in enumerate(names))
    result = synthesise(Performance(240, parts), Tuning(), folder)
    paths = {Path(result.stems[name]).resolve() for name in names}
    assert len(paths) == len(names)
    assert all(path.parent == folder.resolve() and path.is_file() for path in paths)
    assert [p.name for p in tmp_path.iterdir()] == ["stems"]


def test_it_runs_no_other_program(tmp_path, monkeypatch):
    environment_record()  # on some systems platform asks a program once; that is not the synthesiser's doing

    def refuse(*args, **kwargs):
        raise AssertionError("the built-in synthesiser started a program")

    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(os, "system", refuse)
    assert synthesise(performed(), Tuning(), tmp_path).stems


def test_the_environment_record_is_returned_with_every_field(rendered):
    _, result = rendered
    assert isinstance(result.environment, EnvironmentRecord)
    assert result.environment == environment_record()
    assert [field.name for field in fields(result.environment)] == list(FIELDS)
    for name in FIELDS:
        assert getattr(result.environment, name).strip()


def test_rendering_again_in_a_separate_process_gives_the_same_bytes(rendered, tmp_path):
    _, result = rendered
    code = (
        "import sys\n"
        "from common_studio.render import synthesise\n"
        "from common_studio.tuning import Tuning\n"
        "from test_synth import performed\n"
        "synthesise(performed(), Tuning(tonic=60), sys.argv[1])\n"
    )
    env = {**os.environ, "PYTHONPATH": os.pathsep.join((str(ROOT / "src"), str(ROOT / "tests"))),
           "PYTHONHASHSEED": "12345", "PYTHONDONTWRITEBYTECODE": "1"}
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], env=env, check=True)
    again = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    assert again == {Path(path).name: Path(path).read_bytes() for path in result.stems.values()}
