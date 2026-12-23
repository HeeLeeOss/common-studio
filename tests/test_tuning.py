import ast
import math
import sys
from pathlib import Path

import pytest

from common_studio import tuning
from common_studio.tuning import EQUAL, JUST, MEANTONE, SYSTEMS, Tuning, note_frequency, ratios, tonic_frequency

TONICS = (60, 63)  # C4 and E-flat 4: two tonics with different pitch classes
MAX_CENTS_ERROR = 0.01

# Five-limit just intonation: the twelve ratios above the tonic, as the definition gives them.
JUST_DEFINITION = [(1, 1), (16, 15), (9, 8), (6, 5), (5, 4), (4, 3), (45, 32), (3, 2), (8, 5), (5, 3), (9, 5), (15, 8)]


def cents_between(actual: float, expected: float) -> float:
    return 1200.0 * math.log2(actual / expected)


def a4_equal_tempered(note: int) -> float:
    return 440.0 * 2.0 ** ((note - 69) / 12.0)


def expected_ratio(system: str, pitch_class: int) -> float:
    """The ratio above the tonic for ``pitch_class``, computed from each system's definition."""
    if system == EQUAL:
        return 2.0 ** (pitch_class / 12.0)
    if system == JUST:
        numerator, denominator = JUST_DEFINITION[pitch_class]
        return numerator / denominator
    if system == MEANTONE:
        # The chain of fifths: fifth index i sits at pitch class 7 * i mod 12, at 5 ** (i / 4) before octave reduction.
        for index in range(-3, 9):
            if (7 * index) % 12 == pitch_class:
                raw = 5.0 ** (index / 4.0)
                return raw / 2.0 ** math.floor(math.log2(raw))
    raise AssertionError(f"no definition for {system!r} pitch class {pitch_class}")


def expected_frequency(system: str, note: int, tonic: int) -> float:
    """The frequency of ``note``: the equal-tempered tonic, times the octaves and ratio from the definition."""
    steps = note - tonic
    octaves, pitch_class = divmod(steps, 12)
    return a4_equal_tempered(tonic) * 2.0 ** octaves * expected_ratio(system, pitch_class)


@pytest.mark.parametrize("system", SYSTEMS)
def test_a4_is_440_and_the_tonic_is_equal_tempered_in_every_system(system):
    assert note_frequency(69, 69, system) == pytest.approx(440.0, abs=1e-9)
    for tonic in TONICS:
        assert tonic_frequency(tonic) == pytest.approx(a4_equal_tempered(tonic), rel=1e-12)
        assert note_frequency(tonic, tonic, system) == pytest.approx(a4_equal_tempered(tonic), rel=1e-12)


@pytest.mark.parametrize("system", SYSTEMS)
@pytest.mark.parametrize("tonic", TONICS)
@pytest.mark.parametrize("pitch_class", range(12))
def test_each_pitch_class_is_within_a_hundredth_of_a_cent(system, tonic, pitch_class):
    note = tonic + pitch_class
    actual = note_frequency(note, tonic, system)
    expected = expected_frequency(system, note, tonic)
    assert abs(cents_between(actual, expected)) < MAX_CENTS_ERROR


@pytest.mark.parametrize("system", SYSTEMS)
@pytest.mark.parametrize("tonic", TONICS)
def test_notes_in_other_octaves_double_per_octave(system, tonic):
    for note in range(tonic - 12, tonic + 24):
        assert note_frequency(note + 12, tonic, system) == pytest.approx(2.0 * note_frequency(note, tonic, system), rel=1e-12)
        assert abs(cents_between(note_frequency(note, tonic, system), expected_frequency(system, note, tonic))) < MAX_CENTS_ERROR


def test_just_intonation_uses_the_listed_ratios():
    assert [round(r, 12) for r in ratios(JUST)] == [round(n / d, 12) for n, d in JUST_DEFINITION]


def test_meantone_fifth_chain_reaches_every_pitch_class_once():
    classes = [(7 * index) % 12 for index in range(-3, 9)]
    assert len(classes) == 12
    assert sorted(classes) == list(range(12))


def test_meantone_fifths_are_quarter_comma():
    # Each fifth of the chain is 5 ** (1/4), so the stacked fifth-to-third step gives the quarter-comma major third.
    assert ratios(MEANTONE)[4] == pytest.approx(5.0 ** (4 / 4) / 4.0, rel=1e-12)  # E above C, four fifths up
    assert ratios(MEANTONE)[0] == 1.0


@pytest.mark.parametrize("system", SYSTEMS)
@pytest.mark.parametrize("tonic", TONICS)
def test_cents_offset_is_added_to_any_system(system, tonic):
    note = tonic + 4
    cents = 25.0
    tuned = Tuning(system=system, tonic=tonic, offsets={note: cents})
    assert abs(cents_between(tuned.frequency(note), expected_frequency(system, note, tonic)) - cents) < MAX_CENTS_ERROR
    assert abs(cents_between(note_frequency(note, tonic, system, cents), expected_frequency(system, note, tonic)) - cents) < MAX_CENTS_ERROR


@pytest.mark.parametrize("system", SYSTEMS)
def test_offsets_are_per_note_and_leave_other_notes_alone(system):
    tonic = 60
    tuned = Tuning(system=system, tonic=tonic, offsets={64: -13.5, 60: 7.0})
    plain = Tuning(system=system, tonic=tonic)
    for note in range(48, 73):
        if note == 64 or note == 60:
            continue
        assert tuned.frequency(note) == plain.frequency(note)
    assert cents_between(tuned.frequency(64), plain.frequency(64)) == pytest.approx(-13.5, abs=MAX_CENTS_ERROR)
    assert cents_between(tuned.frequency(60), plain.frequency(60)) == pytest.approx(7.0, abs=MAX_CENTS_ERROR)


def test_frequencies_maps_each_note_under_the_tuning():
    tuned = Tuning(system=JUST, tonic=63, offsets={65: 10.0})
    result = tuned.frequencies([63, 65, 70])
    assert set(result) == {63, 65, 70}
    assert result[70] == pytest.approx(tuned.frequency(70), rel=1e-15)


def test_tuning_defaults_to_equal_temperament_on_middle_c():
    assert Tuning().frequency(69) == pytest.approx(440.0, abs=1e-9)
    assert Tuning().frequency(60) == pytest.approx(a4_equal_tempered(60), rel=1e-12)


@pytest.mark.parametrize(
    "call",
    [
        lambda: note_frequency(60, 60, "pythagorean"),
        lambda: Tuning(system="pythagorean"),
        lambda: note_frequency(128, 60),
        lambda: note_frequency(60, -1),
        lambda: note_frequency(60, 60, EQUAL, float("nan")),
        lambda: note_frequency(60, 60, EQUAL, float("inf")),
        lambda: note_frequency(60.5, 60),
        lambda: note_frequency(True, 60),
        lambda: Tuning(tonic=200),
        lambda: Tuning(offsets={200: 1.0}),
        lambda: Tuning(offsets={60: "1"}),
    ],
)
def test_bad_inputs_are_refused(call):
    with pytest.raises(ValueError):
        call()


def test_module_uses_the_standard_library_only():
    source = Path(tuning.__file__).read_text(encoding="utf-8")
    imported = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            imported.add(node.module.split(".")[0])
    assert imported, "expected the module to import something"
    assert imported <= set(sys.stdlib_module_names)
