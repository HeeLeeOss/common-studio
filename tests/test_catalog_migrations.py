"""AC-12: the catalogue is one SQLite file in WAL mode, versioned in ``user_version`` and migrated in order.

The interface these tests expect from ``common_studio.catalog``:

* ``Catalog(path, migrations=MIGRATIONS)`` creates or opens the file and brings it up to date; it has ``close()`` and
  is a context manager.
* ``MIGRATIONS`` is a sequence of ``(number, sql_script)`` pairs numbered 1, 2, 3 ...
* ``SCHEMA_VERSION`` is the number of the last one.
"""

import sqlite3
from contextlib import closing

from common_studio.catalog import MIGRATIONS, SCHEMA_VERSION, Catalog


def query(path, sql):
    with closing(sqlite3.connect(path)) as db:
        return db.execute(sql).fetchall()


def version(path):
    return query(path, "PRAGMA user_version")[0][0]


def schema(path):
    return set(query(path, "SELECT type, name, sql FROM sqlite_master WHERE name != 'unrelated'"))


def assert_current(path):
    assert version(path) == SCHEMA_VERSION
    assert query(path, "PRAGMA journal_mode")[0][0] == "wal"
    assert schema(path), "the migrations create the catalogue's tables"


def test_migrations_are_numbered_from_one_up_to_the_schema_version():
    assert SCHEMA_VERSION >= 1
    assert [number for number, _ in MIGRATIONS] == list(range(1, SCHEMA_VERSION + 1))


def test_a_new_catalogue_is_one_file_in_wal_mode_at_the_current_version(tmp_path):
    path = tmp_path / "catalogue.sqlite"
    Catalog(path).close()
    assert [p.name for p in tmp_path.iterdir()] == ["catalogue.sqlite"]
    assert_current(path)


def test_an_empty_file_is_migrated(tmp_path):
    path = tmp_path / "catalogue.sqlite"
    path.write_bytes(b"")
    with Catalog(path):
        pass
    assert_current(path)


def test_a_version_0_file_is_migrated_and_keeps_what_it_held(tmp_path):
    path = tmp_path / "old.sqlite"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE unrelated (value TEXT)")
        db.execute("INSERT INTO unrelated VALUES ('kept')")
        db.commit()
    assert version(path) == 0

    Catalog(path).close()

    assert_current(path)
    assert query(path, "SELECT value FROM unrelated") == [("kept",)]
    fresh = tmp_path / "fresh.sqlite"
    Catalog(fresh).close()
    assert schema(path) == schema(fresh)


def test_opening_a_current_catalogue_again_changes_nothing(tmp_path):
    path = tmp_path / "catalogue.sqlite"
    Catalog(path).close()
    before = schema(path)
    Catalog(path).close()
    assert_current(path)
    assert schema(path) == before


STEPS = (
    (1, "CREATE TABLE step (name TEXT);"),
    (2, "ALTER TABLE step ADD COLUMN position INTEGER;"),
    (3, "INSERT INTO step (name, position) VALUES ('third', 3);"),
)


def test_migrations_are_applied_in_order(tmp_path):
    path = tmp_path / "catalogue.sqlite"
    Catalog(path, migrations=STEPS).close()
    assert version(path) == 3
    assert query(path, "SELECT name, position FROM step") == [("third", 3)]


def test_only_the_migrations_after_the_files_version_are_applied(tmp_path):
    path = tmp_path / "catalogue.sqlite"
    Catalog(path, migrations=STEPS[:1]).close()
    assert version(path) == 1
    Catalog(path, migrations=STEPS).close()
    Catalog(path, migrations=STEPS).close()
    assert version(path) == 3
    assert query(path, "SELECT name, position FROM step") == [("third", 3)]
