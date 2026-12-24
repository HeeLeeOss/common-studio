"""Cases beside the acceptance tests: interrupted runs, undeclared results and files that must be left alone."""

import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from common_studio.catalog import Catalog, CatalogError, StageRunner

RID = "fixture-etude--plain"


def run(path, *stages):
    with Catalog(path) as catalog:
        runner = StageRunner(catalog)
        for name, func, kwargs in stages:
            runner.register(name, func, **kwargs)
        return runner.run(RID)


def nothing(ctx):
    pass


def test_a_stage_stays_stale_when_the_run_that_reran_its_upstream_never_reached_it(tmp_path):
    path = tmp_path / "catalogue.sqlite"
    run(path, ("one", nothing, {"seed": 1}), ("two", nothing, {}))
    run(path, ("one", nothing, {"seed": 2}))  # as if the process died before "two"
    result = run(path, ("one", nothing, {"seed": 2}), ("two", nothing, {}))
    assert result.skipped == ("one",) and result.ran == ("two",)


def test_an_interrupt_is_recorded_and_raised(tmp_path):
    def interrupted(ctx):
        raise KeyboardInterrupt

    path = tmp_path / "catalogue.sqlite"
    with pytest.raises(KeyboardInterrupt):
        run(path, ("one", interrupted, {}))
    with Catalog(path) as catalog:
        assert [(e.stage, e.passed) for e in catalog.events()] == [("one", False)]


@pytest.mark.parametrize("declared", ["inputs", "outputs"])
def test_a_missing_declared_file_fails_the_stage(tmp_path, declared):
    result = run(tmp_path / "catalogue.sqlite", ("one", nothing, {declared: [tmp_path / "absent"]}))
    assert not result.passed and result.stage == "one"
    assert isinstance(result.error, FileNotFoundError)


def test_a_failing_migration_leaves_the_file_as_it_was(tmp_path):
    path = tmp_path / "catalogue.sqlite"
    with pytest.raises(sqlite3.OperationalError):
        Catalog(path, migrations=((1, "CREATE TABLE a (x);"), (2, "NOT SQL;")))
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (0,)
        assert db.execute("SELECT name FROM sqlite_master").fetchall() == []


def test_a_catalogue_from_newer_code_is_refused(tmp_path):
    path = tmp_path / "catalogue.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA user_version = 99")
    with pytest.raises(CatalogError):
        Catalog(path)


def ingest_run(path, inputs, func=nothing):
    with Catalog(path) as catalog:
        runner = StageRunner(catalog)
        runner.register("ingest", func, inputs=inputs)
        result = runner.run(None)
        return result, catalog.events()


def test_an_ingest_with_several_inputs_records_the_hash_of_the_first(tmp_path):
    def refuse(ctx):
        raise ValueError("refused")

    score, evidence = tmp_path / "score.abc", tmp_path / "evidence.json"
    score.write_bytes(b"score")
    evidence.write_bytes(b"evidence")
    _, events = ingest_run(tmp_path / "catalogue.sqlite", [score, evidence], refuse)
    assert [(e.recording_id, e.input_hash, e.passed) for e in events] == [
        (None, hashlib.sha256(b"score").hexdigest(), False)]


@pytest.mark.parametrize("declared", [[], ["absent"], ["absent", "present"]])
def test_an_ingest_with_no_file_to_hash_records_no_input_hash(tmp_path, declared):
    (tmp_path / "present").write_text("here")
    _, events = ingest_run(tmp_path / "catalogue.sqlite", [tmp_path / name for name in declared])
    assert [(e.recording_id, e.input_hash) for e in events] == [(None, None)]


def test_an_event_with_a_recording_id_needs_an_input_hash(tmp_path):
    with Catalog(tmp_path / "catalogue.sqlite") as catalog:
        with pytest.raises(sqlite3.IntegrityError):
            catalog.append_event("one", RID, None, "failed", state_hash="a" * 64)
        assert catalog.events() == []


def copy(ctx):
    Path(ctx.outputs[0]).write_bytes(Path(ctx.inputs[0]).read_bytes())


def test_the_catalogue_holds_no_absolute_path(tmp_path):
    folder, elsewhere = tmp_path / "project", tmp_path / "elsewhere"
    (folder / "renders").mkdir(parents=True)
    elsewhere.mkdir()
    source = folder / "source.txt"
    source.write_text("notes")
    path = folder / "catalogue.sqlite"
    stages = [
        ("inside", copy, {"inputs": [source], "outputs": [folder / "renders" / "inside.out"]}),
        ("outside", copy, {"inputs": [source], "outputs": [elsewhere / "outside.out"]}),
    ]
    assert run(path, *stages).passed
    assert run(path, *stages).skipped == ("inside", "outside")
    with closing(sqlite3.connect(path)) as db:
        recorded = db.execute("SELECT path FROM event_output ORDER BY event_id").fetchall()
    assert recorded == [("renders/inside.out",), ("outside.out",)]
    assert str(tmp_path).encode() not in path.read_bytes()


def test_a_project_folder_that_was_moved_is_still_skipped(tmp_path):
    def stages(folder):
        return ("one", copy, {"inputs": [folder / "source.txt"], "outputs": [folder / "one.out"]})

    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    (old / "source.txt").write_text("notes")
    run(old / "catalogue.sqlite", stages(old))
    old.rename(new)
    assert run(new / "catalogue.sqlite", stages(new)).skipped == ("one",)


def test_a_stage_name_is_registered_once(tmp_path):
    with Catalog(tmp_path / "catalogue.sqlite") as catalog:
        runner = StageRunner(catalog)
        runner.register("one", nothing)
        with pytest.raises(ValueError, match="already registered"):
            runner.register("one", nothing)
        assert runner.run(RID).ran == ("one",)


@pytest.mark.parametrize("inputs, outputs", [
    ([], ["first.out"]),             # another stage's output
    ([], ["source.txt"]),            # another stage's input
    (["same"], ["same"]),            # its own input
    ([], ["twice", "twice"]),        # one file declared twice
    ([], ["sub/../first.out"]),      # another spelling of a taken file
])
def test_colliding_outputs_are_refused(tmp_path, inputs, outputs):
    with Catalog(tmp_path / "catalogue.sqlite") as catalog:
        runner = StageRunner(catalog)
        runner.register("first", nothing, inputs=[tmp_path / "source.txt"], outputs=[tmp_path / "first.out"])
        with pytest.raises(ValueError, match="an output is a new file"):
            runner.register("second", nothing, inputs=[tmp_path / name for name in inputs],
                            outputs=[tmp_path / name for name in outputs])
        # The refused stage was not added.
        runner.register("second", nothing, inputs=[tmp_path / "first.out"])
