"""AC-26: post-master verification. Every signal is generated here and written to a temporary folder.

Interface these tests expect from ``common_studio.verify``:

* ``VerifyConfig(target_lufs, ceiling_dbtp, tail_seconds)``.
* ``verify_master(recording_id, master, stems, performance_seconds, config, render)``. ``master`` is the path of the
  delivered master and ``stems`` maps each part's name to the path of its stem, all 48 kHz 24-bit PCM WAV.
  ``render(out_dir)`` renders the same inputs again into the empty folder ``out_dir`` and returns
  ``(stems, master)`` in the same shape.
* It returns the ``StageResult`` of ``common_studio.checks``: stage ``post-master-verify``, the recording id as its
  ``arrangement``, and one entry in ``checks`` for each of ``loudness``, ``true-peak``, ``duration``,
  ``stem-level`` and ``reproducibility``, passed or not. Each failed check has at least one finding that names it.
  The verdict is ``pass`` when every check passes and ``blocked`` otherwise.

The stand-in renderer below writes what it is told to, the same bytes every time unless a test asks otherwise.
"""

import hashlib
import json
import math
import wave

import pytest

from common_studio.audio import integrated_loudness, true_peak
from common_studio.checks import StageResult
from common_studio.verify import VerifyConfig, verify_master

RATE = 48000
FULL_SCALE = 2**23
CHECKS = ("loudness", "true-peak", "duration", "stem-level", "reproducibility")
RECORDING = "fixture-etude--plain"
PERFORMANCE = 0.35
TAIL = 0.15  # half a second of master: the meters are slow, and need 0.4 s


def tone(dbfs, frequency=997, seconds=PERFORMANCE + TAIL, phase=0.0):
    """A sine as 24-bit sample values."""
    peak = 10 ** (dbfs / 20) * FULL_SCALE
    return [round(peak * math.sin(2 * math.pi * frequency * n / RATE + phase)) for n in range(round(seconds * RATE))]


def write_wav(path, channels):
    frames = b"".join(value.to_bytes(3, "little", signed=True) for frame in zip(*channels) for value in frame)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(len(channels))
        out.setsampwidth(3)
        out.setframerate(RATE)
        out.writeframes(frames)


class Renderer:
    """A deterministic stand-in: ``render(out_dir)`` writes the given stems and master."""

    def __init__(self, stems=None, master=None):
        self.stems = stems or {"melody": [tone(-18, 440)], "bass": [tone(-24, 110), tone(-24, 110)]}
        self.master = master or [tone(-20), tone(-20)]
        self.folders = []

    def __call__(self, out_dir):
        self.folders.append((out_dir, sorted(out_dir.iterdir())))
        stems = {}
        for name, channels in self.stems.items():
            stems[name] = out_dir / f"{name}.wav"
            write_wav(stems[name], channels)
        master = out_dir / "master.wav"
        write_wav(master, self.master)
        return stems, master


def delivered(tmp_path, renderer):
    folder = tmp_path / "release"
    folder.mkdir(exist_ok=True)
    stems, master = renderer(folder)
    renderer.folders.clear()
    return stems, master


def measured(channels):
    signal = [[value / FULL_SCALE for value in channel] for channel in channels]
    return integrated_loudness(signal), true_peak(signal)


def settings(renderer, loudness_off=0.0, headroom=0.01, tail=TAIL):
    """A configuration the renderer's master meets, moved off it by the amounts given."""
    loudness, peak = measured(renderer.master)
    return VerifyConfig(target_lufs=loudness + loudness_off, ceiling_dbtp=peak + headroom, tail_seconds=tail)


def verify(tmp_path, renderer, config=None, render=None, performance=PERFORMANCE):
    stems, master = delivered(tmp_path, renderer)
    return verify_master(RECORDING, master, stems, performance, config or settings(renderer), render or renderer)


def failed(result):
    """The names of the checks that did not pass, after looking over the shape of the result."""
    assert isinstance(result, StageResult)
    data = json.loads(result.to_json())
    assert data["stage"] == "post-master-verify"
    assert data["arrangement"] == RECORDING
    assert sorted(entry["check"] for entry in data["checks"]) == sorted(CHECKS)
    names = [entry["check"] for entry in data["checks"] if not entry["passed"]]
    assert sorted({finding["check"] for finding in data["findings"]}) == sorted(names)
    assert all(finding["message"] for finding in data["findings"])
    assert data["verdict"] == ("blocked" if names else "pass")
    return names


def test_a_good_master_passes_every_check_and_the_files_are_left_as_they_were(tmp_path):
    renderer = Renderer()
    stems, master = delivered(tmp_path, renderer)
    files = [master, *stems.values()]
    before = [hashlib.sha256(path.read_bytes()).hexdigest() for path in files]
    result = verify_master(RECORDING, master, stems, PERFORMANCE, settings(renderer), renderer)
    assert failed(result) == []
    assert [hashlib.sha256(path.read_bytes()).hexdigest() for path in files] == before
    assert renderer.folders, "the render function was not called"
    for folder, found in renderer.folders:
        assert folder != master.parent and found == []
    assert str(tmp_path) not in result.to_json()  # the result goes into the certificate


