"""A Standard MIDI File writer for performances (format 1, ticks per quarter note).

The first track carries the tempo and the time signature. Each part then has its own track, named after it. One beat
is written as one quarter note, so the tempo in the file is the configured beats per minute; the score model records
no beat unit, so a metre such as 6/8 is written as 6/4 and sounds at the same speed. Onsets and ends are rounded to
the nearest tick, and every note lasts at least one tick.

A MIDI file cannot tell apart two notes of one pitch that overlap on one channel. When a part has such notes, the
later one goes on a further track of the same name, on another channel while channels last. Channel 10, which General
MIDI keeps for percussion, is not used. Tuning is not carried.

Written new for Common Studio from the published Standard MIDI File format. Released under the Unlicense.
"""

from __future__ import annotations

from fractions import Fraction
from os import PathLike
from pathlib import Path
from typing import Union

from .model import Performance, PerformedPart

TICKS_PER_BEAT = 960
_CHANNELS = tuple(c for c in range(16) if c != 9)
_MAX_VARLEN = 0x0FFFFFFF
_MAX_TRACKS = 0xFFFF

Span = tuple[int, int, int, int]  # start tick, end tick, pitch, velocity


def _varlen(value: int) -> bytes:
    if not 0 <= value <= _MAX_VARLEN:
        raise ValueError("the performance is too long for a MIDI file")
    out = [value & 0x7F]
    while value > 0x7F:
        value >>= 7
        out.append(0x80 | (value & 0x7F))
    return bytes(reversed(out))


def _meta(kind: int, payload: bytes) -> bytes:
    return bytes((0xFF, kind)) + _varlen(len(payload)) + payload


def _chunk(events: list[tuple[int, bytes]]) -> bytes:
    """A track chunk from ``(tick, event)`` pairs already in time order."""
    body, last = bytearray(), 0
    for tick, event in events:
        body += _varlen(tick - last) + event
        last = tick
    body += _varlen(0) + _meta(0x2F, b"")
    return b"MTrk" + len(body).to_bytes(4, "big") + bytes(body)


def _lanes(part: PerformedPart) -> list[list[Span]]:
    """The part's notes in ticks, split so that no lane holds two overlapping notes of one pitch."""
    spans = []
    for note in part.notes:
        if not (0 <= note.pitch <= 127 and 1 <= note.velocity <= 127 and note.beat >= 0):
            raise ValueError(f"part {part.name!r} holds a note outside the MIDI ranges: {note}")
        start = round(Fraction(note.beat) * TICKS_PER_BEAT)
        end = max(round((Fraction(note.beat) + Fraction(note.duration)) * TICKS_PER_BEAT), start + 1)
        spans.append((start, end, note.pitch, note.velocity))
    lanes: list[list[Span]] = []
    busy_until: list[dict[int, int]] = []  # per lane: pitch -> end tick of its latest note
    for span in sorted(spans):
        start, end, pitch, _ = span
        for lane, busy in zip(lanes, busy_until):
            if busy.get(pitch, 0) <= start:
                break
        else:
            lane, busy = [], {}
            lanes.append(lane)
            busy_until.append(busy)
        lane.append(span)
        busy[pitch] = end
    return lanes


def _note_track(name: str, spans: list[Span], channel: int) -> bytes:
    events = []
    for start, end, pitch, velocity in spans:
        events.append((start, 1, pitch, bytes((0x90 | channel, pitch, velocity))))
        events.append((end, 0, pitch, bytes((0x80 | channel, pitch, 0))))  # sorts before a note on at the same tick
    named = [(0, _meta(0x03, name.encode("utf-8")))]
    return _chunk(named + [(tick, event) for tick, _, _, event in sorted(events)])


def midi_bytes(performance: Performance) -> bytes:
    """The performance as the bytes of a Standard MIDI File."""
    conductor = [(0, _meta(0x51, round(60_000_000 / performance.tempo).to_bytes(3, "big")))]
    if 1 <= performance.beats_per_bar <= 255:
        conductor.append((0, _meta(0x58, bytes((performance.beats_per_bar, 2, 24, 8)))))  # 2: quarter-note beats
    tracks = [_chunk(conductor)]
    for part in performance.parts:
        for lane in _lanes(part):
            channel = _CHANNELS[(len(tracks) - 1) % len(_CHANNELS)]
            tracks.append(_note_track(part.name, lane, channel))
    if len(tracks) > _MAX_TRACKS:
        raise ValueError("the performance needs more tracks than a MIDI file can hold")
    header = b"".join(n.to_bytes(2, "big") for n in (1, len(tracks), TICKS_PER_BEAT))
    return b"MThd" + (6).to_bytes(4, "big") + header + b"".join(tracks)


def write_midi(performance: Performance, path: Union[str, PathLike]) -> None:
    """Save the performance at ``path`` as a Standard MIDI File."""
    Path(path).write_bytes(midi_bytes(performance))
