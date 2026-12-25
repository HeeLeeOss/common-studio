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


def test_fills_add_no_clash_on_many_made_up_arrangements():
    def clashes(parts):
        score = Arrangement(
            "fixture-edges", "plain",
            tuple(Part(name, tuple(Note(n.beat, n.pitch, n.duration, n.velocity) for n in notes))
                  for name, notes in parts.items()),
        )
        return set(check_harmony_clash(score).findings)

    half = Fraction(1, 2)
    for case in range(60):
        rng = random.Random(case)
        parts = [
            Part(name, tuple(
                Note(i * half, rng.randrange(48, 76), rng.randrange(1, 5) * half, 70)
                for i in range(32) if rng.random() < 0.25
            ))
            for name in ("tune", "alto", "tenor", "bass")
        ]
        settings = {"melody_exempt": False, "seed": case, "swing": 1, "groove": 1}
        assert not clashes(played(parts, FILL, **settings)) - clashes(played(parts, {}, **settings))


def test_a_short_chord_rolls_within_its_length_and_keeps_its_end():
    short = Fraction(1, 8)
    keys = Part("keys", (Note(0, 60, short, 70), Note(0, 64, short, 70), Note(0, 64, short, 60)))
    notes = played([Part("tune", (Note(0, 72, 1, 80),)), keys], ROLL)["keys"]
    assert all(n.beat + n.duration == short for n in notes)
    assert sorted((n.pitch, n.beat) for n in notes) == [(60, 0), (64, short / 2), (64, short / 2)]
