"""The optional FluidSynth backend: one WAV stem per part, rendered by FluidSynth as a separate program.

FluidSynth is not part of this project, which neither ships nor installs it. ``render_stems`` uses the ``fluidsynth``
on ``PATH``, or the executable it is given. When there is none it renders nothing and says so in the result's
``skipped`` (``PROGRAM_NOT_FOUND``).

A program that is there raises ``FluidSynthError`` when it cannot be started, takes longer than ``TIMEOUT_SECONDS``,
exits with a failure, reports an error about a soundfont, or leaves anything but a 48 kHz, 24-bit WAV file. So does a
stem in which every sample is zero although its part has notes: an exit status of 0 alone does not show that the
soundfont was loaded. A soundfont that loads but holds nothing for those notes is refused the same way.

The soundfont enters through the asset manifest (``common_studio.assets``). The program is given a temporary copy of
the bytes the loader checked, and a soundfont the loader refuses raises ``AssetRefused`` before anything is run. An
empty command file is passed too, so that a FluidSynth configuration file on the machine is not read and cannot bring
in settings or sounds of its own. FluidSynth's default soundfont, which it may fall back on when the one given does
not load, is pointed at a file that does not exist, so no unlisted soundfont is used. FluidSynth's reverb and chorus
are off: effects belong to the mix.

What these stems do not carry, because the MIDI file they are rendered from does not:

* Tuning. FluidSynth plays in its own tuning, whatever tonic and tuning system the configuration names.
* Instruments. No program change is written, so every part plays the soundfont's default sound.

The environment record does not name the FluidSynth version, so byte-identical re-rendering is not promised.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import wave
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import Mapping, Optional, Union

from ..assets import load_asset
from ..audio import SAMPLE_RATE
from ..perform import Performance, write_midi

PROGRAM_NAME = "fluidsynth"
PROGRAM_NOT_FOUND = "fluidsynth-program-not-found"
SAMPLE_FORMAT = "s24"  # 24-bit PCM
SAMPLE_BYTES = 3
TIMEOUT_SECONDS = 600  # for one stem

# A line of the program's error output that speaks of both an error and a soundfont.
_SOUNDFONT_ERROR = re.compile(r"^(?=.*\b(?:error|panic|fail\w*)\b)(?=.*sound ?font)", re.IGNORECASE)

PathArgument = Union[str, "os.PathLike[str]"]


class FluidSynthError(Exception):
    """FluidSynth was found but did not render a stem."""


@dataclass(frozen=True)
class FluidSynthRender:
    """What ``render_stems`` did: the stems by part name, or why there are none."""

    stems: Mapping[str, Path] = field(default_factory=dict)
    skipped: Optional[str] = None


def _find(program: Optional[PathArgument]) -> Optional[str]:
    found = shutil.which(PROGRAM_NAME if program is None else os.fspath(program))
    return None if found is None else os.path.abspath(found)


def _stem_name(number: int, part: str) -> str:
    # A part name is free text, so it is not trusted as a file name. The number keeps the names apart.
    safe = re.sub(r"[^A-Za-z0-9_-]+", "-", part).strip("-")[:40]
    return f"{number:02d}-{safe or 'part'}.wav"


def _is_silent(stem: Path, part: str) -> bool:
    """Whether every sample is zero. Raises ``FluidSynthError`` for a file that is not a 48 kHz, 24-bit WAV."""
    try:
        with wave.open(str(stem), "rb") as audio:
            if (audio.getframerate(), audio.getsampwidth()) != (SAMPLE_RATE, SAMPLE_BYTES):
                raise FluidSynthError(f"FluidSynth's stem for part {part!r} is not 48 kHz, 24-bit")
            while block := audio.readframes(65536):
                if block.strip(b"\0"):
                    return False
    except (OSError, EOFError, wave.Error) as error:
        raise FluidSynthError(f"FluidSynth's stem for part {part!r} is not a readable WAV file: {error}") from error
    return True


def _run(command: list[str], stem: Path, part: str, has_notes: bool) -> None:
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise FluidSynthError(f"FluidSynth could not render part {part!r}: {error}") from error
    errors = done.stderr.decode("utf-8", "replace").strip()
    said = errors[-500:]
    if done.returncode:
        raise FluidSynthError(f"FluidSynth failed on part {part!r} with exit status {done.returncode}: {said}")
    if any(_SOUNDFONT_ERROR.search(line) for line in errors.splitlines()):
        raise FluidSynthError(f"FluidSynth reported a soundfont error on part {part!r}: {said}")
    if not stem.is_file():
        raise FluidSynthError(f"FluidSynth wrote no stem for part {part!r}: {said}")
    if _is_silent(stem, part) and has_notes:
        raise FluidSynthError(f"FluidSynth's stem for part {part!r} is silent; was the soundfont loaded? {said}")


def _publish(rendered: Mapping[str, Path], out: Path) -> dict[str, Path]:
    """Put every stem in ``out``, or, if one cannot be put there, leave ``out``'s files as they were."""
    out.mkdir(parents=True, exist_ok=True)
    # Inside ``out``, so that the last step for each stem is a rename within one file system.
    with tempfile.TemporaryDirectory(dir=out, prefix=".stems-") as temporary:
        staging = Path(temporary)
        for stem in rendered.values():
            shutil.copyfile(stem, staging / stem.name)
        placed: list[Path] = []
        replaced: list[tuple[Path, Path]] = []
        try:
            for stem in rendered.values():
                target = out / stem.name
                if target.is_file():
                    old = staging / f"old-{stem.name}"
                    os.replace(target, old)
                    replaced.append((old, target))
                os.replace(staging / stem.name, target)
                placed.append(target)
        except BaseException:
            for target in placed:
                target.unlink()
            for old, target in replaced:
                os.replace(old, target)
            raise
    return {name: out / stem.name for name, stem in rendered.items()}