def test_the_stand_in_renderer_is_deterministic(tmp_path):
    renderer = Renderer()
    written = []
    for name in ("first", "second"):
        folder = tmp_path / name
        folder.mkdir()
        stems, master = renderer(folder)
        written.append([path.read_bytes() for path in [master, *stems.values()]])
    assert written[0] == written[1]


@pytest.mark.parametrize("off", [0.4, -0.4])
def test_loudness_within_half_a_unit_of_the_target_passes(tmp_path, off):
    renderer = Renderer()
    assert failed(verify(tmp_path, renderer, settings(renderer, loudness_off=off))) == []


@pytest.mark.parametrize("off", [0.6, -0.6])
def test_loudness_further_from_the_target_fails(tmp_path, off):
    renderer = Renderer()
    assert failed(verify(tmp_path, renderer, settings(renderer, loudness_off=off))) == ["loudness"]


def test_a_true_peak_above_the_ceiling_fails(tmp_path):
    renderer = Renderer()
    assert failed(verify(tmp_path, renderer, settings(renderer, headroom=-0.1))) == ["true-peak"]


def test_the_peak_between_samples_counts(tmp_path):
    # A quarter of the sample rate, sampled off its crests: every sample is 3 dB under the true peak.
    between = tone(-12, RATE // 4, phase=math.pi / 4)
    renderer = Renderer(master=[between, between])
    assert failed(verify(tmp_path, renderer, settings(renderer, headroom=-1.5))) == ["true-peak"]


@pytest.mark.parametrize("tail", [TAIL - 0.08, TAIL + 0.08])
def test_a_duration_within_a_tenth_of_a_second_passes(tmp_path, tail):
    renderer = Renderer()
    assert failed(verify(tmp_path, renderer, settings(renderer, tail=tail))) == []


@pytest.mark.parametrize("performance, tail", [(PERFORMANCE, TAIL - 0.15), (PERFORMANCE, TAIL + 0.15),
                                               (PERFORMANCE - 0.15, TAIL), (PERFORMANCE + 0.15, TAIL)])
def test_a_master_too_long_or_too_short_fails(tmp_path, performance, tail):
    renderer = Renderer()
    result = verify(tmp_path, renderer, settings(renderer, tail=tail), performance=performance)
    assert failed(result) == ["duration"]


def one_value(value):
    samples = [0] * RATE
    samples[100] = value
    return samples


@pytest.mark.parametrize("channels", [
    [one_value(0)],
    [one_value(8388)],  # just under -60 dBFS
    [one_value(-8388), one_value(0)],
])
def test_a_stem_that_never_rises_above_the_floor_fails_and_is_named(tmp_path, channels):
    renderer = Renderer(stems={"melody": [tone(-18, 440)], "oboe": channels})
    result = verify(tmp_path, renderer)
    assert failed(result) == ["stem-level"]
    messages = " ".join(finding.message for finding in result.findings)
    assert "oboe" in messages and "melody" not in messages


@pytest.mark.parametrize("channels", [[one_value(8389)], [one_value(-8389)], [one_value(0), one_value(8389)]])
def test_a_stem_just_above_the_floor_in_any_channel_passes(tmp_path, channels):
    renderer = Renderer(stems={"melody": channels})
    assert failed(verify(tmp_path, renderer)) == []


def one_step_off(channels):
    return [[channels[0][0] + 1, *channels[0][1:]], *channels[1:]]


@pytest.mark.parametrize("changed", ["master", "bass"])
def test_a_re_render_with_another_hash_fails_and_names_the_file(tmp_path, changed):
    renderer = Renderer()
    if changed == "master":
        again = Renderer(renderer.stems, one_step_off(renderer.master))
    else:
        again = Renderer({**renderer.stems, "bass": one_step_off(renderer.stems["bass"])}, renderer.master)
    result = verify(tmp_path, renderer, render=again)
    assert failed(result) == ["reproducibility"]
    assert changed in " ".join(finding.message for finding in result.findings)


@pytest.mark.parametrize("stems", [["melody"], ["melody", "bass", "oboe"]])
def test_a_re_render_with_other_stems_fails(tmp_path, stems):
    renderer = Renderer()
    again = Renderer({name: renderer.stems.get(name, [tone(-30)]) for name in stems}, renderer.master)
    assert failed(verify(tmp_path, renderer, render=again)) == ["reproducibility"]


def test_a_render_that_raises_fails_the_reproducibility_check(tmp_path):
    def broken(out_dir):
        raise RuntimeError("the renderer stopped")

    assert failed(verify(tmp_path, Renderer(), render=broken)) == ["reproducibility"]


def test_every_failing_check_is_reported(tmp_path):
    renderer = Renderer(stems={"melody": [one_value(0)]})
    again = Renderer(renderer.stems, one_step_off(renderer.master))
    result = verify(tmp_path, renderer, settings(renderer, loudness_off=3, headroom=-1, tail=2), render=again)
    assert sorted(failed(result)) == sorted(CHECKS)


def test_a_silent_master_fails_the_loudness_check(tmp_path):
    silent = [[0] * (RATE // 2), [0] * (RATE // 2)]
    renderer = Renderer(master=silent)
    config = VerifyConfig(target_lufs=-16, ceiling_dbtp=-1, tail_seconds=TAIL)
    assert failed(verify(tmp_path, renderer, config)) == ["loudness"]
