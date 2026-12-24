"""Cases beside the main ones: later-slot parameters, refused values and overlapping notes in a MIDI file."""

import copy
import pickle
from dataclasses import asdict

import pytest

from common_studio.ingest.midi import parse_midi
from common_studio.perform import (
    PerformanceConfig, Performance, PerformedNote, PerformedPart, midi_bytes, perform,
)

from samples import arrangement

BASE = {"melody": "melody", "tempo": 96, "tonic": 60}


def test_later_slot_parameters_merge_to_one_form_and_survive_copying():
    config = PerformanceConfig.from_dict({**BASE, "effects": {"rubato": {"depth": 1.0}, "fills": {}}})
    same = PerformanceConfig.from_dict({**BASE, "effects": {"rubato": {"depth": 1}}})
    assert config.canonical_json() == same.canonical_json()
    for other in (copy.deepcopy(config), pickle.loads(pickle.dumps(config))):
        assert other == config
    assert asdict(config)["effects"]["rubato"]["depth"] == 1
    with pytest.raises(TypeError):
        config.effects["rubato"]["depth"] = 2


def test_parameters_for_a_slot_not_yet_added_are_refused_not_ignored():
    config = PerformanceConfig.from_dict({**BASE, "effects": {"rubato": {"depth": 1}}})
    with pytest.raises(ValueError):
        perform(arrangement(), config)


@pytest.mark.parametrize(
    "key, value",
    [("tempo", 0), ("tempo", float("nan")), ("tempo", 10**400), ("tonic", 128), ("seed", -1), ("swing", 1.5),
     ("accent", True), ("melody_exempt", 1), ("swung", 0.5), ("effects", {"reverb": {}}),
     ("effects", {"rubato": {"depth": float("inf")}})],
)
def test_a_wrong_setting_is_refused(key, value):
    with pytest.raises(ValueError):
        PerformanceConfig.from_dict({**BASE, key: value})


def test_overlapping_notes_of_one_pitch_keep_their_own_lengths_and_velocities():
    notes = (PerformedNote(0, 60, 4, 90), PerformedNote(1, 60, 1, 50), PerformedNote(1, 60, 2, 40))
    data = midi_bytes(Performance(96, (PerformedPart("keys", notes),)))
    found = sorted((n.beat, n.duration, n.velocity) for p in parse_midi(data).arrangement.parts for n in p.notes)
    assert found == [(0, 4, 90), (1, 1, 50), (1, 2, 40)]
