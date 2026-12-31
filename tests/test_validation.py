import tempfile
import unittest
from pathlib import Path

from album_maestro import validation
from album_maestro.models import AlbumTrack


class CatalogValidationTests(unittest.TestCase):
    def test_track_source_is_checked_when_a_library_is_available(self):
        track = AlbumTrack(title=" Song ", file_source=" song.m4a ")
        parsed = validation.validate_track(track)
        self.assertEqual(parsed.file_source, "song.m4a")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve() / "sources" / "album"
            with self.assertRaisesRegex(validation.ValidationError, "does not exist"):
                validation.validate_track(parsed, root)
            root.mkdir(parents=True)
            (root / "song.m4a").touch()
            saved = validation.validate_track(parsed, root)
            self.assertEqual(saved.file_source, "song.m4a")
            self.assertEqual(parsed.file_source, "song.m4a")

    def test_partial_edits_accept_only_fields_for_the_record_type(self):
        root = Path.cwd()
        for check, fields in (
            (validation.validate_album_fields, {"start_ms": 0}),
            (validation.validate_track_fields, {"position": 2}),
        ):
            with (
                self.subTest(fields=fields),
                self.assertRaisesRegex(
                    validation.ValidationError, "unsupported fields"
                ),
            ):
                check(fields, root)
        self.assertEqual(
            validation.validate_track_fields({"start_ms": 0, "genre": " "}, root),
            {"start_ms": 0, "genre": None},
        )
