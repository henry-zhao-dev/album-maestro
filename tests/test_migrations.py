import sqlite3
import unittest
from unittest.mock import patch

from album_maestro import migrations
from album_maestro.migrations import v001_initial_catalog


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("PRAGMA foreign_keys = ON")

    def create_v1_catalog(self):
        v001_initial_catalog.upgrade(self.db)
        self.db.execute("PRAGMA user_version = 1")

    def version(self):
        return self.db.execute("PRAGMA user_version").fetchone()[0]

    def test_fresh_catalog_and_repeated_upgrade(self):
        with self.db:
            migrations.upgrade(self.db)
        self.assertEqual(self.version(), 3)
        self.db.execute("PRAGMA query_only = ON")
        migrations.upgrade(self.db)
        self.assertFalse(self.db.in_transaction)

    def test_source_migration_keeps_conflicting_recordings_distinct(self):
        with self.db:
            self.create_v1_catalog()
            self.db.execute(
                "INSERT INTO albums (id, reference, title, genre, file_source) VALUES "
                "(1, 'one', 'One', 'Jazz', 'sources/live/disc.m4a'), "
                "(2, 'two', 'Two', 'Jazz', 'sources/disc.m4a')"
            )
            self.db.execute(
                "INSERT INTO tracks (album_id, position, title, file_source) VALUES "
                "(1, 1, 'First', 'sources/studio/disc.m4a'), "
                "(2, 1, 'Second', 'sources/disc.m4a')"
            )
        with self.db:
            migrations.upgrade(self.db)
        self.assertEqual(
            self.db.execute("SELECT file_source FROM albums ORDER BY id").fetchall(),
            [("sources/live/disc.m4a",), ("disc.m4a",)],
        )
        self.assertEqual(
            self.db.execute(
                "SELECT file_source FROM tracks ORDER BY album_id"
            ).fetchall(),
            [("sources/studio/disc.m4a",), ("disc.m4a",)],
        )

    def test_versioned_upgrade_preserves_data_constraints_and_indexes(self):
        with self.db:
            self.create_v1_catalog()
            self.db.execute(
                "INSERT INTO albums (id, reference, title, genre) VALUES "
                "(7, 'old', 'Old', 'Jazz'), (8, 'blank', 'Blank', '')"
            )
            self.db.execute(
                "INSERT INTO tracks (id, album_id, position, title) VALUES (9, 7, 1, 'Song')"
            )
            self.db.execute(
                "INSERT INTO chapters (track_id, position, start_ms) VALUES (9, 1, 0)"
            )
        with self.db:
            migrations.upgrade(self.db)
        self.assertEqual(self.version(), 3)
        self.assertEqual(
            self.db.execute("SELECT id, genre FROM albums ORDER BY id").fetchall(),
            [(7, "Jazz"), (8, None)],
        )
        self.assertEqual(
            self.db.execute("SELECT album_id FROM tracks").fetchall(), [(7,)]
        )
        self.assertEqual(
            self.db.execute("SELECT track_id FROM chapters").fetchall(), [(9,)]
        )
        indexes = {row[1] for row in self.db.execute("PRAGMA index_list(albums)")}
        self.assertTrue(
            {"albums_genre_idx", "albums_artist_idx", "albums_composer_idx"} <= indexes
        )
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                "INSERT INTO albums (reference, title) VALUES ('old', 'Other')"
            )
        self.db.execute("DELETE FROM albums WHERE id = 7")
        self.assertEqual(self.db.execute("SELECT * FROM chapters").fetchall(), [])

    @unittest.skipUnless(
        sqlite3.sqlite_version_info >= (3, 53, 0), "requires DROP NOT NULL"
    )
    def test_direct_upgrade_keeps_genre_column_and_custom_index(self):
        with self.db:
            self.create_v1_catalog()
            self.db.execute("CREATE INDEX custom_genre ON albums (genre)")
            self.db.execute(
                "INSERT INTO albums (reference, title, genre) VALUES ('old', 'Old', 'Jazz')"
            )
        before = self.db.execute("PRAGMA table_info(albums)").fetchall()
        with self.db:
            migrations.upgrade(self.db)
        after = self.db.execute("PRAGMA table_info(albums)").fetchall()
        self.assertEqual([c[1] for c in before], [c[1] for c in after])
        self.assertEqual(
            self.db.execute(
                "SELECT genre FROM albums INDEXED BY custom_genre"
            ).fetchone(),
            ("Jazz",),
        )
        self.db.execute("UPDATE albums SET genre = NULL")

    @patch.object(sqlite3, "sqlite_version_info", (3, 40, 1))
    def test_older_sqlite_fallback_preserves_genres(self):
        with self.db:
            self.create_v1_catalog()
            self.db.execute(
                "INSERT INTO albums (reference, title, genre) VALUES ('old', 'Old', 'Jazz')"
            )
        with self.db:
            migrations.upgrade(self.db)
        self.assertEqual(
            self.db.execute("SELECT genre FROM albums").fetchone(), ("Jazz",)
        )
        self.db.execute("UPDATE albums SET genre = NULL")

    @patch.object(sqlite3, "sqlite_version_info", (3, 40, 1))
    def test_failed_upgrade_rolls_back_ddl_and_version(self):
        with self.db:
            self.create_v1_catalog()
            # An extra index prevents SQLite from dropping the renamed column.
            self.db.execute("CREATE INDEX custom_genre ON albums (genre)")
        before = self.db.execute(
            "SELECT sql FROM sqlite_schema ORDER BY name"
        ).fetchall()
        with self.assertRaises(sqlite3.OperationalError), self.db:
            migrations.upgrade(self.db)
        self.assertEqual(self.version(), 1)
        self.assertEqual(
            self.db.execute("SELECT sql FROM sqlite_schema ORDER BY name").fetchall(),
            before,
        )

    def test_rejects_newer_catalog(self):
        self.db.execute("PRAGMA user_version = 999")
        with self.assertRaisesRegex(sqlite3.DatabaseError, "Unsupported"), self.db:
            migrations.upgrade(self.db)
        self.assertEqual(self.version(), 999)
