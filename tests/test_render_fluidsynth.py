"""AC-22: the optional FluidSynth backend, run against a stub program authored for these tests.

Interface these tests expect from ``common_studio.render.fluidsynth``:

* ``render_stems(performance, manifest_path, soundfont, out_dir, program=None)`` renders one WAV stem per part.
  ``soundfont`` is the soundfont's ``path`` in the asset manifest, loaded with ``common_studio.assets.load_asset``; a
  refusal raises ``AssetRefused`` and the program is not run. ``program`` is the path of the FluidSynth executable;
  when it is ``None`` the ``fluidsynth`` found on ``PATH`` is used.
* The result has ``stems``, ``{part name: path of its stem inside out_dir}``, and ``skipped``, ``None`` after a
  render. When no program is found, nothing is raised or written, ``stems`` is empty and ``skipped`` is
  ``PROGRAM_NOT_FOUND``, a text that names FluidSynth.
* A program that is found but fails, or writes no stem, raises ``FluidSynthError``.
* The program is run once per part, as ``fluidsynth <options> <soundfont> <MIDI file>``. The options include ``-n``
  and ``-i`` (or ``-ni``), ``-F <output file>``, ``-r 48000`` and ``-O s24``. The MIDI file holds that part only, and
  the soundfont file holds the bytes the loader checked: a copy of them, not the listed file opened again.
* ``out_dir`` holds only the stems afterwards.

No soundfont and no FluidSynth is in the repository: the "soundfont" here is a few bytes of text written by the test.
"""

import base64
import hashlib
import json
import sys
from pathlib import Path

import pytest

from common_studio.assets import AssetRefused
from common_studio.ingest.midi import parse_midi
from common_studio.perform import PerformanceConfig, perform
from common_studio.render.fluidsynth import PROGRAM_NOT_FOUND, FluidSynthError, render_stems

from samples import arrangement

ROOT = Path(__file__).resolve().parents[1]
SOUNDFONT = "test-font.sf2"
DATA = b"Not a real soundfont: bytes written for the Common Studio tests.\n"

# The stub notes what it was given, then writes a short 48 kHz 24-bit stereo WAV that depends on the MIDI file.
STUB = """
import base64, hashlib, json, sys, wave
args = sys.argv[1:]
output = args[args.index("-F") + 1]
with open(args[-2], "rb") as font, open(args[-1], "rb") as midi:
    font_bytes, midi_bytes = font.read(), midi.read()
with wave.open(output, "wb") as stem:
    stem.setnchannels(2)
    stem.setsampwidth(3)
    stem.setframerate(48000)
    stem.writeframes(hashlib.sha256(midi_bytes).digest()[:30])
with open(output, "rb") as written:
    stem_bytes = written.read()
record = {"args": args}
for name, data in (("font", font_bytes), ("midi", midi_bytes), ("stem", stem_bytes)):
    record[name] = base64.b64encode(data).decode()
with open(LOG, "a", encoding="utf-8") as log:
    log.write(json.dumps(record) + "\\n")
"""


def make_program(folder: Path, body: str, name: str = "fluidsynth") -> Path:
    if sys.platform == "win32":
        pytest.skip("the stub program is a #!/bin/sh script, which Windows cannot run")
    folder.mkdir(exist_ok=True)
    script = folder / "stub.py"
    script.write_text(body, encoding="utf-8")
    program = folder / name
    program.write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{script}" "$@"\n', encoding="utf-8")
    program.chmod(0o755)
    return program


def stub(tmp_path: Path) -> tuple[Path, Path]:
    log = tmp_path / "calls.jsonl"
    return make_program(tmp_path / "bin", f"LOG = {str(log)!r}\n{STUB}"), log


def calls(log: Path) -> list[dict]:
    if not log.exists():
        return []
    found = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    for call in found:
        for name in ("font", "midi", "stem"):
            call[name] = base64.b64decode(call[name])
    return found


def manifest(folder: Path, **changes) -> Path:
    folder.mkdir(exist_ok=True)
    (folder / SOUNDFONT).write_bytes(DATA)
    entry = {
        "path": SOUNDFONT,
        "sha256": hashlib.sha256(DATA).hexdigest(),
        "source": "authored: a-named-person",
        "licence": "CC0-1.0",
        "checked_at": "2026-12-23",
        "checker": "a-named-person",
        **changes,
    }
    path = folder / "manifest.json"
    path.write_text(json.dumps([entry]), encoding="utf-8")
    return path


def performance():
    config = PerformanceConfig.from_dict({"melody": "melody", "tempo": 96, "tonic": 60})
    return perform(arrangement(), config)


