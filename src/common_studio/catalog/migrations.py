"""The numbered migrations of the catalogue.

A released migration is never edited: a change to the schema is a new ``(number, sql_script)`` pair at the end.
A script holds plain statements only. It must not begin or end a transaction, because the catalogue applies all
pending scripts and records the new version inside one.
"""

MIGRATIONS: tuple[tuple[int, str], ...] = (
    (1, """
        CREATE TABLE event (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            stage        TEXT NOT NULL,
            recording_id TEXT,
            input_hash   TEXT CHECK (input_hash IS NOT NULL OR recording_id IS NULL),
            state_hash   TEXT NOT NULL,
            verdict      TEXT NOT NULL CHECK (verdict IN ('passed', 'failed')),
            finished_at  TEXT NOT NULL
        );
        CREATE INDEX event_by_recording ON event (recording_id, stage, id);

        CREATE TABLE event_output (
            event_id INTEGER NOT NULL REFERENCES event (id),
            position INTEGER NOT NULL,
            path     TEXT NOT NULL,
            sha256   TEXT NOT NULL,
            PRIMARY KEY (event_id, position)
        );
    """),
)

SCHEMA_VERSION = MIGRATIONS[-1][0]
