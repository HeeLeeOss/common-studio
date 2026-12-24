"""Cases beside the acceptance tests: interrupted runs, undeclared results and files that must be left alone."""

import sqlite3
from contextlib import closing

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
