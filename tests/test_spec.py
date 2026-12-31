import unittest

from album_maestro.specs import SpecError
from album_maestro.specs.catalog import _parse_album, dump_album
from album_maestro.specs.parsing import format_timestamp, parse_timestamp


class AlbumTests(unittest.TestCase):
    def test_dump_album_preserves_editable_specification_shape(self):
        album = _parse_album(
            {
                "title": "Album",
                "artist": "Artist",
                "composer": "Composer",
                "genre": "Classical",
                "url": "https://example.com/full",
                "tracks": [
                    {
                        "title": "Opening",
                        "start": "1:02.500",
                        "chapters": [{"start": "1:03", "title": "Theme"}],
                    }
                ],
            }
        )

        exported = dump_album(album)
        self.assertEqual(
            list(exported), ["title", "artist", "composer", "genre", "url", "tracks"]
        )
        self.assertEqual(
            exported,
            {
                "title": "Album",
                "artist": "Artist",
                "composer": "Composer",
                "genre": "Classical",
                "url": "https://example.com/full",
                "tracks": [
                    {
                        "title": "Opening",
                        "start": "1:02.500",
                        "chapters": [{"start": "1:03", "title": "Theme"}],
                    }
                ],
            },
        )

    def test_resolves_album_defaults_and_track_overrides(self):
        album = _parse_album(
            {
                "title": "Symphony No. 5",
                "artist": "Skidmore College Orchestra",
                "composer": "Ludwig van Beethoven",
                "genre": "Classical",
                "url": "https://example.com/full",
                "tracks": [
                    {"title": "I. Allegro", "start": "0:04", "end": "8:30"},
                    {
                        "title": "II. Andante",
                        "artist": "Guest Orchestra",
                        "composer": "Another Composer",
                        "genre": "Romantic",
                        "url": "https://example.com/other",
                        "start": "8:30",
                    },
                ],
            }
        )

        tracks = album.requests()

        self.assertEqual(album.artist, "Skidmore College Orchestra")
        self.assertEqual(album.composer, "Ludwig van Beethoven")
        self.assertEqual(album.resolved_album_artist(), "Skidmore College Orchestra")
        self.assertEqual(tracks[0].url, "https://example.com/full")
        self.assertEqual(tracks[0].artist, "Skidmore College Orchestra")
        self.assertEqual(tracks[0].composer, "Ludwig van Beethoven")
        self.assertEqual(tracks[0].genre, "Classical")
        self.assertEqual(tracks[0].track_number, 1)
        self.assertEqual(tracks[0].track_total, 2)
        self.assertEqual(tracks[0].metadata()["track"], "1/2")
        self.assertEqual(tracks[1].artist, "Guest Orchestra")
        self.assertEqual(tracks[1].album_artist, "Skidmore College Orchestra")
        self.assertEqual(tracks[1].composer, "Another Composer")
        self.assertEqual(tracks[1].genre, "Romantic")
        self.assertEqual(tracks[1].start_ms, 510_000)

    def test_round_trips_reference_urls_and_file_sources(self):
        album = _parse_album(
            {
                "title": "Album",
                "genre": "Classical",
                "url": "https://example.com/album",
                "file_source": "album.m4a",
                "tracks": [
                    {
                        "title": "Opening",
                        "url": "https://example.com/opening",
                        "file_source": "opening.m4a",
                    }
                ],
            }
        )

        self.assertEqual(album.url, "https://example.com/album")
        self.assertEqual(album.file_source, "album.m4a")
        self.assertEqual(album.tracks[0].url, "https://example.com/opening")
        self.assertEqual(album.tracks[0].file_source, "opening.m4a")
        self.assertEqual(
            dump_album(album),
            {
                "title": "Album",
                "genre": "Classical",
                "url": "https://example.com/album",
                "file_source": "album.m4a",
                "tracks": [
                    {
                        "title": "Opening",
                        "url": "https://example.com/opening",
                        "file_source": "opening.m4a",
                    }
                ],
            },
        )

    def test_resolves_local_sources_without_reference_urls(self):
        album = _parse_album(
            {
                "title": "Local Album",
                "genre": "Classical",
                "file_source": "album.m4a",
                "tracks": [
                    {"title": "Opening"},
                    {"title": "Second", "file_source": "second.m4a"},
                ],
            }
        )

        tracks = album.requests()

        self.assertIsNone(tracks[0].url)
        self.assertEqual(tracks[0].file_source, "album.m4a")
        self.assertIsNone(tracks[1].url)
        self.assertEqual(tracks[1].file_source, "second.m4a")

    def test_accepts_local_source_without_reference_url(self):
        album = _parse_album(
            {
                "title": "Local Album",
                "genre": "Classical",
                "file_source": "album.m4a",
                "tracks": [{"title": "Opening"}],
            }
        )

        self.assertEqual(album.file_source, "album.m4a")
        self.assertIsNone(album.url)
        self.assertIsNone(album.tracks[0].url)

    def test_defaults_compilation_to_various_artists(self):
        album = _parse_album(
            {
                "title": "Best of Romantic",
                "artist": None,
                "genre": "Classical",
                "tracks": [
                    {"title": "Brahms", "artist": "Johannes Brahms", "url": "one"},
                    {"title": "Schubert", "artist": "Franz Schubert", "url": "two"},
                ],
            }
        )

        tracks = album.requests()

        self.assertEqual(
            [track.artist for track in tracks], ["Johannes Brahms", "Franz Schubert"]
        )
        self.assertEqual(
            [track.album_artist for track in tracks], ["Various Artists"] * 2
        )
        self.assertIsNone(album.composer)

    def test_album_artist_prefers_explicit_then_shared_track_artist_then_composer(self):
        cases = [
            ("Ensemble", "Gould", "Ensemble"),
            (None, "Gould", "Gould"),
            (None, "Schiff", "Bach"),
            (None, None, "Bach"),
        ]
        for artist, second_artist, expected in cases:
            with self.subTest(artist=artist, second_artist=second_artist):
                album = _parse_album(
                    {
                        "title": "Variations",
                        "artist": artist,
                        "composer": "Bach",
                        "file_source": "variations.flac",
                        "tracks": [
                            {"title": "Aria", "artist": "Gould"},
                            {"title": "Variation 1", "artist": second_artist},
                        ],
                    }
                )
                self.assertEqual(album.artist, expected)
                for track in album.requests():
                    self.assertEqual(track.album_artist, expected)
                self.assertEqual(album.requests()[0].artist, "Gould")

    def test_shared_composer_supplies_album_and_track_credits(self):
        album = _parse_album(
            {
                "title": "Suite",
                "file_source": "suite.flac",
                "tracks": [
                    {"title": "Prelude", "composer": "Bach"},
                    {"title": "Allemande", "composer": "Bach"},
                ],
            }
        )
        self.assertEqual(album.composer, "Bach")
        self.assertEqual(album.artist, "Bach")
        for track in album.requests():
            self.assertEqual(track.composer, "Bach")
            self.assertEqual(track.artist, "Bach")
            self.assertEqual(track.album_artist, "Bach")

    def test_composer_inference_preserves_explicit_credits_and_requires_agreement(self):
        cases = [
            (None, "Bach", "Bach"),
            ("Handel", "Bach", "Handel"),
            (None, "Handel", None),
            (None, None, None),
        ]
        for composer, second, expected in cases:
            with self.subTest(composer=composer, second=second):
                album = _parse_album(
                    {
                        "title": "Recital",
                        "artist": "Gould",
                        "composer": composer,
                        "file_source": "recital.flac",
                        "tracks": [
                            {"title": "Prelude", "composer": "Bach"},
                            {"title": "Fugue", "composer": second},
                        ],
                    }
                )
                self.assertEqual(album.composer, expected)
                self.assertEqual(album.artist, "Gould")
                self.assertEqual(album.requests()[0].composer, "Bach")

    def test_composer_becomes_album_artist_when_artist_is_missing(self):
        album = _parse_album(
            {
                "title": "Composer Collection",
                "composer": "Johann Sebastian Bach",
                "genre": "Baroque",
                "tracks": [{"title": "Prelude", "url": "https://example.com"}],
            }
        )

        track = album.requests()[0]

        self.assertEqual(album.artist, "Johann Sebastian Bach")
        self.assertEqual(track.artist, "Johann Sebastian Bach")
        self.assertEqual(track.album_artist, "Johann Sebastian Bach")
        self.assertEqual(track.composer, "Johann Sebastian Bach")
        self.assertEqual(track.genre, "Baroque")

    def test_rejects_track_without_url_or_source(self):
        with self.assertRaises(SpecError):
            _parse_album(
                {
                    "title": "Album",
                    "artist": "Artist",
                    "genre": "Pop",
                    "tracks": [{"title": "Song"}],
                }
            )

    def test_accepts_album_without_genre(self):
        album = _parse_album(
            {"title": "Album", "tracks": [{"title": "Song", "url": "url"}]}
        )
        self.assertIsNone(album.genre)
        tags = album.requests()[0].metadata()
        self.assertEqual(tags["genre"], "Unknown Genre")
        self.assertNotIn("composer", tags)
        self.assertNotIn("genre", dump_album(album))

    def test_accepts_null_album_metadata(self):
        album = _parse_album(
            {
                "title": "Album",
                "artist": None,
                "composer": None,
                "genre": None,
                "tracks": [{"title": "Song", "genre": "Jazz", "url": "url"}],
            }
        )
        exported = dump_album(album)
        for field in ("artist", "composer", "genre"):
            self.assertIsNone(getattr(album, field))
            self.assertNotIn(field, exported)
        self.assertEqual(album.requests()[0].genre, "Jazz")

    def test_accepts_display_names_for_all_credits(self):
        album = _parse_album(
            {
                "title": "Ocean Eyes",
                "artist": "Owl City",
                "genre": "Pop",
                "tracks": [
                    {
                        "title": "Cave In",
                        "artist": "Owl City feat. Someone",
                        "composer": "Adam Young",
                        "genre": "Synth-pop",
                        "url": "https://example.com",
                    }
                ],
            }
        )
        self.assertEqual(
            album.requests()[0].metadata()["artist"], "Owl City feat. Someone"
        )

    def test_schema_rejects_unknown_nested_fields(self):
        with self.assertRaisesRegex(
            SpecError, r"album\.tracks\[0\]\.chapters\[0\]: Additional properties"
        ):
            _parse_album(
                {
                    "title": "Album",
                    "artist": "Artist",
                    "genre": "Classical",
                    "url": "https://example.com",
                    "tracks": [
                        {
                            "title": "Song",
                            "chapters": [{"start": "0:00", "end": "1:00"}],
                        }
                    ],
                }
            )

    def test_album_schema_rejects_unknown_fields(self):
        with self.assertRaisesRegex(SpecError, "album: Additional properties"):
            _parse_album(
                {
                    "title": "Album",
                    "artist": "Artist",
                    "genre": "Pop",
                    "url": "https://example.com",
                    "tracks": [{"title": "Song"}],
                    "release_year": 2026,
                }
            )


class TimestampTests(unittest.TestCase):
    def test_formats_timestamps_for_specs_and_cli(self):
        self.assertEqual(format_timestamp(1_250), "0:01.250")
        self.assertEqual(format_timestamp(3_723_000), "1:02:03")
        self.assertEqual(format_timestamp(None), "—")

    def test_supported_timestamp_forms(self):
        self.assertEqual(parse_timestamp("1.25"), 1_250)
        self.assertEqual(parse_timestamp("02:03.5"), 123_500)
        self.assertEqual(parse_timestamp("1:02:03"), 3_723_000)

    def test_rejects_non_finite_timestamp(self):
        with self.assertRaises(SpecError):
            parse_timestamp("nan")


if __name__ == "__main__":
    unittest.main()
