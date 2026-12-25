"""Cases beside the main ones for fills and chord roll: rests, the melody exemption, listing order and short chords."""

import random
from fractions import Fraction

from common_studio import Arrangement, BeatGrid, Note, Part
from common_studio.checks import check_harmony_clash
from common_studio.perform import PerformanceConfig, perform
from common_studio.perform.chord_roll import MAX_ROLL_SPREAD
from common_studio.perform.fills import MAX_FILL_NOTES

FILL = {"fills": {"notes": MAX_FILL_NOTES}}
ROLL = {"chord_roll": {"spread": float(MAX_ROLL_SPREAD)}}


def played(parts, effects, **settings):
    score = Arrangement("fixture-edges", "plain", tuple(parts), BeatGrid(4, 4))
    config = {"melody": "tune", "tempo": 90, "tonic": 60, "seed": 11, "effects": effects, **settings}
    return {p.name: p.notes for p in perform(score, PerformanceConfig.from_dict(config)).parts}


def test_a_bar_a_part_sits_out_gets_no_fill():
    keys = Part("keys", (Note(8, 60, 1, 70), Note(9, 64, 1, 70)))
    notes = played([Part("tune", (Note(0, 72, 16, 80),)), keys], FILL)["keys"]
    assert {n.beat // 4 for n in notes if n.written is None} == {2}


def test_the_melody_is_filled_and_rolled_only_when_the_exemption_is_off():
    tune = Part("tune", (Note(0, 60, 2, 80), Note(0, 67, 2, 80)))
    for effects in (FILL, ROLL):
        assert played([tune], effects) == played([tune], {})
        assert played([tune], effects, melody_exempt=False) != played([tune], {}, melody_exempt=False)


def test_the_order_parts_and_notes_are_listed_in_makes_no_difference():
    tune = Part("tune", (Note(0, 72, 4, 80),))
    high = (Note(0, 64, 2, 70), Note(0, 67, 2, 70), Note(4, 69, 1, 70))
    low = (Note(0, 48, 2, 70), Note(4, 53, 1, 70), Note(4, 57, 1, 70))
    one = played([tune, Part("keys", high), Part("bass", low)], {**FILL, **ROLL})
    two = played([Part("bass", low[::-1]), Part("keys", high[::-1]), tune], {**FILL, **ROLL})
    assert {name: set(notes) for name, notes in one.items()} == {name: set(notes) for name, notes in two.items()}


def clashing_fill_notes(parts):
    """Every (added note, other part's note) pair that sounds together a semitone apart, in any octave.

    The checker keeps one finding per bar and pair of parts, so a clash a fill added could hide behind a written one.
    This looks at each pair of notes instead.
    """
    return [
        (name, fill, other_name, other)
        for name, notes in parts.items()
        for fill in notes if fill.written is None
        for other_name, others in parts.items() if other_name != name
        for other in others
        if abs(fill.pitch - other.pitch) % 12 in (1, 11)
        and max(fill.beat, other.beat) < min(fill.beat + fill.duration, other.beat + other.duration)
    ]


def test_no_added_note_clashes_even_where_the_score_already_does():
    half = Fraction(1, 2)
    added = 0
    for case in range(60):
        rng = random.Random(case)
        parts = [
            Part(name, tuple(
                Note(i * half, rng.randrange(48, 76), rng.randrange(1, 5) * half, 70)
                for i in range(32) if rng.random() < 0.25
            ))
            for name in ("tune", "alto", "tenor", "bass")
        ]
        filled = played(parts, FILL, melody_exempt=False, seed=case, swing=1, groove=1)
        added += sum(note.written is None for notes in filled.values() for note in notes)
        assert not clashing_fill_notes(filled)
    assert added > 100  # the made-up parts do leave room for fills


def test_single_notes_are_not_moved_in_any_part_the_roll_reaches():
    tune = Part("tune", (Note(0, 72, 1, 80), Note(1, 74, 1, 80)))
    line = Part("line", (Note(0, 55, 2, 70), Note(2, 57, 1, 70), Note(3, 59, 1, 70)))
    keys = Part("keys", (Note(0, 60, 2, 70), Note(0, 64, 2, 70)))
    plain = played([tune, line, keys], {}, melody_exempt=False)
    rolled = played([tune, line, keys], ROLL, melody_exempt=False)
    assert rolled["keys"] != plain["keys"]  # the roll did run
    assert rolled["tune"] == plain["tune"]
    assert rolled["line"] == plain["line"]


def test_a_short_chord_rolls_within_its_length_and_keeps_its_end():
    short = Fraction(1, 8)
    keys = Part("keys", (Note(0, 60, short, 70), Note(0, 64, short, 70), Note(0, 64, short, 60)))
    notes = played([Part("tune", (Note(0, 72, 1, 80),)), keys], ROLL)["keys"]
    assert all(n.beat + n.duration == short for n in notes)
    assert sorted((n.pitch, n.beat) for n in notes) == [(60, 0), (64, short / 2), (64, short / 2)]


def test_the_delivered_checker_passes_filled_scores_that_could_easily_clash():
    """Each bar takes its own transposition of a chord with no semitone in it, so the score is clean as written, while
    a part's pitches from other bars would often clash with what the others are holding now."""
    added = 0
    for case in range(60):
        rng = random.Random(case)
        notes = {"tune": [], "alto": [], "bass": []}
        for bar in range(8):
            shift = rng.randrange(12)
            for name, low in (("tune", 72), ("alto", 60), ("bass", 48)):
                pitch = low + shift + rng.choice((0, 2, 4, 7, 9))
                length = 4 if name == "tune" else rng.choice((1, 2))
                notes[name].append(Note(bar * 4, pitch, length, 70))
        parts = [Part(name, tuple(held)) for name, held in notes.items()]
        assert check_harmony_clash(Arrangement("fixture-edges", "plain", tuple(parts))).passed
        filled = played(parts, FILL, seed=case)
        added += sum(note.written is None for part in filled.values() for note in part)
        score = Arrangement(
            "fixture-edges", "plain",
            tuple(Part(name, tuple(Note(n.beat, n.pitch, n.duration, n.velocity) for n in part))
                  for name, part in filled.items()),
        )
        assert check_harmony_clash(score).passed, case
    assert added > 500  # most bars have room, and a pitch that fits


def test_both_effects_at_neutral_together_change_nothing():
    parts = [Part("tune", (Note(0, 72, 4, 80),)), Part("keys", (Note(0, 60, 2, 70), Note(0, 64, 2, 70)))]
    neutral = {"fills": {"notes": 0}, "chord_roll": {"spread": 0}}
    for settings in ({}, {"melody_exempt": False, "swing": 1, "groove": 1, "accent": 1}):
        assert played(parts, neutral, **settings) == played(parts, {}, **settings)


def test_swing_and_groove_do_not_push_a_note_over_a_bar_line_into_a_bar_the_part_sits_out():
    for per_bar in range(2, 8):
        # The part plays right up to the first bar line, sits out the second bar and returns in the third.
        keys = tuple(Note(Fraction(i, 2), 60, Fraction(1, 2), 70) for i in range(per_bar * 2))
        keys += (Note(per_bar * 2, 64, 1, 70),)
        score = Arrangement(
            "fixture-edges", "plain",
            (Part("tune", (Note(0, 72, per_bar * 3, 80),)), Part("keys", keys)), BeatGrid(per_bar, 2),
        )
        config = PerformanceConfig.from_dict(
            {"melody": "tune", "tempo": 90, "tonic": 60, "swing": 1, "groove": 1, "effects": FILL}
        )
        notes = next(p for p in perform(score, config).parts if p.name == "keys").notes
        assert max(n.beat + n.duration for n in notes if n.written is not None and n.written < per_bar) == per_bar
        assert not [n for n in notes if n.written is None and per_bar <= n.beat < per_bar * 2]
