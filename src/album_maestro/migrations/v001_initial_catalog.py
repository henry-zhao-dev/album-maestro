"""Create the original catalog with a required album genre."""

import sqlite3


def upgrade(connection: sqlite3.Connection) -> None:
    connection.execute("""
        -- This table stores the database's single library record
        CREATE TABLE library (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            name TEXT NOT NULL
        )
        """)
    connection.execute("""
        -- Each row represents an album
        CREATE TABLE albums (
            id INTEGER PRIMARY KEY,
            reference TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            artist TEXT,
            composer TEXT,
            genre TEXT NOT NULL,
            url TEXT,
            file_source TEXT
        )
        """)
    connection.execute("""
        -- Each row represents a track inside an existing album
        CREATE TABLE tracks (
            id INTEGER PRIMARY KEY,
            -- Delete associated tracks automatically when their album is deleted
            album_id INTEGER NOT NULL REFERENCES albums(id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            title TEXT NOT NULL,
            artist TEXT,
            composer TEXT,
            genre TEXT,
            url TEXT,
            file_source TEXT,
            start_ms INTEGER,
            end_ms INTEGER,
            -- Each album can have only one track at a given position
            UNIQUE (album_id, position)
        )
        """)
    connection.execute("""
        -- Each row represents a chapter inside an existing track
        CREATE TABLE chapters (
            id INTEGER PRIMARY KEY,
            track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            title TEXT,
            start_ms INTEGER NOT NULL,
            end_ms INTEGER,
            UNIQUE (track_id, position)
        )
        """)
    connection.execute("CREATE INDEX albums_artist_idx ON albums (artist)")
    connection.execute("CREATE INDEX albums_composer_idx ON albums (composer)")
    connection.execute("CREATE INDEX albums_genre_idx ON albums (genre)")
