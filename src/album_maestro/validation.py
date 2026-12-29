"""Normalize catalog data before storage and again before audio processing."""

import re
import unicodedata
from dataclasses import replace
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from album_maestro.models import Album, AlbumTrack, Chapter, TrackRequest

ALBUM_FIELDS = frozenset({"title", "artist", "composer", "genre", "url", "file_source"})
TRACK_FIELDS = ALBUM_FIELDS | {"start_ms", "end_ms"}


class ValidationError(ValueError):
    """A catalog value cannot be stored or processed."""


def optional_text(value: object, label: str) -> str | None:
    """Trim text and treat missing or blank values as unset."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{label} must be text")
    return value.strip() or None


def required_text(value: object, label: str) -> str:
    """Trim text and reject missing or blank values."""
    text = optional_text(value, label)
    if text is None:
        raise ValidationError(f"{label} must not be empty")
    return text


def reference_from_text(value: str, *, label: str) -> str:
    """Convert display text to a canonical filename reference."""

    normalized = re.sub(r"['’ʼ]", "", unicodedata.normalize("NFKD", value))
    normalized = normalized.encode("ascii", "ignore").decode()
    reference = re.sub(r"[^a-z0-9]+", "-", normalized.casefold()).strip("-")
    if not reference:
        raise ValidationError(f"{label} cannot form a catalog reference")
    return reference


def validate_file_source(value: object, root: Path) -> str | None:
    """Return a canonical catalog path for an optional library source."""
    text = optional_text(value, "file source")
    if text is None:
        return None
    path = PurePosixPath(text.replace("\\", "/"))
    if path.is_absolute() or PureWindowsPath(text).drive:
        raise ValidationError("file source must be relative to the library")
    if path.parts[:1] != ("sources",):
        path = PurePosixPath("sources") / path

    try:
        candidate = (root / path).resolve()
        sources = (root / "sources").resolve()
        if not candidate.is_relative_to(root) or not candidate.is_relative_to(sources):
            raise ValidationError("file source must be inside the sources directory")
        if not candidate.is_file():
            raise ValidationError(f"file source does not exist: {path}")
    except (OSError, RuntimeError) as error:
        raise ValidationError(f"cannot resolve file source: {path}") from error
    return candidate.relative_to(root).as_posix()


def resolve_file_source(value: str | None, root: Path) -> Path:
    """Require an existing library source at processing time."""
    source = validate_file_source(value, root)
    if source is None:
        raise ValidationError("file source is required")
    return root / source


def _normalize_fields(
    fields: dict[str, Any], label: str, root: Path | None
) -> dict[str, Any]:
    """Only check files for library operations. JSON can contain bare filenames."""
    result = fields.copy()
    if "title" in result:
        result["title"] = required_text(result["title"], f"{label} title")
    for key in ("artist", "composer", "genre", "url"):
        if key in result:
            result[key] = optional_text(result[key], f"{label} {key}")
    if "file_source" in result:
        source = result["file_source"]
        result["file_source"] = (
            validate_file_source(source, root)
            if root is not None
            else optional_text(source, "file source")
        )
    return result


def _check_editable(fields: dict[str, Any], allowed: frozenset[str]) -> None:
    invalid = fields.keys() - allowed
    if invalid:
        raise ValidationError(f"unsupported fields: {', '.join(sorted(invalid))}")


def validate_album_fields(fields: dict[str, Any], root: Path) -> dict[str, Any]:
    """Check supplied album edits without filling in omitted fields."""
    _check_editable(fields, ALBUM_FIELDS)
    return _normalize_fields(fields, "album", root)


def validate_track_fields(fields: dict[str, Any], root: Path) -> dict[str, Any]:
    """Check edits. Timing requires the stored bounds and chapters in the transaction."""
    _check_editable(fields, TRACK_FIELDS)
    return _normalize_fields(fields, "track", root)


def _check_range(start: int, end: int | None, label: str) -> None:
    if type(start) is not int or start < 0:
        raise ValidationError(f"{label} start must be a non-negative integer")
    if end is not None and (type(end) is not int or end <= start):
        raise ValidationError(f"{label} end must be later than {label} start")


def validate_timing(
    start_ms: int | None, end_ms: int | None, chapters: tuple[Chapter, ...]
) -> tuple[Chapter, ...]:
    """Check bounds known without probing the recording."""
    start = 0 if start_ms is None else start_ms
    _check_range(start, end_ms, "track")
    normalized = []
    previous = -1
    for chapter in chapters:
        _check_range(chapter.start_ms, chapter.end_ms, "chapter")
        if chapter.start_ms <= previous:
            raise ValidationError("chapter starts must be strictly increasing")
        if chapter.start_ms < start or (
            end_ms is not None
            and (
                chapter.start_ms >= end_ms
                or (chapter.end_ms is not None and chapter.end_ms > end_ms)
            )
        ):
            raise ValidationError("chapter is outside the selected time range")
        previous = chapter.start_ms
        normalized.append(
            replace(chapter, title=optional_text(chapter.title, "chapter title"))
        )
    return tuple(normalized)


def validate_track(track: AlbumTrack, root: Path | None = None) -> AlbumTrack:
    """Validate track metadata and timing, verifying sources when saving."""
    fields = _normalize_fields(vars(track), "track", root)
    fields["chapters"] = validate_timing(track.start_ms, track.end_ms, track.chapters)
    return replace(track, **fields)


def validate_album(album: Album, root: Path) -> Album:
    """Check an album and every track before inserting or replacing any rows."""
    fields = _normalize_fields(vars(album), "album", root)
    fields["tracks"] = tuple(validate_track(track, root) for track in album.tracks)
    return replace(album, **fields)


def validate_request(request: TrackRequest) -> TrackRequest:
    """Recheck resolved metadata and timing before processing the selected file."""
    fields = _normalize_fields(vars(request), "track", None)
    fields["album"] = required_text(request.album, "album title")
    fields["album_artist"] = required_text(request.album_artist, "album artist")
    for key in ("artist", "genre"):
        if fields[key] is None:
            raise ValidationError(f"{key} must not be empty")
    fields["chapters"] = validate_timing(
        request.start_ms, request.end_ms, request.chapters
    )
    return replace(request, **fields)
