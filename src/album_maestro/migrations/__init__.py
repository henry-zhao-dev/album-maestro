"""Forward-only SQLite catalog migrations, ordered by PRAGMA user_version."""

import sqlite3

from . import v001_initial_catalog, v002_optional_album_genre, v003_album_sources

# Append new migrations here. The one-based position is the schema version.
MIGRATIONS = (
    v001_initial_catalog.upgrade,
    v002_optional_album_genre.upgrade,
    v003_album_sources.upgrade,
)


def upgrade(connection: sqlite3.Connection) -> None:
    """Apply pending changes in the caller's transaction before any catalog work."""
    latest = len(MIGRATIONS)
    if connection.execute("PRAGMA user_version").fetchone()[0] == latest:
        return

    # Check again after acquiring the write lock in case another opener upgraded.
    connection.execute("BEGIN IMMEDIATE")
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if not 0 <= version <= latest:
        raise sqlite3.DatabaseError(f"Unsupported catalog schema version: {version}")

    for migrate in MIGRATIONS[version:]:
        migrate(connection)
    if connection.execute("PRAGMA foreign_key_check").fetchone():
        raise sqlite3.DatabaseError("Catalog contains broken foreign keys")
    connection.execute(f"PRAGMA user_version = {latest}")
