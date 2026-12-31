"""Load and parse declarative album specifications."""

from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

from album_maestro import validation
from album_maestro.models import Album, AlbumTrack, Chapter
from album_maestro.specs.errors import SpecError
from album_maestro.specs.parsing import (
    format_timestamp,
    optional_text_field,
    optional_timestamp,
    required_text_field,
)
from album_maestro.specs.schema import validate_album
from album_maestro.specs.storage import load_json


def catalog_reference(value: str, *, label: str) -> str:
    """Validate a lowercase kebab-case filename reference."""

    if not all(
        part and part.isascii() and part.isalnum() and part == part.lower()
        for part in value.split("-")
    ):
        raise SpecError(
            f"{label} reference must be lowercase kebab-case, such as 'album-name'"
        )
    return value


def load_album(path: str | Path) -> Album:
    """Load and validate one self-contained album specification."""

    return _parse_album(load_json(path, label="album"))


def dump_album(album: Album) -> dict[str, object]:
    """Convert one album model to the JSON specification shape."""

    data = _catalog_fields(album)
    data["tracks"] = [_track_data(track) for track in album.tracks]
    return data


def _shared_credit(credits: set[str | None]) -> str | None:
    """A missing credit on any track prevents album-wide inference."""
    return next(iter(credits)) if len(credits) == 1 else None


def _parse_album(data: Any) -> Album:
    """Convert one schema-valid album object into the domain model."""

    data = validate_album(data)
    tracks_data = cast(list[Mapping[str, Any]], data["tracks"])
    tracks: list[AlbumTrack] = []
    for index, track_data in enumerate(tracks_data, start=1):
        try:
            tracks.append(validation.validate_track(_parse_track(track_data)))
        except (SpecError, validation.ValidationError) as error:
            raise SpecError(f"track {index}: {error}") from error

    artist = optional_text_field(data, "artist") or _shared_credit(
        {track.artist for track in tracks}
    )
    composer = optional_text_field(data, "composer") or _shared_credit(
        {track.composer for track in tracks}
    )

    return Album(
        title=required_text_field(data, "title"),
        artist=artist or composer,
        tracks=tuple(tracks),
        composer=composer,
        genre=optional_text_field(data, "genre"),
        url=optional_text_field(data, "url"),
        file_source=validation.validate_file_source(data.get("file_source")),
    )


def _parse_track(data: Mapping[str, Any]) -> AlbumTrack:
    """Convert one schema-valid track, retaining album-level overrides."""

    return AlbumTrack(
        title=required_text_field(data, "title"),
        artist=optional_text_field(data, "artist"),
        url=optional_text_field(data, "url"),
        file_source=validation.validate_file_source(data.get("file_source")),
        composer=optional_text_field(data, "composer"),
        genre=optional_text_field(data, "genre"),
        start_ms=optional_timestamp(data, "start"),
        end_ms=optional_timestamp(data, "end"),
        chapters=tuple(
            _parse_chapters(cast(list[Mapping[str, Any]], data.get("chapters", [])))
        ),
    )


def _parse_chapters(data: list[Mapping[str, Any]]) -> list[Chapter]:
    """Convert and chronologically order schema-valid chapter markers."""

    chapters: list[Chapter] = []
    for index, chapter_data in enumerate(data, start=1):
        chapter_start = optional_timestamp(chapter_data, "start")
        if chapter_start is None:
            raise SpecError(f"chapter {index} requires 'start'")
        chapters.append(
            Chapter(
                start_ms=chapter_start,
                title=optional_text_field(chapter_data, "title"),
            )
        )

    chapters.sort(key=lambda chapter: chapter.start_ms)
    return chapters


def _catalog_fields(record: Album | AlbumTrack) -> dict[str, object]:
    """Export only stored values, leaving inherited fields unset."""
    data: dict[str, object] = {"title": record.title}
    for key in ("artist", "composer", "genre", "url", "file_source"):
        value = getattr(record, key)
        if value is not None:
            data[key] = value
    return data


def _track_data(track: AlbumTrack) -> dict[str, object]:
    """Convert one album track to its JSON specification shape."""

    data = _catalog_fields(track)
    if track.start_ms is not None:
        data["start"] = format_timestamp(track.start_ms)
    if track.end_ms is not None:
        data["end"] = format_timestamp(track.end_ms)
    if track.chapters:
        data["chapters"] = [_chapter_data(chapter) for chapter in track.chapters]
    return data


def _chapter_data(chapter: Chapter) -> dict[str, object]:
    """Convert one chapter marker to its JSON specification shape."""

    data: dict[str, object] = {"start": format_timestamp(chapter.start_ms)}
    if chapter.title is not None:
        data["title"] = chapter.title
    return data
