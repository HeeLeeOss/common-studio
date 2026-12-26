"""Cases beside the main ones for the FluidSynth backend: a soundfont that did not load, other failures, all-or-nothing
output, awkward part names and what is committed to the repository."""

import ast
import hashlib
import json
import subprocess
import sys
import wave
from pathlib import Path

import pytest

from common_studio.perform import Performance, PerformedNote, PerformedPart
from common_studio.render import fluidsynth
from common_studio.render.fluidsynth import FluidSynthError, render_stems

SOUNDFONT = "test-font.sf2"
DATA = b"Bytes written for the Common Studio tests, not a soundfont.\n"

ROOT = Path(__file__).resolve().parents[1]

# Writes a short WAV, notes its options beside the count, and fails from the run numbered FAIL_FROM.
STUB = """
import pathlib, sys, wave
args = sys.argv[1:]
count = pathlib.Path(COUNT)
run = int(count.read_text()) + 1 if count.exists() else 1
count.write_text(str(run))
if run >= FAIL_FROM:
    sys.exit("the stub was told to fail")
commands = pathlib.Path(args[args.index("-f") + 1]).read_bytes()
settings = [args[args.index(option) + 1] for option in ("-R", "-C", "-T", "-o")]
pathlib.Path(COUNT + ".options").write_text(repr((len(commands), settings, pathlib.Path(settings[-1].partition("=")[2]).exists())))
with wave.open(args[args.index("-F") + 1], "wb") as stem:
    stem.setnchannels(2)
    stem.setsampwidth(3)
    stem.setframerate(48000)
    stem.writeframes(bytes(range(1, 13)))
"""


def setup(tmp_path, fail_from=99):
    if sys.platform == "win32":
        pytest.skip("the stub program is a #!/bin/sh script, which Windows cannot run")
    script = tmp_path / "stub.py"
    script.write_text(f"COUNT = {str(tmp_path / 'count')!r}\nFAIL_FROM = {fail_from}\n{STUB}", encoding="utf-8")
    program = tmp_path / "fluidsynth"
    program.write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{script}" "$@"\n', encoding="utf-8")
    program.chmod(0o755)
    (tmp_path / SOUNDFONT).write_bytes(DATA)
    entry = {"path": SOUNDFONT, "sha256": hashlib.sha256(DATA).hexdigest(), "source": "authored: a-named-person",
             "licence": "CC0-1.0", "checked_at": "2026-12-23", "checker": "a-named-person"}
    (tmp_path / "manifest.json").write_text(json.dumps([entry]), encoding="utf-8")
    return program, tmp_path / "manifest.json"


def performance(*names):
    note = (PerformedNote(0, 60, 1, 70),)
    return Performance(90, tuple(PerformedPart(name, note) for name in names))


def test_part_names_that_are_not_file_names_still_give_separate_stems_inside_the_folder(tmp_path):
    program, manifest = setup(tmp_path)
    names = ("../up", "a/b", "a b", "ü", "x" * 300)
    out = tmp_path / "not" / "yet"
    result = render_stems(performance(*names), manifest, SOUNDFONT, out, program=program)
    assert set(result.stems) == set(names)
    assert len(set(result.stems.values())) == len(names)
    assert all(stem.parent == out and stem.is_file() for stem in result.stems.values())


def test_the_command_file_is_empty_and_reverb_and_chorus_are_off(tmp_path):
    program, manifest = setup(tmp_path)
    result = render_stems(performance("tune"), manifest, SOUNDFONT, tmp_path / "out", program=program)
    assert result.stems["tune"].is_file()
    size, settings, default_exists = ast.literal_eval((tmp_path / "count.options").read_text())
    assert (size, settings[:3]) == (0, ["0", "0", "wav"])
    assert settings[3].startswith("synth.default-soundfont=")
    assert not default_exists  # so FluidSynth has no unlisted soundfont to fall back on


def test_a_failure_on_a_later_part_leaves_no_stem_behind(tmp_path):
    program, manifest = setup(tmp_path, fail_from=2)
    out = tmp_path / "out"
    with pytest.raises(FluidSynthError, match="the stub was told to fail"):
        render_stems(performance("tune", "bass"), manifest, SOUNDFONT, out, program=program)
    assert not out.exists() or not list(out.iterdir())


def test_two_parts_of_one_name_are_refused(tmp_path):
    program, manifest = setup(tmp_path)
    with pytest.raises(ValueError):
        render_stems(performance("tune", "tune"), manifest, SOUNDFONT, tmp_path / "out", program=program)


