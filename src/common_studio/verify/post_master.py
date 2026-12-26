"""The post-master verification stage.

``verify_master`` measures the written files and returns the ``StageResult`` of ``common_studio.checks``, with stage
``post-master-verify`` and these checks, all of which block:

===================  ===================================================================================================
check                passes when
===================  ===================================================================================================
``loudness``         the master's integrated loudness is within ``LOUDNESS_TOLERANCE_LU`` (0.5 LU) of the target
``true-peak``        the master's true peak is at or below the ceiling
``duration``         the master lasts the performance length plus the tail, give or take ``DURATION_TOLERANCE_S`` (0.1 s)
``stem-level``       there is at least one stem and every stem has a sample above ``STEM_FLOOR_DBFS`` (-60 dBFS)
``reproducibility``  rendering the same inputs again gives the same stems, and each and the master the same SHA-256
===================  ===================================================================================================

All five are run and every failure is reported. Each check has ``passed`` false in the result when it fails, and at
least one finding that says why; the verdict is then ``blocked``, otherwise ``pass``. A file that cannot be measured
fails the checks that needed it. Findings concern a whole file, not a bar, so their ``bar`` is 0. They name parts and
never paths, because the result is recorded in the release certificate.

The loudness and duration limits are inclusive, with ``_SLACK`` (a billionth) allowed for floating-point rounding. The
true-peak ceiling is compared as it is.

Files are 48 kHz, 24-bit PCM WAV, mono or stereo, with either the plain or the ``WAVE_FORMAT_EXTENSIBLE`` header. The
header is read here because the standard ``wave`` module of Python 3.11 refuses the extensible one. The written file is what is measured, since rounding to 24 bits can
move a peak. Each delivered file is read once, so what is measured is what is hashed.

``render(out_dir)`` renders the same inputs again into the empty folder ``out_dir`` and returns ``(stems, master)``:
a mapping from part name to path, and a path, all inside ``out_dir``. It is called in this process, so in the same
environment. A render that raises, returns something else or points outside ``out_dir`` fails ``reproducibility``.

A blocked result is returned, not raised. A ``StageRunner`` stage fails by raising, so whoever wraps this as a stage
raises when ``result.blocked``.
"""

from __future__ import annotations

import hashlib
import math
import os
import struct
import tempfile
from array import array
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Callable, Mapping, Optional, Union

from ..audio import SAMPLE_RATE, integrated_loudness, true_peak
from ..checks import BLOCK, CheckResult, Finding, StageResult
from ..recording_id import parse_recording_id

STAGE = "post-master-verify"
CHECK_NAMES = ("loudness", "true-peak", "duration", "stem-level", "reproducibility")

LOUDNESS_TOLERANCE_LU = 0.5
DURATION_TOLERANCE_S = Fraction(1, 10)
STEM_FLOOR_DBFS = -60

_WIDTH = 3  # bytes in a 24-bit sample
_FULL_SCALE = 2**23
_SLACK = 1e-9
_PCM = 1
_EXTENSIBLE = 0xFFFE
_PCM_SUBFORMAT = bytes.fromhex("0100000000001000800000aa00389b71")  # the GUID that means PCM in an extensible header

PathLike = Union[str, os.PathLike]
Render = Callable[[Path], tuple[Mapping[str, PathLike], PathLike]]


@dataclass(frozen=True)
class VerifyConfig:
    """What the master was made to: its loudness target, its true-peak ceiling and the tail after the performance."""

    target_lufs: float
    ceiling_dbtp: float
    tail_seconds: float

    def __post_init__(self) -> None:
        for name in ("target_lufs", "ceiling_dbtp", "tail_seconds"):
            _require_finite(getattr(self, name), name)
        if self.tail_seconds < 0:
            raise ValueError("tail_seconds cannot be negative")


