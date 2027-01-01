from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Album:
    """An ordered collection of tracks with shared metadata."""

    title: str
    tracks: tuple[AlbumTrack, ...]
    artist: str | None = None
    composer: str | None = None
    genre: str | None = None
    url: str | None = None
    file_source: str | None = None


@dataclass(frozen=True)
class AlbumTrack:
    """A track that can override album metadata."""

    title: str
    artist: str | None = None
    composer: str | None = None
    genre: str | None = None
    url: str | None = None
    file_source: str | None = None
    start_timestamp: str | None = None
    end_timestamp: str | None = None


@dataclass(frozen=True)
class AlbumRequest:
    title: str
    artist: str | None
    composer: str | None
    genre: str | None
    tracks: tuple[TrackRequest, ...]

    @property
    def track_count(self) -> int:
        return len(self.tracks)


@dataclass(frozen=True)
class TrackRequest:
    track_number: int
    title: str
    source_path: Path
    artist: str | None
    composer: str | None
    genre: str | None
    start_ms: int | None
    end_ms: int | None

    @property
    def requires_trimming(self) -> bool:
        return self.start_ms is not None or self.end_ms is not None
