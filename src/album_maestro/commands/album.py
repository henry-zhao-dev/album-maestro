"""Top-level album commands and their SQLite-backed operations."""

import argparse
import logging
from collections.abc import Sequence

from album_maestro import specs
from album_maestro.commands.base import LibraryCommand
from album_maestro.library import Library, LibraryError
from album_maestro.models import (
    DEFAULT_ARTIST,
    DEFAULT_GENRE,
    AlbumSummary,
)

logger = logging.getLogger(__name__)


class ListCommand(LibraryCommand):
    """Implement ``album-maestro list``."""

    name = "list"
    help = "List albums in the library."

    def configure(self, parser: argparse.ArgumentParser) -> None:
        """Add arguments for listing albums."""

    def run_library(self, library: Library, args: argparse.Namespace) -> int:
        try:
            albums = library.list_albums()
        except LibraryError as error:
            logger.error("Cannot list albums: %s", error)
            return 1
        _print_album_table(albums)
        return 0


class SearchCommand(LibraryCommand):
    """Implement ``album-maestro search``."""

    name = "search"
    help = "Find albums by title, artist, composer, or genre."

    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--title", help="Match album titles")
        parser.add_argument("--artist", help="Match album artists")
        parser.add_argument("--composer", help="Match composers")
        parser.add_argument("--genre", help="Match genres")

    def run_library(self, library: Library, args: argparse.Namespace) -> int:
        try:
            albums = library.search_albums(
                title=args.title,
                artist=args.artist,
                composer=args.composer,
                genre=args.genre,
            )
        except LibraryError as error:
            logger.error("Cannot search albums: %s", error)
            return 1
        _print_album_table(albums)
        return 0


class ShowCommand(LibraryCommand):
    """Implement ``album-maestro show``."""

    name = "show"
    help = "Show album details and tracks."

    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("reference", metavar="ALBUM")

    def run_library(self, library: Library, args: argparse.Namespace) -> int:
        try:
            album = library.load_album(args.reference)
        except LibraryError as error:
            logger.error("Cannot show album: %s", error)
            return 1

        print(f"Title:          {album.title}")
        print(f"Artist:         {album.resolved_album_artist()}")
        print(f"Album artist:   {album.resolved_album_artist()}")
        print(f"Composer:       {album.composer or '—'}")
        print(f"Genre:          {album.genre or DEFAULT_GENRE}")
        print()
        print(f"Reference URL:  {album.url or '—'}")
        print(f"File source:    {album.file_source or '—'}")
        print()
        print("TRACKS")
        if not album.tracks:
            print("  No tracks yet.")
            return 0

        print("  #  TITLE                                      START    END")
        for position, track in enumerate(album.tracks, start=1):
            print(
                f"{position:>3}  {track.title[:42]:<42} "
                f"{specs.format_timestamp(track.start_ms):<8} "
                f"{specs.format_timestamp(track.end_ms)}"
            )
        return 0


def _print_album_table(albums: Sequence[AlbumSummary]) -> None:
    """Print album summaries in a compact, aligned table."""

    if not albums:
        print("No albums found.")
        return
    headers = ("REFERENCE", "TITLE", "ARTIST", "GENRE", "TRACKS")
    rows = [
        (
            album.reference,
            album.title,
            album.artist or DEFAULT_ARTIST,
            album.genre or DEFAULT_GENRE,
            str(album.track_count),
        )
        for album in albums
    ]
    widths = [
        max(len(header), *(len(row[index]) for row in rows))
        for index, header in enumerate(headers)
    ]
    print(
        "  ".join(header.ljust(widths[index]) for index, header in enumerate(headers))
    )
    print("  ".join("-" * width for width in widths))
    for row in rows:
        print("  ".join(value.ljust(widths[index]) for index, value in enumerate(row)))