def pitches(midi: bytes) -> list[int]:
    return sorted(n.pitch for part in parse_midi(midi).arrangement.parts for n in part.notes)


def test_the_stub_is_given_the_render_arguments_and_the_checked_soundfont(tmp_path):
    program, log = stub(tmp_path)
    listed = manifest(tmp_path / "assets")
    out = tmp_path / "out"
    out.mkdir()
    render_stems(performance(), listed, SOUNDFONT, out, program=program)
    made = calls(log)
    assert len(made) == len(performance().parts)
    for call in made:
        args = call["args"]
        options, (font, midi) = args[:-2], args[-2:]
        assert "-ni" in options or ("-n" in options and "-i" in options)
        assert options[options.index("-r") + 1] == "48000"
        assert options[options.index("-O") + 1] == "s24"
        assert options[options.index("-F") + 1] not in (font, midi)
        assert call["font"] == DATA
        assert Path(font).resolve() != (tmp_path / "assets" / SOUNDFONT).resolve()


def test_the_returned_stems_are_one_per_part_as_the_program_wrote_them(tmp_path):
    program, log = stub(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    result = render_stems(performance(), manifest(tmp_path / "assets"), SOUNDFONT, out, program=program)
    assert result.skipped is None
    parts = performance().parts
    assert set(result.stems) == {part.name for part in parts}
    by_pitches = {tuple(pitches(call["midi"])): call["stem"] for call in calls(log)}
    for part in parts:
        stem = Path(result.stems[part.name])
        assert stem.parent.resolve() == out.resolve()
        assert stem.read_bytes() == by_pitches[tuple(sorted(n.pitch for n in part.notes))]
    assert sorted(p.name for p in out.iterdir()) == sorted(Path(s).name for s in result.stems.values())


def test_without_a_program_argument_the_one_on_the_path_is_used(tmp_path, monkeypatch):
    program, log = stub(tmp_path)
    monkeypatch.setenv("PATH", str(program.parent))
    out = tmp_path / "out"
    out.mkdir()
    result = render_stems(performance(), manifest(tmp_path / "assets"), SOUNDFONT, out)
    assert result.skipped is None
    assert len(calls(log)) == len(performance().parts)


@pytest.mark.parametrize("given", [False, True], ids=["none-on-the-path", "no-file-at-the-given-path"])
def test_an_absent_program_is_a_clean_skip_with_a_named_reason(tmp_path, monkeypatch, given):
    empty, out = tmp_path / "empty", tmp_path / "out"
    empty.mkdir()
    out.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    result = render_stems(
        performance(), manifest(tmp_path / "assets"), SOUNDFONT, out,
        program=empty / "fluidsynth" if given else None,
    )
    assert "fluidsynth" in PROGRAM_NOT_FOUND.lower()
    assert result.skipped == PROGRAM_NOT_FOUND
    assert not result.stems
    assert list(out.iterdir()) == []


@pytest.mark.parametrize(
    "changes, asked",
    [({"licence": "CC-BY-NC-4.0"}, SOUNDFONT), ({"sha256": "0" * 64}, SOUNDFONT), ({"checker": "unknown"}, SOUNDFONT),
     ({}, "not-listed.sf2")],
    ids=["refused-licence", "changed-bytes", "no-named-checker", "not-in-the-manifest"],
)
def test_a_soundfont_the_loader_refuses_never_reaches_the_program(tmp_path, changes, asked):
    program, log = stub(tmp_path)
    listed = manifest(tmp_path / "assets", **changes)
    (tmp_path / "assets" / "not-listed.sf2").write_bytes(DATA)
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(AssetRefused):
        render_stems(performance(), listed, asked, out, program=program)
    assert calls(log) == []
    assert list(out.iterdir()) == []


@pytest.mark.parametrize("body", ["raise SystemExit(3)\n", "pass\n"], ids=["fails", "writes-nothing"])
def test_a_program_that_is_there_but_renders_nothing_is_an_error_not_a_skip(tmp_path, body):
    program = make_program(tmp_path / "bin", body)
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(FluidSynthError):
        render_stems(performance(), manifest(tmp_path / "assets"), SOUNDFONT, out, program=program)


def test_no_soundfont_or_binary_is_in_the_tree_and_ci_does_not_install_fluidsynth():
    for folder in ("src", "tests", "scripts"):
        for path in (ROOT / folder).rglob("*"):
            assert path.suffix.lower() not in (".sf2", ".sf3", ".dll", ".so", ".exe"), path
            assert path.name != "fluidsynth", path
    for workflow in (ROOT / ".github" / "workflows").iterdir():
        assert "fluidsynth" not in workflow.read_text(encoding="utf-8").lower()