def program_that(tmp_path, body, shebang=None):
    """A stand-in program running ``body``, with ``output`` set to the stem path it was given."""
    script = tmp_path / "other.py"
    script.write_text(
        'import sys, time, wave\noutput = sys.argv[sys.argv.index("-F") + 1]\n'
        "def write(frames, width=3, rate=48000):\n"
        '    with wave.open(output, "wb") as stem:\n'
        "        stem.setnchannels(2); stem.setsampwidth(width); stem.setframerate(rate); stem.writeframes(frames)\n"
        + body,
        encoding="utf-8",
    )
    program = tmp_path / "other-fluidsynth"
    program.write_text(shebang or f'#!/bin/sh\nexec "{sys.executable}" -I "{script}" "$@"\n', encoding="utf-8")
    program.chmod(0o755)
    return program


@pytest.mark.parametrize(
    "body, message",
    [
        ("write(bytes(600))\n", "silent"),
        ("write(b'')\n", "silent"),
        ("print('fluidsynth: error: Failed to load the SoundFont', file=sys.stderr)\nwrite(bytes([1]) * 600)\n",
         "soundfont error"),
        ("write(bytes([1]) * 600, width=2)\n", "24-bit"),
        ("write(bytes([1]) * 600, rate=44100)\n", "48 kHz"),
        ("open(output, 'w').write('not audio')\n", "not a readable WAV"),
    ],
    ids=["all-zero", "no-frames", "reports-a-load-failure", "16-bit", "44100", "not-a-wav"],
)
def test_exit_status_0_is_not_enough_to_accept_a_stem(tmp_path, body, message):
    _, manifest = setup(tmp_path)
    out = tmp_path / "out"
    with pytest.raises(FluidSynthError, match=message):
        render_stems(performance("tune"), manifest, SOUNDFONT, out, program=program_that(tmp_path, body))
    assert not out.exists()


def test_a_part_with_no_notes_may_be_silent_and_other_warnings_do_not_fail_a_render(tmp_path):
    _, manifest = setup(tmp_path)
    program = program_that(tmp_path, "print('fluidsynth: warning: no audio device', file=sys.stderr)\nwrite(bytes(600))\n")
    resting = Performance(90, (PerformedPart("rest"),))
    assert render_stems(resting, manifest, SOUNDFONT, tmp_path / "out", program=program).stems["rest"].is_file()


def test_a_program_that_takes_too_long_is_an_error(tmp_path, monkeypatch):
    _, manifest = setup(tmp_path)
    monkeypatch.setattr(fluidsynth, "TIMEOUT_SECONDS", 0.5)
    program = program_that(tmp_path, "time.sleep(30)\n")
    with pytest.raises(FluidSynthError, match="timed out"):
        render_stems(performance("tune"), manifest, SOUNDFONT, tmp_path / "out", program=program)


def test_a_program_that_cannot_be_started_is_an_error(tmp_path):
    _, manifest = setup(tmp_path)
    program = program_that(tmp_path, "", shebang="#!/no/such/interpreter\n")
    with pytest.raises(FluidSynthError, match="could not render"):
        render_stems(performance("tune"), manifest, SOUNDFONT, tmp_path / "out", program=program)


def test_a_stem_that_cannot_be_put_in_place_leaves_the_folder_as_it_was(tmp_path):
    program, manifest = setup(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "01-tune.wav").write_bytes(b"an earlier stem")
    (out / "03-keys.wav").mkdir()  # a folder where the third stem belongs
    with pytest.raises(OSError):
        render_stems(performance("tune", "bass", "keys"), manifest, SOUNDFONT, out, program=program)
    assert sorted(path.name for path in out.iterdir()) == ["01-tune.wav", "03-keys.wav"]
    assert (out / "01-tune.wav").read_bytes() == b"an earlier stem"


def test_no_committed_file_anywhere_is_a_soundfont_or_a_binary():
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    paths = [ROOT / name.decode() for name in listed.split(b"\0") if name]
    assert ROOT / "pyproject.toml" in paths
    for path in paths:
        assert path.suffix.lower() not in (".sf2", ".sf3", ".dll", ".so", ".dylib", ".exe"), path
        assert path.name != "fluidsynth", path
        if path.is_file():
            with path.open("rb") as handle:
                head = handle.read(12)
            assert not (head[:4] == b"RIFF" and head[8:] == b"sfbk"), path
            assert not head.startswith((b"\x7fELF", b"MZ")), path
