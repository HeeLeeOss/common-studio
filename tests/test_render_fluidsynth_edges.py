"""Cases beside the main ones for the FluidSynth backend: awkward part names, a late failure and the command file."""

import hashlib
import json
import sys

import pytest

from common_studio.perform import Performance, PerformedNote, PerformedPart
from common_studio.render.fluidsynth import FluidSynthError, render_stems

SOUNDFONT = "test-font.sf2"
DATA = b"Bytes written for the Common Studio tests, not a soundfont.\n"

# Writes the command file's size and the options into the stem, and fails from the run numbered FAIL_FROM.
STUB = """
import pathlib, sys
args = sys.argv[1:]
count = pathlib.Path(COUNT)
run = int(count.read_text()) + 1 if count.exists() else 1
count.write_text(str(run))
if run >= FAIL_FROM:
    sys.exit("the stub was told to fail")
commands = pathlib.Path(args[args.index("-f") + 1]).read_bytes()
settings = [args[args.index(option) + 1] for option in ("-R", "-C", "-T")]
pathlib.Path(args[args.index("-F") + 1]).write_text(repr((len(commands), settings)))
"""


def setup(tmp_path, fail_from=99):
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
    assert result.stems["tune"].read_text() == repr((0, ["0", "0", "wav"]))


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
