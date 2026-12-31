import json
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from album_maestro.cli import _shell_parser, main
from album_maestro.library import Library
from album_maestro.models import Album, AlbumTrack
from album_maestro.shell import AlbumShell


class ShellTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        _create_album_library(self.root)

    def session(self, *lines):
        output = StringIO()
        with (
            patch("builtins.input", side_effect=lines),
            redirect_stdout(output),
        ):
            self.assertEqual(main([str(self.root)]), 0)
        return output.getvalue()

    def test_help_errors_and_interrupts_keep_the_session_open(self):
        with redirect_stderr(StringIO()):
            output = self.session(
                "help",
                "help search",
                "show",
                'search "',
                KeyboardInterrupt(),
                'search --artist "van Beethoven"',
                EOFError(),
            )
        self.assertIn("--artist", output)
        self.assertIn("Cancelled", output)
        self.assertIn("symphony", output)

    def test_blank_input_does_not_repeat_and_quit_stops_dispatch(self):
        output = self.session("status", "", "quit", "status", EOFError())
        self.assertEqual(output.count("Missing spec  symphony"), 1)

    def test_argument_completion(self):
        library = Library.load(self.root)
        shell = AlbumShell(library, _shell_parser(library))
        self.assertIn("search", shell.completenames("sea"))
        self.assertNotIn("init", shell.complete_help(""))
        (self.root / "My Albums").mkdir()
        for line, expected in [
            ("show sy", "symphony"),
            ("new sy", "symphony"),
            ("process sy", "symphony"),
            ("process --output sp", "specs/"),
            ("process --output My", "'My Albums/'"),
            ("sync --p", "--prune"),
            ("search --art", "--artist"),
        ]:
            with self.subTest(line=line):
                word = line.split()[-1]
                result = shell.completedefault(
                    word, line, len(line) - len(word), len(line)
                )
                self.assertIn(expected, result)

    def test_legacy_catalog_without_specs_cannot_be_pruned(self):
        (self.root / "specs").rmdir()
        self.assertIn("Missing spec  symphony", self.session("status", "exit"))
        self.assertEqual(main([str(self.root), "sync", "--prune"]), 1)
        self.assertTrue(Library.load(self.root).album_exists("symphony"))

    def test_recover_edit_and_search_in_one_session(self):
        self.session("new symphony", "exit")
        path = self.root / "specs/symphony.json"
        data = json.loads(path.read_text())
        self.assertEqual(len(data["tracks"]), 2)
        data["title"] = "New Title"
        path.write_text(json.dumps(data))
        output = self.session("status", "sync", "search --title New", "specs", "exit")
        self.assertIn("Modified  symphony", output)
        self.assertIn("New Title", output)
        self.assertIn("specs/symphony.json", output)
        self.assertEqual(Library.load(self.root).album_references(), ["symphony"])

    def test_missing_library_does_not_start_a_shell(self):
        with patch("album_maestro.cli.AlbumShell") as prompt:
            self.assertEqual(main([str(self.root / "missing")]), 1)
            prompt.assert_not_called()


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.library = Library(self.root, "Test")
        self.library.initialize()
        self.spec = self.root / "specs/my-album.json"
        self.assertEqual(self.command("new", "my-album"), 0)
        draft = json.loads(self.spec.read_text())
        self.assertIsNone(draft["file_source"])
        draft["file_source"] = "my-album.m4a"
        self.spec.write_text(json.dumps(draft))
        (self.root / "sources/my-album/my-album.m4a").touch()

    def command(self, *args):
        self.output = StringIO()
        with redirect_stdout(self.output):
            return main([str(self.root), *args])

    def test_new_status_sync_and_no_rewrite(self):
        self.assertEqual(self.command("status"), 0)
        self.assertIn("New  my-album", self.output.getvalue())
        self.assertEqual(self.library.album_references(), [])
        self.assertEqual(self.command("sync"), 0)
        self.assertEqual(self.command("list"), 0)
        self.assertIn("My Album", self.output.getvalue())
        self.spec.write_text(json.dumps(json.loads(self.spec.read_text())))
        with patch.object(Library, "create_album") as create:
            self.assertEqual(self.command("sync"), 0)
            create.assert_not_called()

    @patch("album_maestro.commands.process.pipeline.create_track")
    def test_same_filename_resolves_per_album_for_inherited_and_track_sources(
        self, create
    ):
        self.assertEqual(self.command("new", "bach/other"), 0)
        first = self.root / "sources/my-album/disc.m4a"
        second = self.root / "sources/other/disc.m4a"
        first.touch()
        self.spec.write_text(
            json.dumps(
                {
                    "title": "First",
                    "file_source": "disc.m4a",
                    "tracks": [{"title": "Opening", "start": "0:00"}],
                }
            )
        )
        (self.spec.parent / "bach/other.json").write_text(
            json.dumps(
                {
                    "title": "Second",
                    "tracks": [{"title": "Opening", "file_source": "disc.m4a"}],
                }
            )
        )
        self.assertEqual(self.command("status"), 1)
        second.touch()
        self.assertEqual(self.command("sync"), 0)
        self.assertEqual(self.library.load_album("my-album").file_source, "disc.m4a")
        self.assertEqual(
            self.library.load_album("other").tracks[0].file_source, "disc.m4a"
        )
        self.assertEqual(self.command("process", "my-album", "other"), 0)
        self.assertEqual(
            [call.args[1] for call in create.call_args_list],
            [first.resolve(), second.resolve()],
        )

    def test_invalid_draft_does_not_block_valid_album_or_allow_pruning(self):
        self.library.create_album(Album(title="Old", artist=None, tracks=()))
        (self.spec.parent / "draft.json").write_text("{")
        self.assertEqual(self.command("sync", "--prune"), 1)
        self.assertEqual(set(self.library.album_references()), {"old", "my-album"})

    def test_new_in_composer_folder_uses_filename_as_reference(self):
        self.assertEqual(self.command("new", "Classical/J S Bach/goldberg"), 0)
        (self.root / "sources/goldberg/goldberg.m4a").touch()
        path = self.spec.parent / "Classical/J S Bach/goldberg.json"
        draft = json.loads(path.read_text())
        self.assertEqual(draft["title"], "Goldberg")
        self.assertIsNone(draft["file_source"])
        self.assertEqual(self.command("status"), 1)
        draft["tracks"][0]["file_source"] = "goldberg.m4a"
        path.write_text(json.dumps(draft))
        self.assertEqual(self.command("new", "other/goldberg"), 1)
        self.assertEqual(self.command("sync"), 0)
        self.assertEqual(self.library.load_album("goldberg").title, "Goldberg")
        path.unlink()
        self.assertEqual(self.command("new", "Bach/goldberg"), 0)
        self.assertTrue((self.spec.parent / "Bach/goldberg.json").is_file())

    def test_new_never_overwrites_or_escapes_specs(self):
        self.spec.write_text("draft")
        self.assertEqual(self.command("new", "my-album"), 1)
        self.assertEqual(self.spec.read_text(), "draft")
        self.assertEqual(self.command("new", "../escape"), 1)
        self.assertEqual(self.command("new", str(self.root / "escape")), 1)
        (self.spec.parent / "link").symlink_to(self.root, target_is_directory=True)
        self.assertEqual(self.command("new", "link/escape"), 1)
        self.assertFalse((self.root / "escape.json").exists())

    def test_invalid_file_preserves_last_valid_version(self):
        self.assertEqual(self.command("sync"), 0)
        (self.root / "sources/my-album/my-album.m4a").unlink()
        self.assertEqual(self.command("status"), 1)
        self.spec.write_text("{")
        self.assertEqual(self.command("sync", "--prune"), 1)
        self.assertEqual(self.library.load_album("my-album").title, "My Album")

    def test_nested_duplicate_filenames_and_pruning(self):
        nested = self.spec.parent / "nested"
        nested.mkdir()
        copy = nested / self.spec.name
        copy.write_bytes(self.spec.read_bytes())
        self.assertEqual(self.command("sync"), 1)
        self.assertEqual(self.library.album_references(), [])
        self.spec.unlink()
        self.assertEqual(self.command("sync"), 0)
        copy.unlink()
        self.assertEqual(self.command("sync"), 0)
        self.assertTrue(self.library.album_exists("my-album"))
        self.spec.write_text("invalid")
        self.assertEqual(self.command("sync", "--prune"), 1)
        self.assertTrue(self.library.album_exists("my-album"))
        self.spec.unlink()
        self.assertEqual(self.command("sync", "--prune"), 0)
        self.assertEqual(self.library.album_references(), [])
        self.assertTrue((self.root / "sources/my-album/my-album.m4a").exists())


