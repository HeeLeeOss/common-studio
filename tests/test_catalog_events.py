"""AC-13: one event for every stage execution, none for a skip, and a refused ingest recorded without an id.

The interface these tests expect from ``common_studio.catalog``:

* ``Catalog.events()`` returns every event in the order it was appended; ``Catalog.events(recording_id)`` returns
  those of one recording. An event has ``stage``, ``recording_id``, ``input_hash``, ``verdict`` (``"passed"`` or
  ``"failed"``) and ``finished_at`` (ISO 8601 text in UTC).
* ``StageRunner(catalog)``, ``register(name, func, inputs=..., outputs=...)`` and ``run(recording_id)``, with
  ``func(ctx)`` reading ``ctx.inputs`` and writing ``ctx.outputs``. A stage fails by raising.
"""

import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from common_studio.catalog import Catalog, StageRunner
from common_studio.ingest import EvidenceRefused, ingest_file
from common_studio.ingest.fixture_evidence import FILES, FIXTURES_DIR, evidence

RID = "fixture-etude--plain"
OTHER = "fixture-etude--other"


def copy_stage(ctx):
    Path(ctx.outputs[0]).write_bytes(Path(ctx.inputs[0]).read_bytes())


def two_stage_runner(catalog, folder):
    folder.mkdir(exist_ok=True)
    source = folder / "source.txt"
    if not source.exists():
        source.write_text("notes")
    runner = StageRunner(catalog)
    runner.register("first", copy_stage, inputs=[source], outputs=[folder / "first.out"])
    runner.register("second", copy_stage, inputs=[folder / "first.out"], outputs=[folder / "second.out"])
    return runner


def test_two_stages_append_one_event_each(tmp_path):
    before = datetime.now(timezone.utc)
    with Catalog(tmp_path / "catalogue.sqlite") as catalog:
        two_stage_runner(catalog, tmp_path / "work").run(RID)
        events = catalog.events(RID)
    after = datetime.now(timezone.utc)

    assert [(e.stage, e.recording_id, e.verdict) for e in events] == [
        ("first", RID, "passed"), ("second", RID, "passed")]
    for event in events:
        assert isinstance(event.input_hash, str) and event.input_hash
        finished = datetime.fromisoformat(event.finished_at)
        assert finished.utcoffset() == timedelta(0)
        assert before - timedelta(seconds=1) <= finished <= after + timedelta(seconds=1)


def test_events_are_kept_in_the_catalogue_file(tmp_path):
    path = tmp_path / "catalogue.sqlite"
    with Catalog(path) as catalog:
        two_stage_runner(catalog, tmp_path / "work").run(RID)
        written = [(e.stage, e.input_hash, e.finished_at) for e in catalog.events(RID)]
    with Catalog(path) as catalog:
        assert [(e.stage, e.input_hash, e.finished_at) for e in catalog.events(RID)] == written
    assert len(written) == 2


def test_a_skipped_stage_adds_no_event(tmp_path):
    with Catalog(tmp_path / "catalogue.sqlite") as catalog:
        two_stage_runner(catalog, tmp_path / "work").run(RID)
        result = two_stage_runner(catalog, tmp_path / "work").run(RID)
        assert tuple(result.skipped) == ("first", "second")
        assert len(catalog.events()) == 2


def test_events_are_listed_per_recording(tmp_path):
    with Catalog(tmp_path / "catalogue.sqlite") as catalog:
        two_stage_runner(catalog, tmp_path / "one").run(RID)
        two_stage_runner(catalog, tmp_path / "two").run(OTHER)
        assert [e.recording_id for e in catalog.events(RID)] == [RID, RID]
        assert [e.recording_id for e in catalog.events(OTHER)] == [OTHER, OTHER]
        assert [e.recording_id for e in catalog.events()] == [RID, RID, OTHER, OTHER]


def test_a_failed_execution_appends_an_event(tmp_path):
    def broken(ctx):
        raise RuntimeError("deliberate")

    with Catalog(tmp_path / "catalogue.sqlite") as catalog:
        runner = StageRunner(catalog)
        runner.register("broken", broken, inputs=[], outputs=[])
        runner.run(RID)
        runner.run(RID)
        assert [(e.stage, e.verdict) for e in catalog.events(RID)] == [("broken", "failed"), ("broken", "failed")]


def test_a_refused_ingest_is_recorded_with_no_id_and_the_hash_of_its_input_file(tmp_path):
    source = FIXTURES_DIR / FILES["musicxml"]
    incomplete = evidence("musicxml")
    del incomplete["composition"]
    refusals = []

    def ingest_stage(ctx):
        try:
            ingest_file(ctx.inputs[0], incomplete, out_dir=tmp_path / "works")
        except EvidenceRefused as error:
            refusals.append(error)
            raise

    with Catalog(tmp_path / "catalogue.sqlite") as catalog:
        runner = StageRunner(catalog)
        runner.register("ingest", ingest_stage, inputs=[source], outputs=[])
        result = runner.run(None)
        events = catalog.events()

    assert len(refusals) == 1
    assert not result.passed and result.stage == "ingest"
    assert [(e.stage, e.recording_id, e.verdict) for e in events] == [("ingest", None, "failed")]
    assert events[0].input_hash == hashlib.sha256(source.read_bytes()).hexdigest()
    assert datetime.fromisoformat(events[0].finished_at).utcoffset() == timedelta(0)
