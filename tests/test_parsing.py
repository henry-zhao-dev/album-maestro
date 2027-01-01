from pathlib import Path

import pytest

from album_maestro.errors import SpecError
from album_maestro.models import Album, AlbumTrack
from album_maestro.parsing import load_album


def test_load_album_preserves_timestamp_for_resolution(tmp_path: Path):
    path = tmp_path / "album.json"
    path.write_text(
        '{"title": "Live", "tracks": [{"title": "Intro", "start_timestamp": "0:30"}]}',
        encoding="utf-8",
    )

    album = load_album(path)

    assert album == Album(
        title="Live",
        tracks=(AlbumTrack(title="Intro", start_timestamp="0:30"),),
    )


def test_load_album_rejects_track_without_title(tmp_path: Path):
    path = tmp_path / "album.json"
    path.write_text('{"title": "Live", "tracks": [{}]}', encoding="utf-8")

    with pytest.raises(SpecError, match=r"tracks\.0\.title"):
        load_album(path)
