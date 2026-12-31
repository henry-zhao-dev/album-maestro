import json
import subprocess
from pathlib import Path
import unittest
from unittest.mock import patch

from album_maestro import audio
from album_maestro.models import Chapter


class M4ATests(unittest.TestCase):
    @patch("album_maestro.audio._run_command")
    def test_probe_selects_audio_and_artwork_without_video(self, run):
        run.return_value = json.dumps(
            {
                "format": {"duration": "12.3456"},
                "streams": [
                    {"index": 0, "codec_type": "video", "codec_name": "vp9"},
                    {"index": 1, "codec_type": "audio", "codec_name": "opus"},
                    {
                        "index": 2,
                        "codec_type": "video",
                        "codec_name": "mjpeg",
                        "disposition": {"attached_pic": 1},
                    },
                ],
            }
        )
        self.assertEqual(
            audio.inspect_audio(Path("in.webm")), audio.AudioInfo(12345, "opus", 2)
        )

    @patch("album_maestro.audio._run_command")
    def test_invalid_duration_returns_zero(self, run):
        run.return_value = json.dumps(
            {
                "format": {"duration": "nan"},
                "streams": [{"codec_type": "audio", "codec_name": "aac"}],
            }
        )
        self.assertEqual(audio.inspect_audio(Path("in.m4a")).duration_ms, 0)

    @patch("album_maestro.audio._run_command")
    def test_copy_compatible_audio_without_trimming(self, run):
        for codec in ("aac", "alac"):
            info = audio.AudioInfo(10000, codec)
            audio.prepare_m4a(Path("in.m4a"), Path("out.m4a"), info, 0, 10000)
            command = run.call_args.args[0]
            self.assertEqual(command[command.index("-c:a") + 1], "copy")
            self.assertNotIn("-ss", command)
            self.assertNotIn("-t", command)

    @patch("album_maestro.audio._run_command")
    def test_trim_alac_losslessly_without_rounding_to_packet_boundaries(self, run):
        info = audio.AudioInfo(3000, "alac")
        audio.prepare_m4a(Path("in.m4a"), Path("out.m4a"), info, 500, 2500)
        command = run.call_args.args[0]
        self.assertEqual(command[command.index("-c:a") + 1], "alac")

    @patch("album_maestro.audio._run_command")
    def test_encode_selected_range_and_keep_artwork(self, run):
        info = audio.AudioInfo(30000, "opus", 2)
        audio.prepare_m4a(Path("in.webm"), Path("out.m4a"), info, 5000, 20000)
        command = run.call_args.args[0]
        for flag, value in (
            ("-ss", "5.000"),
            ("-t", "15.000"),
            ("-c:a", "aac"),
            ("-b:a", "256k"),
        ):
            self.assertEqual(command[command.index(flag) + 1], value)
        self.assertEqual(
            [command[i + 1] for i, arg in enumerate(command) if arg == "-map"],
            ["0:a:0", "0:2"],
        )


class CommandFailureTests(unittest.TestCase):
    @patch("album_maestro.audio.subprocess.check_output")
    def test_metadata_failure_raises_audio_error(self, check_output):
        check_output.side_effect = subprocess.CalledProcessError(1, "ffmpeg", "bad")
        with self.assertRaisesRegex(audio.AudioError, "ffmpeg failed"):
            audio.add_metadata("input.m4a", "output.m4a", {"artist": "Bach"})

    @patch("album_maestro.audio.subprocess.check_output", return_value="")
    def test_metadata_maps_audio_and_optional_artwork(self, check_output):
        audio.add_metadata("input.m4a", "output.m4a", {"artist": "Bach"})

        command = check_output.call_args.args[0]
        map_values = [
            command[index + 1]
            for index, value in enumerate(command[:-1])
            if value == "-map"
        ]
        self.assertEqual(map_values, ["0:a:0", "0:v:0?"])


class MetadataEscapingTests(unittest.TestCase):
    def test_chapter_metadata_is_escaped(self):
        tag = audio._chapter_tag(Chapter(0, "A=B; C#", 1000))
        self.assertIn("TITLE=A\\=B\\; C\\#", tag)


if __name__ == "__main__":
    unittest.main()