def _require_finite(value: object, what: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{what} must be a finite number, not {value!r}")


class _Unreadable(Exception):
    """A file that is not a whole 48 kHz, 24-bit PCM WAV. The message holds no path."""


@dataclass(frozen=True)
class _Audio:
    sha256: str
    channels: int
    frames: bytes

    @property
    def length(self) -> int:
        """In sample frames."""
        return len(self.frames) // (_WIDTH * self.channels)

    def samples(self) -> list[array]:
        """One sequence per channel, full scale 1.0."""
        step = _WIDTH * self.channels
        return [
            array("d", (
                int.from_bytes(self.frames[i:i + _WIDTH], "little", signed=True) / _FULL_SCALE
                for i in range(channel * _WIDTH, len(self.frames), step)
            ))
            for channel in range(self.channels)
        ]

    def peak(self) -> int:
        """The highest sample magnitude of any channel, in 24-bit steps."""
        frames = self.frames
        return max(
            (abs(int.from_bytes(frames[i:i + _WIDTH], "little", signed=True)) for i in range(0, len(frames), _WIDTH)),
            default=0,
        )


def _chunks(data: bytes) -> dict[bytes, bytes]:
    """The ``fmt `` and ``data`` chunks of a RIFF WAVE file."""
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise _Unreadable("is not a PCM WAV file")
    found: dict[bytes, bytes] = {}
    position = 12
    while position + 8 <= len(data):
        name, size = struct.unpack_from("<4sI", data, position)
        if name in (b"fmt ", b"data"):
            if name in found:
                raise _Unreadable("is not a PCM WAV file: a chunk is repeated")
            found[name] = data[position + 8:position + 8 + size]
            if len(found[name]) != size:
                raise _Unreadable("is cut short")
        position += 8 + size + (size & 1)  # chunks start on even offsets
    if len(found) != 2:
        raise _Unreadable("is not a PCM WAV file: the format or the samples are missing")
    return found


def _channel_count(form: bytes) -> int:
    """The number of channels, having checked that the format chunk describes 48 kHz 24-bit PCM."""
    if len(form) < 16:
        raise _Unreadable("is not a PCM WAV file")
    tag, channels, rate, _, block, bits = struct.unpack_from("<HHIIHH", form)
    valid = bits
    if tag == _EXTENSIBLE:
        if len(form) < 40 or form[24:40] != _PCM_SUBFORMAT:
            raise _Unreadable("is not a PCM WAV file")
        valid = struct.unpack_from("<H", form, 18)[0]
    elif tag != _PCM:
        raise _Unreadable("is not a PCM WAV file")
    if (rate, bits, valid) != (SAMPLE_RATE, 8 * _WIDTH, 8 * _WIDTH) or channels not in (1, 2) \
            or block != channels * _WIDTH:
        raise _Unreadable(f"is not 48 kHz 24-bit mono or stereo ({rate} Hz, {valid} bits, {channels} channels)")
    return channels


def _read(path: PathLike) -> _Audio:
    try:
        data = Path(path).read_bytes()
    except OSError:
        raise _Unreadable("is missing or cannot be read") from None
    chunks = _chunks(data)
    channels = _channel_count(chunks[b"fmt "])
    frames = chunks[b"data"]
    if len(frames) % (channels * _WIDTH):
        raise _Unreadable("is cut short")
    return _Audio(hashlib.sha256(data).hexdigest(), channels, frames)


Problems = list[tuple[str, str]]  # (kind, message)


def _check_loudness(samples: list[array], target: float) -> Problems:
    try:
        loudness = integrated_loudness(samples)
    except ValueError as error:
        return [("unmeasurable", f"the master's loudness cannot be measured: {error}")]
    if abs(loudness - target) <= LOUDNESS_TOLERANCE_LU + _SLACK:
        return []
    return [("off-target", f"the master is at {loudness:.2f} LUFS; the target is {target:.2f} LUFS, "
                           f"give or take {LOUDNESS_TOLERANCE_LU} LU")]


def _check_true_peak(samples: list[array], ceiling: float) -> Problems:
    try:
        peak = true_peak(samples)
    except ValueError as error:
        return [("unmeasurable", f"the master's true peak cannot be measured: {error}")]
    if peak <= ceiling:
        return []
    return [("over-ceiling", f"the master's true peak is {peak:.3f} dBTP, above the ceiling of {ceiling:.3f} dBTP")]


def _check_duration(length: int, performance_seconds: float, tail_seconds: float) -> Problems:
    actual = Fraction(length, SAMPLE_RATE)
    # Through str, so that 0.1 means a tenth and a difference of exactly the tolerance passes.
    expected = Fraction(str(performance_seconds)) + Fraction(str(tail_seconds))
    if abs(actual - expected) <= DURATION_TOLERANCE_S + Fraction(str(_SLACK)):
        return []
    return [("wrong-length", f"the master lasts {float(actual):.3f} s; the performance and its tail last "
                             f"{float(expected):.3f} s")]


def _check_stem_levels(stems: Mapping[str, Optional[_Audio]], unreadable: Mapping[str, str]) -> Problems:
    if not stems:
        return [("no-stems", "no stems were delivered")]
    problems = []
    for name, audio in stems.items():
        if audio is None:
            problems.append(("unreadable", f"the stem of {name} {unreadable[name]}"))
        # The floor is 1/1000 of full scale, compared in whole numbers.
        elif audio.peak() * 10 ** (-STEM_FLOOR_DBFS // 20) <= _FULL_SCALE:
            problems.append(("silent", f"the stem of {name} never rises above {STEM_FLOOR_DBFS} dBFS"))
    return problems


def _rendered_hash(path: PathLike, folder: Path) -> str:
    resolved = Path(path).resolve()
    if not resolved.is_relative_to(folder):
        raise _Unreadable("was not written into the folder given to the render function")
    return _read(resolved).sha256


def _check_reproducibility(master: Optional[_Audio], stems: Mapping[str, Optional[_Audio]], render: Render) -> Problems:
    with tempfile.TemporaryDirectory(prefix="common-studio-verify-") as directory:
        folder = Path(directory).resolve()
        try:
            again_stems, again_master = render(folder)
            again = {"the master": (master, again_master)}
            missing = sorted(set(stems) - set(again_stems))
            extra = sorted(set(again_stems) - set(stems))
            again.update({f"the stem of {name}": (stems[name], again_stems[name])
                          for name in stems if name in again_stems})
        except Exception as error:  # whatever the renderer raises; its message may hold a path
            return [("render-failed", f"the inputs could not be rendered again ({type(error).__name__})")]

        problems = [("missing-stem", f"rendering again gave no stem of {name}") for name in missing]
        problems += [("extra-stem", f"rendering again gave a stem of {name}, which was not delivered")
                     for name in extra]
        for what, (delivered, path) in again.items():
            try:
                digest = _rendered_hash(path, folder)
            except _Unreadable as error:
                problems.append(("unreadable", f"rendered again, {what} {error}"))
                continue
            except Exception as error:
                problems.append(("unreadable", f"rendered again, {what} could not be read ({type(error).__name__})"))
                continue
            if delivered is None:
                problems.append(("not-compared", f"{what} as delivered cannot be read, so it cannot be compared"))
            elif digest != delivered.sha256:
                problems.append(("different", f"rendered again, {what} has another SHA-256"))
        return problems


def verify_master(
    recording_id: str,
    master: PathLike,
    stems: Mapping[str, PathLike],
    performance_seconds: float,
    config: VerifyConfig,
    render: Render,
) -> StageResult:
    """Run every post-master check on the delivered files. See the module documentation.

    Raises ``ValueError`` for a recording id or performance length that makes no sense; anything wrong with the files
    or the render is a failed check instead.
    """
    parse_recording_id(recording_id)
    _require_finite(performance_seconds, "performance_seconds")
    if performance_seconds < 0:
        raise ValueError("performance_seconds cannot be negative")

    unreadable: dict[str, str] = {}
    delivered: dict[str, Optional[_Audio]] = {}
    for name in sorted(stems):
        try:
            delivered[name] = _read(stems[name])
        except _Unreadable as error:
            delivered[name], unreadable[name] = None, str(error)

    found: dict[str, Problems] = {}
    try:
        mastered: Optional[_Audio] = _read(master)
    except _Unreadable as error:
        mastered = None
        for check in ("loudness", "true-peak", "duration"):
            found[check] = [("unreadable", f"the master {error}")]
    else:
        samples = mastered.samples()
        found["loudness"] = _check_loudness(samples, config.target_lufs)
        found["true-peak"] = _check_true_peak(samples, config.ceiling_dbtp)
        found["duration"] = _check_duration(mastered.length, performance_seconds, config.tail_seconds)
        del samples  # large for a long piece, and the render still has to run

    found["stem-level"] = _check_stem_levels(delivered, unreadable)
    found["reproducibility"] = _check_reproducibility(mastered, delivered, render)

    checks = tuple(
        CheckResult(check, BLOCK, tuple(Finding(check, kind, BLOCK, 0, message) for kind, message in found[check]))
        for check in CHECK_NAMES
    )
    return StageResult(STAGE, recording_id, "blocked" if any(found.values()) else "pass", checks)