def render_stems(
    performance: Performance,
    manifest_path: PathArgument,
    soundfont: str,
    out_dir: PathArgument,
    program: Optional[PathArgument] = None,
) -> FluidSynthRender:
    """Render one 48 kHz, 24-bit WAV stem per part into ``out_dir``.

    ``soundfont`` is the soundfont's ``path`` in the manifest at ``manifest_path``. The stems are put in ``out_dir``
    only when every part has rendered; a stem of the same name already there is replaced. When putting one there
    fails, those already put are taken out again and the earlier files restored (a killed process cannot do this).
    """
    found = _find(program)
    if found is None:
        return FluidSynthRender(skipped=PROGRAM_NOT_FOUND)
    names = [part.name for part in performance.parts]
    if len(set(names)) != len(names):
        raise ValueError("part names are unique within a performance")
    asset = load_asset(manifest_path, soundfont)
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        font = work / f"soundfont{PurePosixPath(asset.path).suffix}"
        font.write_bytes(asset.data)
        commands = work / "no-commands.txt"
        commands.write_bytes(b"")
        rendered: dict[str, Path] = {}
        for number, part in enumerate(performance.parts, start=1):
            midi = work / f"{number}.mid"
            write_midi(replace(performance, parts=(part,)), midi)
            stem = work / _stem_name(number, part.name)
            options = ["-n", "-i", "-f", str(commands), "-R", "0", "-C", "0",
                       "-o", f"synth.default-soundfont={work / 'no-default.sf2'}",
                       "-r", str(SAMPLE_RATE), "-O", SAMPLE_FORMAT, "-T", "wav", "-F", str(stem)]
            _run([found, *options, str(font), str(midi)], stem, part.name, bool(part.notes))
            rendered[part.name] = stem
        stems = _publish(rendered, Path(out_dir))
    return FluidSynthRender(stems)
