"""Cases beside the main ones for mixing: the documented formulas across their ranges, and the ducking hold."""

import ast
import cmath
import math
import sys
from pathlib import Path

import pytest

from common_studio.mix import (
    DuckingConfig, EqConfig, GainConfig, WidthConfig, apply_ducking, apply_eq,
)

RATE = 48000
SOURCE = Path(__file__).resolve().parents[1] / "src" / "common_studio" / "mix"


def documented_response_db(frequency, centre, gain_db, q):
    """The prototype of the module documentation, evaluated at where the bilinear transform puts ``frequency``."""
    a = 10 ** (gain_db / 40)
    s = 1j * math.tan(math.pi * frequency / RATE) / math.tan(math.pi * centre / RATE)
    return 20 * math.log10(abs((s * s + s * a / q + 1) / (s * s + s / (a * q) + 1)))


@pytest.mark.parametrize("centre, gain_db, q", [(250, 9, 1), (3000, -18, 4), (12000, 6, 0.5)])
def test_the_filter_has_the_documented_response_at_every_frequency(centre, gain_db, q):
    impulse = apply_eq([[1.0] + [0.0] * (RATE - 1)], EqConfig(centre, gain_db, q))[0]
    for frequency in (60, 250, 900, 3000, 7000, 12000, 18000):
        step = cmath.exp(-2j * math.pi * frequency / RATE)
        total, turn = 0j, 1 + 0j
        for sample in impulse:
            total += sample * turn
            turn *= step
        expected = documented_response_db(frequency, centre, gain_db, q)
        assert 20 * math.log10(abs(total)) == pytest.approx(expected, abs=0.01)


def test_a_low_sine_in_the_sidechain_ducks_steadily_although_it_crosses_zero():
    sidechain = [[0.5 * math.sin(2 * math.pi * 60 * n / RATE) for n in range(RATE)]]
    # A slow attack and a quick release: without the hold each zero crossing would give the level back.
    out = apply_ducking([[0.5] * RATE], sidechain, DuckingConfig(-20, 12, 50, 1))[0]
    gains = [20 * math.log10(sample / 0.5) for sample in out[RATE // 2:]]
    assert gains == pytest.approx([-12.0] * len(gains), abs=0.01)


@pytest.mark.parametrize(
    "build", [lambda: GainConfig(100), lambda: EqConfig(1000, 0, 0), lambda: DuckingConfig(-20, -1, 10, 100),
              lambda: WidthConfig(3)],
    ids=["gain", "eq", "ducking", "width"],
)
def test_a_configuration_built_directly_is_checked_too(build):
    with pytest.raises(ValueError):
        build()


def test_mixing_uses_only_the_standard_library_and_the_project():
    modules = sorted(SOURCE.glob("*.py"))
    assert modules
    for module in modules:
        for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module]
            else:
                continue
            assert {name.split(".")[0] for name in names} <= set(sys.stdlib_module_names) | {"common_studio"}
