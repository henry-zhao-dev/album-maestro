"""Domain models for catalog specifications and resolved media requests."""

from __future__ import annotations

from dataclasses import dataclass

# Apply these only after checking track overrides and album values.
DEFAULT_ARTIST = "Various Artists"
DEFAULT_GENRE = "Unknown Genre"


@dataclass(frozen=True)
class Album:
    """An ordered collection of tracks with shared metadata."""

    title: str
    artist: str | None
    tracks: tuple[AlbumTrack, ...]
    genre: str | None = None
    composer: str | None = None
    url: str | None = None
    file_source: str | None = None

    def resolved_album_artist(self) -> str:
        return self.artist or DEFAULT_ARTIST

    def requests(self) -> list[TrackRequest]:
        """Resolve track overrides, then album values, then output defaults."""

        total = len(self.tracks)
        album_artist = self.resolved_album_artist()
        requests: list[TrackRequest] = []

        for index, track in enumerate(self.tracks, start=1):
            url = track.url or self.url
            requests.append(
                TrackRequest(
                    title=track.title,
                    artist=track.artist or album_artist,
                    album=self.title,
                    album_artist=album_artist,
                    genre=track.genre or self.genre or DEFAULT_GENRE,
                    composer=track.composer or self.composer,
                    url=url,
                    file_source=track.file_source or self.file_source,
                    track_number=index,
                    track_total=total,
                    start_ms=track.start_ms,
                    end_ms=track.end_ms,
                    chapters=track.chapters,
                )
            )

        return requests


@dataclass(frozen=True)
class AlbumTrack:
    """A track that can override album metadata."""

    title: str
    artist: str | None = None
    genre: str | None = None
    composer: str | None = None
    url: str | None = None
    file_source: str | None = None
    start_ms: int | None = None
    end_ms: int | None = None
    chapters: tuple[Chapter, ...] = ()


@dataclass(frozen=True)
class Chapter:
    """A chapter marker within one output track."""

    start_ms: int
    title: str | None = None
    end_ms: int | None = None


@dataclass(frozen=True)
class TrackRequest:
    """A fully resolved track request for source audio processing."""

    title: str
    artist: str
    album: str
    album_artist: str
    genre: str
    composer: str | None
    url: str | None
    file_source: str | None = None
    track_number: int | None = None
    track_total: int | None = None
    start_ms: int | None = None
    end_ms: int | None = None
    chapters: tuple[Chapter, ...] = ()

    def metadata(self) -> dict[str, str]:
        """Return standard audio tags resolved from album configuration."""

        metadata = {
            key: value
            for key, value in (
                ("title", self.title),
                ("artist", self.artist),
                ("album_artist", self.album_artist),
                ("album", self.album),
                ("composer", self.composer),
                ("genre", self.genre),
                ("track", self.track_number_tag()),
            )
            if value
        }
        return metadata

    def track_number_tag(self) -> str | None:
        """Return the combined track number and total metadata value."""

        if self.track_number is None or self.track_total is None:
            return None
        return f"{self.track_number}/{self.track_total}"


@dataclass(frozen=True)
class AlbumSummary:
    """The catalog fields needed to display an album in a list."""

    id: int
    reference: str
    title: str
    artist: str | None
    composer: str | None
    genre: str | None
    track_count: int
