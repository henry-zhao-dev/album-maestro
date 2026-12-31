"""Audio inspection and editing operations backed by FFmpeg."""

import json
import math
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from album_maestro.models import Chapter


class AudioError(RuntimeError):
    """Raised when an external audio operation cannot be completed."""


@dataclass(frozen=True)
class AudioInfo:
    duration_ms: int
    codec: str
    artwork_index: int | None = None


def inspect_audio(path: Path) -> AudioInfo:
    """Find the first audio stream and optional M4A-compatible cover art."""

    output = _run_command(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=index,codec_type,codec_name:stream_disposition=attached_pic",
            "-of",
            "json",
            str(path),
        ]
    )
    info = json.loads(output)
    streams = info.get("streams", [])
    codec = next((s["codec_name"] for s in streams if s["codec_type"] == "audio"), None)
    if not codec:
        raise AudioError("source has no audio stream")

    artwork = next(
        (
            s["index"]
            for s in streams
            if s.get("disposition", {}).get("attached_pic")
            and s.get("codec_name") in {"mjpeg", "png"}
        ),
        None,
    )

    try:
        seconds = float(info["format"]["duration"])
    except (KeyError, TypeError, ValueError):
        seconds = 0

    duration = (
        math.floor(seconds * 1000) if math.isfinite(seconds) and seconds > 0 else 0
    )
    return AudioInfo(duration, codec, artwork)


def prepare_m4a(
    source: Path, output: Path, info: AudioInfo, start_ms: int, end_ms: int
) -> Path:
    """Trim and remux or encode the selected audio in one pass."""

    command = _ffmpeg_command([source])
    if info.artwork_index is not None:
        command.extend(
            [
                "-map",
                f"0:{info.artwork_index}",
                "-c:v",
                "copy",
                "-disposition:v:0",
                "attached_pic",
            ]
        )

    trimming = start_ms > 0 or end_ms < info.duration_ms
    if trimming:
        command.extend(
            [
                "-ss",
                _milliseconds_to_seconds(start_ms),
                "-t",
                _milliseconds_to_seconds(end_ms - start_ms),
            ]
        )

    # Copying whole ALAC packets can add tens of milliseconds to a cut.
    if info.codec == "alac" and trimming:
        command.extend(["-c:a", "alac"])
    elif info.codec in {"aac", "alac"}:
        command.extend(["-c:a", "copy"])
    else:
        command.extend(["-c:a", "aac", "-b:a", "256k"])
    command.append(str(output))
    _run_command(command)
    return output


def add_metadata(
    input_path: str | Path,
    output_path: str | Path,
    metadata: Mapping[str, str],
) -> str:
    """Copy an audio file with metadata tags applied."""

    input_path, output_path = str(input_path), str(output_path)
    if not metadata:
        return input_path

    command = _ffmpeg_command([input_path])
    command.extend(["-map", "0:v:0?"])
    for key, value in metadata.items():
        command.extend(["-metadata", f"{key}={value}"])
    command.extend(["-c", "copy", output_path])
    _run_command(command)
    return output_path


def add_chapters(
    input_path: str | Path,
    output_path: str | Path,
    chapters: Sequence[Chapter],
) -> str:
    """Copy an audio file with chapter metadata applied."""

    input_path, output_path = str(input_path), str(output_path)
    if not chapters:
        return input_path

    metadata_file = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", suffix=".ffmeta", delete=False
    )
    metadata_path = metadata_file.name
    try:
        with metadata_file:
            print(";FFMETADATA1", file=metadata_file)
            for chapter in chapters:
                print(_chapter_tag(chapter), file=metadata_file)

        # Preserve tags from the audio input while taking chapters from the
        # generated ffmetadata input.
        command = _ffmpeg_command([input_path, metadata_path])
        command.extend(["-map", "0:v:0?"])
        command.extend(
            [
                "-map_metadata",
                "0",
                "-map_chapters",
                "1",
                "-c",
                "copy",
                output_path,
            ]
        )
        _run_command(command)
        return output_path
    finally:
        try:
            Path(metadata_path).unlink()
        except FileNotFoundError:
            pass


def _ffmpeg_command(input_paths: Sequence[str | Path]) -> list[str]:
    """Add inputs and select the first audio stream. Callers select artwork."""

    command = ["ffmpeg", "-nostdin", "-y", "-v", "error"]
    for path in input_paths:
        command.extend(["-i", str(path)])
    command.extend(["-map", "0:a:0"])
    return command


def _run_command(command: Sequence[str]) -> str:
    """Run a media command and return its stripped combined output."""

    if not command:
        raise ValueError("media command must not be empty")
    try:
        output = subprocess.check_output(command, text=True, stderr=subprocess.STDOUT)
        return output.strip()
    except FileNotFoundError as error:
        raise AudioError(f"external command not found: {command[0]}") from error
    except subprocess.CalledProcessError as error:
        details = error.output.strip() if error.output else "no error output"
        raise AudioError(
            f"{command[0]} failed with exit code {error.returncode}: {details}"
        ) from error


def _milliseconds_to_seconds(milliseconds: int) -> str:
    """Format milliseconds as the seconds syntax accepted by FFmpeg."""

    return f"{milliseconds / 1000:.3f}"


def _chapter_tag(chapter: Chapter) -> str:
    """Render one resolved chapter in FFmpeg metadata format."""

    if chapter.end_ms is None or chapter.title is None:
        raise ValueError("chapter must have a title and end time before embedding")
    return "\n".join(
        (
            "[CHAPTER]",
            "TIMEBASE=1/1000",
            f"START={chapter.start_ms}",
            f"END={chapter.end_ms}",
            f"TITLE={_escape_metadata(chapter.title)}",
        )
    )


def _escape_metadata(value: str) -> str:
    """Escape characters with special meaning in FFmpeg metadata."""

    value = value.replace("\r\n", "\n").replace("\r", "\n")
    for character in ("\\", "=", ";", "#"):
        value = value.replace(character, f"\\{character}")
    return value.replace("\n", "\\\n")