class HelpTests(unittest.TestCase):
    def test_no_arguments_prints_root_help(self):
        output = StringIO()
        with redirect_stdout(output):
            result = main([])
        self.assertEqual(result, 0)
        self.assertIn(
            "Turn recordings into albums you can browse and play.",
            output.getvalue(),
        )
        self.assertIn("Initialize a library directory.", output.getvalue())
        self.assertIn("Create an editable JSON specification.", output.getvalue())
        self.assertIn(
            "Apply valid JSON specifications to the catalog.", output.getvalue()
        )
        self.assertIn("Show the Album Maestro version.", output.getvalue())

    def test_help_after_command_is_handled_by_command_parser(self):
        for arguments, usage, detail in (
            (["init", "-h"], "usage: album-maestro init", "--name"),
            (["sources", "-h"], "usage: album-maestro sources", "help"),
            (["process", "-h"], "usage: album-maestro process", "--output"),
        ):
            with self.subTest(command=arguments[0]):
                output = StringIO()
                with redirect_stdout(output), self.assertRaises(SystemExit) as context:
                    main(arguments)
                self.assertEqual(context.exception.code, 0)
                self.assertIn(usage, output.getvalue())
                self.assertIn(detail, output.getvalue())


class InitCommandTests(unittest.TestCase):
    def test_init_and_sync_need_only_the_library_name(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(main(["init", directory, "--name", "Music"]), 0)
            self.assertEqual(main([directory, "sync"]), 0)
            self.assertFalse((root / "library.json").exists())
            self.assertEqual(Library.load(root).name, "Music")
            with sqlite3.connect(root / "album-maestro.db") as connection:
                columns = connection.execute("PRAGMA table_info(library)")
                self.assertEqual([row[1] for row in columns], ["id", "name"])

    def test_init_uses_directory_name_by_default(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "collection"
            result = main(["init", str(root)])
            self.assertEqual(result, 0)
            with sqlite3.connect(root / "album-maestro.db") as connection:
                self.assertEqual(
                    connection.execute("SELECT name FROM library").fetchone(),
                    ("collection",),
                )


class VersionCommandTests(unittest.TestCase):
    @patch("album_maestro.commands.version.package_version", return_value="0.2.1")
    def test_version_prints_installed_package_version(self, _package_version):
        output = StringIO()
        with redirect_stdout(output):
            result = main(["version"])

        self.assertEqual(result, 0)
        self.assertEqual(output.getvalue(), "0.2.1\n")


class ProcessArgumentTests(unittest.TestCase):
    def test_process_all_is_accepted_by_the_parser(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "library"
            library = Library(root=root, name="Music")
            library.initialize()
            library.create_album(
                Album(title="Album", artist="Artist", genre="Pop", tracks=())
            )

            result = main([str(root), "process", "--all"])

        self.assertEqual(result, 0)

    def test_process_rejects_album_references_with_all(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "library"
            Library(root=root, name="Music").initialize()

            result = main([str(root), "process", "album", "--all"])

        self.assertEqual(result, 1)


class ProcessCommandTests(unittest.TestCase):
    @patch("album_maestro.commands.process.pipeline.create_track")
    def test_process_skips_existing_tracks_unless_overwriting(self, create_track):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "library"
            library = Library(root=root, name="Music")
            library.initialize()
            library.album_source_dir("album").mkdir()
            (library.album_source_dir("album") / "recording.m4a").write_bytes(b"audio")
            library.create_album(
                Album(
                    title="Album",
                    artist="Artist",
                    genre="Pop",
                    file_source="recording.m4a",
                    tracks=(AlbumTrack(title="Opening"),),
                )
            )
            output = root / "custom" / "Artist" / "Album" / "Opening.m4a"
            output.parent.mkdir(parents=True)
            output.write_bytes(b"existing")
            args = [str(root), "process", "--output", "custom"]
            self.assertEqual(main([*args, "album"]), 0)
            create_track.assert_not_called()
            self.assertEqual(output.read_bytes(), b"existing")

            self.assertEqual(main([*args, "--all", "--overwrite"]), 0)
            create_track.assert_called_once()

    @patch("album_maestro.commands.process.pipeline.create_track")
    def test_process_uses_local_source_without_downloading(self, create_track):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "library"
            library = Library(root=root, name="Music")
            library.initialize()
            library.album_source_dir("album").mkdir()
            source = library.album_source_dir("album") / "recording.m4a"
            source.write_bytes(b"audio")
            library.create_album(
                Album(
                    title="Album",
                    artist="Artist",
                    genre="Classical",
                    file_source="recording.m4a",
                    tracks=(AlbumTrack(title="Opening"),),
                )
            )
            output = root / "tracks"
            create_track.return_value = output / "Artist" / "Album" / "Opening.m4a"

            result = main([str(root), "process", "album"])

        self.assertEqual(result, 0)
        create_track.assert_called_once()
        request, resolved_source, destination, work_dir = create_track.call_args.args
        self.assertIsNone(request.url)
        self.assertEqual(request.file_source, "recording.m4a")
        self.assertEqual(resolved_source, source.resolve())
        self.assertEqual(destination, output.resolve())
        self.assertFalse(work_dir.exists())

    @patch("album_maestro.commands.process.pipeline.create_track")
    def test_process_continues_after_one_track_fails(self, create_track):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "library"
            library = Library(root=root, name="Music")
            library.initialize()
            library.album_source_dir("album").mkdir()
            (library.album_source_dir("album") / "recording.m4a").write_bytes(b"audio")
            library.create_album(
                Album(
                    title="Album",
                    artist="Artist",
                    genre="Classical",
                    file_source="recording.m4a",
                    tracks=(
                        AlbumTrack(title="Opening"),
                        AlbumTrack(title="Second"),
                    ),
                )
            )
            create_track.side_effect = [RuntimeError("broken source"), Path("done")]

            result = main([str(root), "process", "album"])

        self.assertEqual(result, 1)
        self.assertEqual(create_track.call_count, 2)


class AlbumCommandTests(unittest.TestCase):
    def test_search_filters_by_artist(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "library"
            library = Library(root=root, name="Music")
            library.initialize()
            library.create_album(
                Album(
                    title="Beethoven Symphony",
                    artist="Ludwig van Beethoven",
                    genre="Classical",
                    tracks=(),
                )
            )
            library.create_album(
                Album(title="Ocean Eyes", artist="Owl City", genre="Pop", tracks=())
            )
            output = StringIO()
            with redirect_stdout(output):
                result = main([str(root), "search", "--artist", "Beethoven"])

        self.assertEqual(result, 0)
        self.assertIn("beethoven-symphony", output.getvalue())
        self.assertNotIn("ocean-eyes", output.getvalue())

    def test_show_displays_album_and_tracks_from_sqlite(self):
        with tempfile.TemporaryDirectory() as temporary_dir:
            root = Path(temporary_dir) / "library"
            _create_album_library(root)
            output = StringIO()
            with redirect_stdout(output):
                result = main([str(root), "show", "symphony"])

        self.assertEqual(result, 0)
        self.assertIn("Title:          Symphony", output.getvalue())
        self.assertIn("Artist:         Ludwig van Beethoven", output.getvalue())
        self.assertIn("First", output.getvalue())
        self.assertIn("Second", output.getvalue())


def _create_album_library(root: Path) -> None:
    Library(root=root, name="Music").initialize()
    _write_album(root, "symphony", "Symphony")


def _write_album(root: Path, reference: str, title: str) -> None:
    library = Library.load(root)
    reference_from_title = library.create_album(
        Album(
            title=title,
            artist="Ludwig van Beethoven",
            composer="Ludwig van Beethoven",
            genre="Classical",
            url="https://example.com/full",
            tracks=(),
        )
    )
    if reference_from_title != reference:
        raise AssertionError(
            f"expected reference {reference!r}, got {reference_from_title!r}"
        )
    library.create_track(
        reference,
        AlbumTrack(title="First", start_ms=0, end_ms=60_000),
    )
    library.create_track(reference, AlbumTrack(title="Second", start_ms=60_000))


if __name__ == "__main__":
    unittest.main()
