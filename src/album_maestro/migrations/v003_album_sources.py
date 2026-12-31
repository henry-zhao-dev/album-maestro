"""Store recording filenames without moving any audio files."""

import sqlite3
from collections import defaultdict
from pathlib import PurePosixPath


def upgrade(connection: sqlite3.Connection) -> None:
    """Leave ambiguous paths intact until the user resolves them in the spec."""
    rows = connection.execute("""
        SELECT id, NULL, file_source FROM albums WHERE file_source IS NOT NULL
        UNION ALL
        SELECT album_id, id, file_source FROM tracks WHERE file_source IS NOT NULL
        """).fetchall()

    paths = defaultdict(set)
    for album_id, _, source in rows:
        name = PurePosixPath(source).name
        paths[album_id, name.casefold()].add(source)

    for album_id, track_id, source in rows:
        name = PurePosixPath(source).name
        if source == name or len(paths[album_id, name.casefold()]) > 1:
            continue
        if track_id is None:
            connection.execute(
                "UPDATE albums SET file_source = ? WHERE id = ?", (name, album_id)
            )
        else:
            connection.execute(
                "UPDATE tracks SET file_source = ? WHERE id = ?", (name, track_id)
            )
