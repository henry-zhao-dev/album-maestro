from pathlib import Path

import pytest

from album_maestro import audio
from album_maestro.models import Album, AlbumTrack
from album_maestro.resolution import resolve_album


@pytest.mark.parametrize("timestamp", ["0:30", "00:30", "00:00:30"])
def test_start_only_trims_to_end_of_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, timestamp: str
):
    (tmp_path / "live.flac").touch()
    monkeypatch.setattr(audio, "duration_ms", lambda path: 90_000)
    album = Album(
        title="Live",
        file_source="live.flac",
        tracks=(AlbumTrack(title="Intro", start_timestamp=timestamp),),
    )

    request = resolve_album(album, tmp_path)

    track = request.tracks[0]
    assert (track.start_ms, track.end_ms) == (30_000, 90_000)
