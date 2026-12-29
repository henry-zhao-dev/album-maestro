import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from album_maestro import database
from album_maestro.library import Library, LibraryError
from album_maestro.migrations import v001_initial_catalog
from album_maestro.models import Album, AlbumTrack, Chapter


class InitializeLibraryTests(unittest.TestCase):
    def test_creates_sqlite_library(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "music"
            database_path = Library(root=root, name="My Music").initialize()

            self.assertEqual(database_path, root.resolve() / "album-maestro.db")
            self.assertTrue(database_path.is_file())
            self.assertFalse((root / "albums").exists())

            with sqlite3.connect(database_path) as connection:
                self.assertEqual(
                    connection.execute("SELECT name FROM library").fetchone(),
                    ("My Music",),
                )
                self.assertIn(
                    "file_source",
                    {row[1] for row in connection.execute("PRAGMA table_info(albums)")},
                )
                self.assertIn(
                    "file_source",
                    {row[1] for row in connection.execute("PRAGMA table_info(tracks)")},
                )

    def test_refuses_to_replace_existing_database(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            database_path = root / "album-maestro.db"
            database_path.write_text("existing", encoding="utf-8")

            with self.assertRaisesRegex(LibraryError, "already exists"):
                Library(root=root, name="Music").initialize()

            self.assertEqual(database_path.read_text(encoding="utf-8"), "existing")


class LoadLibraryTests(unittest.TestCase):
    def test_loads_library_from_sqlite(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            Library(root=root, name="Music").initialize()

            music_library = Library.load(root)

        self.assertEqual(music_library.root, root.resolve())
        self.assertEqual(
            music_library.database_path, root.resolve() / "album-maestro.db"
        )

    def test_loading_missing_database_does_not_create_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(LibraryError, "database does not exist"):
                Library.load(root)
            self.assertFalse((root / "album-maestro.db").exists())

    def test_load_expands_home_and_resolves_symlinked_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "Music #1"
            Library(root=root, name="Music").initialize()
            (Path(directory) / "link").symlink_to(root, target_is_directory=True)
            with patch.dict("os.environ", HOME=directory):
                loaded = Library.load("~/link")
            self.assertEqual(loaded.root, root.resolve())
            self.assertEqual(loaded.name, "Music")

    def test_rejects_incomplete_library_structure(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            (root / "album-maestro.db").touch()

            with self.assertRaisesRegex(LibraryError, "library"):
                Library.load(root)


class CatalogMutationTests(unittest.TestCase):
    def test_stores_relative_file_sources(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "library"
            library = Library(root=root, name="Music")
            library.initialize()
            source = library.sources_path / "recording.m4a"
            source.write_bytes(b"audio")

            library.create_album(
                Album(
                    title="Album",
                    artist="Artist",
                    genre="Classical",
                    file_source="sources/recording.m4a",
                    tracks=(),
                )
            )
            loaded = library.load_album("album")

        self.assertEqual(loaded.file_source, "sources/recording.m4a")

    def test_prepends_sources_to_bare_file_names(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "library"
            library = Library(root=root, name="Music")
            library.initialize()
            (library.sources_path / "recording.m4a").write_bytes(b"audio")

            library.create_album(
                Album(
                    title="Album",
                    artist="Artist",
                    genre="Classical",
                    file_source="recording.m4a",
                    tracks=(),
                )
            )
            loaded = library.load_album("album")

        self.assertEqual(loaded.file_source, "sources/recording.m4a")

    def test_resolves_existing_file_source_to_library_path(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "library"
            library = Library(root=root, name="Music")
            library.initialize()
            source = library.sources_path / "recording.m4a"
            source.write_bytes(b"audio")

            resolved = library.resolve_file_source("recording.m4a")

        self.assertEqual(resolved, source.resolve())

    def test_rejects_file_sources_outside_sources_directory(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "library"
            library = Library(root=root, name="Music")
            library.initialize()
            (root / "outside.m4a").write_bytes(b"audio")

            with self.assertRaisesRegex(LibraryError, "inside the sources directory"):
                library.create_album(
                    Album(
                        title="Album",
                        artist="Artist",
                        genre="Classical",
                        file_source="../outside.m4a",
                        tracks=(),
                    )
                )

    def test_partial_edits_preserve_sources_until_explicitly_cleared(self):
        with tempfile.TemporaryDirectory() as directory:
            library = Library(root=Path(directory), name="Music")
            library.initialize()
            (library.sources_path / "song.m4a").touch()
            library.create_album(Album(title="Album", artist=None, tracks=()))
            library.create_track("album", AlbumTrack(title="Song"))
            library.update_album("album", file_source=" song.m4a ")
            library.update_track("album", 1, file_source=" song.m4a ")
            library.update_album("album", artist=" Artist ")
            library.update_track("album", 1, title=" New Title ")
            album = library.load_album("album")
            self.assertEqual(album.artist, "Artist")
            self.assertEqual(album.tracks[0].title, "New Title")
            self.assertEqual(album.file_source, "sources/song.m4a")
            self.assertEqual(album.tracks[0].file_source, "sources/song.m4a")

            library.update_album("album", file_source=None)
            library.update_track("album", 1, file_source=" ")
            album = library.load_album("album")
            self.assertIsNone(album.file_source)
            self.assertIsNone(album.tracks[0].file_source)

    def test_source_edits_and_processing_recheck_files(self):
        with tempfile.TemporaryDirectory() as directory:
            library = Library(root=Path(directory), name="Music")
            library.initialize()
            source = library.sources_path / "live" / "song.m4a"
            source.parent.mkdir()
            source.touch()
            library.create_album(Album(title="Album", artist=None, tracks=()))
            library.create_track("album", AlbumTrack(title="Song"))
            library.update_track("album", 1, file_source=r" live\song.m4a ")
            stored = library.load_album("album").tracks[0].file_source
            self.assertEqual(stored, "sources/live/song.m4a")
            for invalid in (42, "/song.m4a", r"C:\song.m4a", "missing.m4a"):
                with self.subTest(value=invalid), self.assertRaises(LibraryError):
                    library.update_track("album", 1, file_source=invalid)
            self.assertEqual(library.load_album("album").tracks[0].file_source, stored)

            source.unlink()
            with self.assertRaisesRegex(LibraryError, "does not exist"):
                library.resolve_file_source(stored)
            outside = library.root / "outside.m4a"
            outside.touch()
            source.symlink_to(outside)
            with self.assertRaisesRegex(LibraryError, "inside the sources directory"):
                library.resolve_file_source(stored)

    def test_creates_album_in_sqlite(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            music_library = Library(root=root, name="Music")
            music_library.initialize()

            reference = music_library.create_album(
                Album(
                    title=" Symphony No. 5 ",
                    artist=" Ludwig van Beethoven ",
                    composer=" Ludwig van Beethoven ",
                    genre=" Classical ",
                    url=" https://example.com/full ",
                    tracks=(),
                )
            )

            album = music_library.load_album(reference)

        self.assertEqual(reference, "symphony-no-5")
        self.assertEqual(album.title, "Symphony No. 5")
        self.assertEqual(album.artist, "Ludwig van Beethoven")
        self.assertEqual(album.composer, "Ludwig van Beethoven")
        self.assertEqual(album.genre, "Classical")
        self.assertEqual(album.tracks, ())

    def test_lists_albums_in_title_order_with_track_counts(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            music_library = Library(root=root, name="Music")
            music_library.initialize()
            music_library.create_album(
                Album(title="Zeta", artist=None, genre="Classical", tracks=())
            )
            music_library.create_album(
                Album(title="Alpha", artist="Artist", genre="Pop", tracks=())
            )

            with sqlite3.connect(music_library.database_path) as connection:
                album_id = connection.execute(
                    "SELECT id FROM albums WHERE title = 'Alpha'"
                ).fetchone()[0]
                connection.execute(
                    "INSERT INTO tracks (album_id, position, title) VALUES (?, ?, ?)",
                    (album_id, 1, "Track One"),
                )

            albums = music_library.list_albums()

        self.assertEqual([album.title for album in albums], ["Alpha", "Zeta"])
        self.assertEqual(albums[0].track_count, 1)
        self.assertEqual(albums[0].artist, "Artist")
        self.assertEqual(albums[1].artist, None)

    def test_rejects_duplicate_album_reference(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            library = Library(root=Path(temporary_dir), name="Music")
            library.initialize()
            library.create_album(
                Album(title="Album", artist="Artist", genre="Pop", tracks=())
            )

            with self.assertRaisesRegex(LibraryError, "already exists"):
                library.create_album(
                    Album(title="Album", artist="Other Artist", genre="Pop", tracks=())
                )

    def test_creates_complete_album_from_model(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            library = Library(root=Path(temporary_dir), name="Music")
            library.initialize()
            album = Album(
                title="Imported Album",
                artist="Artist",
                composer="Composer",
                genre="Classical",
                url="https://example.com/recording",
                tracks=(
                    AlbumTrack(
                        title="Opening",
                        start_ms=1_000,
                        end_ms=5_000,
                        chapters=(Chapter(1_000, "Intro"),),
                    ),
                ),
            )

            reference = library.create_album(album)
            loaded = library.load_album(reference)

        self.assertEqual(reference, "imported-album")
        self.assertEqual(loaded.title, "Imported Album")
        self.assertEqual(loaded.tracks[0].url, None)
        self.assertEqual(loaded.tracks[0].chapters, (Chapter(1_000, "Intro"),))

    def test_overwrite_replaces_existing_album_graph(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            library = Library(root=Path(temporary_dir), name="Music")
            library.initialize()
            library.create_album(
                Album(title="Album", artist="Artist", genre="Pop", tracks=())
            )
            library.create_track("album", AlbumTrack(title="Stale Track"))

            replacement = Album(
                title="Album",
                artist="New Artist",
                genre="Jazz",
                tracks=(AlbumTrack(title="Fresh Track"),),
            )
            library.create_album(replacement, overwrite=True)
            loaded = library.load_album("album")

        self.assertEqual(loaded.artist, "New Artist")
        self.assertEqual(loaded.genre, "Jazz")
        self.assertEqual([track.title for track in loaded.tracks], ["Fresh Track"])

    def test_failed_overwrite_keeps_existing_album(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            library = Library(root=Path(temporary_dir), name="Music")
            library.initialize()
            library.create_album(
                Album(title="Album", artist="Artist", genre="Pop", tracks=())
            )
            library.create_track("album", AlbumTrack(title="Existing Track"))

            with self.assertRaisesRegex(ValueError, "title"):
                library.create_album(
                    Album(
                        title="Album",
                        artist="New Artist",
                        genre="Jazz",
                        tracks=(AlbumTrack(title=""),),
                    ),
                    overwrite=True,
                )

            loaded = library.load_album("album")

        self.assertEqual(loaded.artist, "Artist")
        self.assertEqual([track.title for track in loaded.tracks], ["Existing Track"])

    def test_deletes_album_and_cascades_tracks_and_chapters(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            library = Library(root=root, name="Music")
            library.initialize()
            library.create_album(
                Album(title="Album", artist="Artist", genre="Pop", tracks=())
            )
            library.create_track(
                "album",
                AlbumTrack(title="Track", chapters=(Chapter(0, "Opening", 1_000),)),
            )
            library.create_track("album", AlbumTrack(title="Second Track"))

            library.delete_album("album")

            self.assertEqual(library.list_albums(), [])
            with sqlite3.connect(library.database_path) as connection:
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM tracks").fetchone(),
                    (0,),
                )
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM chapters").fetchone(),
                    (0,),
                )
            with self.assertRaisesRegex(LibraryError, "album not found: album"):
                library.load_album("album")

    def test_delete_rejects_unknown_album_reference(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            library = Library(root=root, name="Music")
            library.initialize()

            with self.assertRaisesRegex(LibraryError, "album not found: missing"):
                library.delete_album("missing")

    def test_create_track_passes_only_checked_tracks_to_database(self):
        with tempfile.TemporaryDirectory() as directory:
            library = Library(root=Path(directory), name="Music")
            library.initialize()
            (library.sources_path / "song.m4a").touch()
            with patch.object(database, "create_track", return_value=1) as insert:
                with self.assertRaisesRegex(LibraryError, "track title"):
                    library.create_track("album", AlbumTrack(title=" "))
                with self.assertRaisesRegex(LibraryError, "track end"):
                    library.create_track(
                        "album", AlbumTrack(title="Song", start_ms=5, end_ms=4)
                    )
                insert.assert_not_called()

                library.create_track(
                    "album",
                    AlbumTrack(
                        title=" Song ",
                        artist=" ",
                        file_source="song.m4a",
                        chapters=(Chapter(0, " Intro "),),
                    ),
                )
                insert.assert_called_once_with(
                    library.database_path,
                    "album",
                    AlbumTrack(
                        title="Song",
                        file_source="sources/song.m4a",
                        chapters=(Chapter(0, "Intro"),),
                    ),
                )

    def test_validates_before_replacing_or_appending_tracks(self):
        invalid = AlbumTrack(title=" Track ", chapters=(Chapter(-1),))
        album = Album(title="Album", artist=None, tracks=(invalid,))
        self.assertEqual(invalid.title, " Track ")
        with tempfile.TemporaryDirectory() as directory:
            library = Library(root=Path(directory), name="Music")
            library.initialize()
            library.create_album(Album(title="Album", artist="Original", tracks=()))
            with self.assertRaisesRegex(LibraryError, "chapter start"):
                library.create_album(album, overwrite=True)
            with self.assertRaisesRegex(LibraryError, "chapter start"):
                library.create_track(
                    "album", AlbumTrack(title="Track", chapters=invalid.chapters)
                )
            stored = library.load_album("album")
            self.assertEqual(stored.artist, "Original")
            self.assertEqual(stored.tracks, ())

    def test_track_edits_validate_against_stored_bounds_and_chapters(self):
        with tempfile.TemporaryDirectory() as directory:
            library = Library(root=Path(directory), name="Music")
            library.initialize()
            library.create_album(Album(title="Album", artist=None, tracks=()))
            library.create_track(
                "album",
                AlbumTrack(
                    title=" Track ",
                    start_ms=10,
                    end_ms=40,
                    chapters=(Chapter(20, " Intro "),),
                ),
            )
            for edit in (
                {"title": " "},
                {"end_ms": 10},
                {"start_ms": 21},
                {"end_ms": 20},
            ):
                with self.subTest(edit=edit), self.assertRaises(LibraryError):
                    library.update_track("album", 1, **edit)
            track = library.load_album("album").tracks[0]
            self.assertEqual(track.title, "Track")
            self.assertEqual((track.start_ms, track.end_ms), (10, 40))
            self.assertEqual(track.chapters, (Chapter(20, "Intro"),))

    def test_metadata_fallbacks_do_not_change_catalog_values(self):
        album = Album(
            title="Album",
            artist=" ",
            composer=" Composer ",
            tracks=(AlbumTrack(title="Song", genre=" "),),
        )
        with tempfile.TemporaryDirectory() as temporary_dir:
            library = Library(root=Path(temporary_dir), name="Music")
            library.initialize()
            reference = library.create_album(album)
            album = library.load_album(reference)
        tags = album.requests()[0].metadata()
        self.assertEqual(tags["artist"], "Various Artists")
        self.assertEqual(tags["composer"], "Composer")
        self.assertEqual(tags["genre"], "Unknown Genre")
        self.assertIsNone(album.artist)
        self.assertIsNone(album.genre)
        self.assertIsNone(album.tracks[0].genre)

    def test_missing_genre_after_v1_upgrade(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir)
            library = Library(root=root, name="Music")
            with sqlite3.connect(root / "album-maestro.db") as connection:
                v001_initial_catalog.upgrade(connection)
                connection.execute("PRAGMA user_version = 1")
                connection.execute("INSERT INTO library VALUES (1, 'Music')")
                connection.execute(
                    "INSERT INTO albums (reference, title, genre) VALUES ('old', 'Old', 'Jazz')"
                )
            library.create_album(Album(title="Album", artist=None, tracks=()))
            self.assertEqual(library.load_album("old").genre, "Jazz")
            self.assertIsNone(library.load_album("album").genre)
            with sqlite3.connect(root / "album-maestro.db") as connection:
                metadata = connection.execute(
                    "SELECT artist, composer, genre FROM albums WHERE reference = 'album'"
                ).fetchone()
            self.assertEqual(metadata, (None, None, None))
            library.update_album("album", genre="Jazz")
            library.update_album("album", genre=None)
            self.assertIsNone(library.list_albums()[0].genre)

    def test_allows_blank_genre(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            library = Library(root=Path(temporary_dir), name="Music")
            library.initialize()
            library.create_album(Album(title="Album", artist="Artist", genre=" ", tracks=()))
            self.assertIsNone(library.load_album("album").genre)
            library.update_album("album", genre="Pop")
            library.update_album("album", genre=None)
            self.assertIsNone(library.list_albums()[0].genre)


if __name__ == "__main__":
    unittest.main()
