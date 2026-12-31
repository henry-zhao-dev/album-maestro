"""Allow missing genres while preserving album IDs and dependent tracks."""

import sqlite3


def upgrade(connection: sqlite3.Connection) -> None:
    if sqlite3.sqlite_version_info >= (3, 53, 0):
        connection.execute("ALTER TABLE albums ALTER COLUMN genre DROP NOT NULL")
        connection.execute("UPDATE albums SET genre = NULL WHERE genre = ''")
        return

    # Replace only the column. Dropping the albums table would cascade to tracks.
    connection.execute("DROP INDEX IF EXISTS albums_genre_idx")
    connection.execute("ALTER TABLE albums RENAME COLUMN genre TO old_genre")
    connection.execute("ALTER TABLE albums ADD COLUMN genre TEXT")
    connection.execute("UPDATE albums SET genre = NULLIF(old_genre, '')")
    connection.execute("ALTER TABLE albums DROP COLUMN old_genre")
    connection.execute("CREATE INDEX albums_genre_idx ON albums (genre)")
