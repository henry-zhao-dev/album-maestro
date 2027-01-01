from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from album_maestro import audio
from album_maestro.errors import SpecError
from album_maestro.models import Album, AlbumRequest, AlbumTrack, TrackRequest


def resolve_album(album: Album, source_dir: Path) -> AlbumRequest:
    if not album.tracks:
        raise SpecError("Album contains no tracks")

    album = replace(
        album,
        title=_resolve_title(album.title),
        artist=_resolve_album_artist(album),
        composer=_resolve_album_composer(album),
        genre=_resolve_album_genre(album),
    )

    return AlbumRequest(
        title=album.title,
        artist=album.artist,
        composer=album.composer,
        genre=album.genre,
        tracks=tuple(
            _resolve_track(track, track_number, album, source_dir)
            for track_number, track in enumerate(album.tracks, start=1)
        ),
    )


def _resolve_track(
    track: AlbumTrack, track_number: int, album: Album, source_dir: Path
) -> TrackRequest:
    source_path = _resolve_track_source_path(track, album, source_dir)

    start_ms = _resolve_timestamp(track.start_timestamp)
    end_ms = _resolve_timestamp(track.end_timestamp)
    if start_ms is not None or end_ms is not None:
        duration_ms = audio.duration_ms(source_path)
        start_ms, end_ms = _resolve_time_range(start_ms, end_ms, duration_ms)

    return TrackRequest(
        track_number=track_number,
        title=_resolve_title(track.title),
        source_path=source_path,
        artist=_resolve_string(track.artist) or album.artist,
        composer=_resolve_string(track.composer) or album.composer,
        genre=_resolve_string(track.genre) or album.genre,
        start_ms=start_ms,
        end_ms=end_ms,
    )


def _resolve_album_artist(album: Album) -> str | None:
    return (
        _resolve_string(album.artist)
        or _resolve_shared_value(
            (track.artist for track in album.tracks),
            multiple="Various Artists",
        )
        or _resolve_album_composer(album)
    )


def _resolve_album_composer(album: Album) -> str | None:
    return _resolve_string(album.composer) or _resolve_shared_value(
        track.composer for track in album.tracks
    )


def _resolve_album_genre(album: Album) -> str | None:
    return _resolve_string(album.genre) or _resolve_shared_value(
        track.genre for track in album.tracks
    )


def _resolve_track_source_path(
    track: AlbumTrack, album: Album, source_dir: Path
) -> Path:
    file_source = track.file_source or album.file_source
    if file_source is None:
        raise SpecError("Missing file source")

    source_path = (source_dir / file_source).resolve()
    if not source_path.is_relative_to(source_dir.resolve()):
        raise SpecError(f"Invalid source path: {file_source}")
    if not source_path.is_file():
        raise SpecError(f"Source file not found: {source_path}")

    return source_path


def _resolve_timestamp(timestamp: str | None) -> int | None:
    if timestamp is None:
        return None

    timestamp = timestamp.strip()
    fmt = "%H:%M:%S" if timestamp.count(":") == 2 else "%M:%S"

    try:
        time = datetime.strptime(timestamp, fmt)
    except ValueError as error:
        raise SpecError(f"Invalid timestamp: {timestamp!r}") from error

    return (time.hour * 3600 + time.minute * 60 + time.second) * 1000


def _resolve_time_range(
    start_ms: int | None,
    end_ms: int | None,
    duration_ms: int,
) -> tuple[int, int] | tuple[None, None]:
    if start_ms is None:
        start_ms = 0
    if end_ms is None:
        end_ms = duration_ms

    if not 0 <= start_ms < end_ms <= duration_ms:
        raise SpecError("Invalid time range")

    if start_ms == 0 and end_ms == duration_ms:
        return None, None

    return start_ms, end_ms


def _resolve_string(text: str | None) -> str | None:
    if text is None:
        return None
    return " ".join(text.split()) or None


def _resolve_title(title: str) -> str:
    title = title.strip()
    if not title:
        raise SpecError("Title cannot be empty")
    if "/" in title or "\\" in title:
        raise SpecError(f"Title cannot contain path separators: {title!r}")
    if title in {".", ".."}:
        raise SpecError(f"Invalid title: {title!r}")
    return title


def _resolve_shared_value(
    values: Iterable[str | None],
    *,
    multiple: str | None = None,
) -> str | None:
    unique = {value for raw in values if (value := _resolve_string(raw))}

    if len(unique) > 1:
        return multiple

    return next(iter(unique), None)
