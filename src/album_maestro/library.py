"""Application-level operations for an SQLite music library."""

from dataclasses import dataclass
from pathlib import Path

from album_maestro import database, validation
from album_maestro.models import Album, AlbumSummary, AlbumTrack


class LibraryError(ValueError):
    """Raised when a music library cannot be created or changed."""


@dataclass(frozen=True)
class Library:
    """A music library rooted at a local SQLite database."""

    root: Path
    name: str

    def __post_init__(self) -> None:
        """Validate the name and resolve the library root."""

        root = Path(self.root).expanduser().resolve()
        object.__setattr__(self, "root", root)
        try:
            name = validation.required_text(self.name, "library name")
        except validation.ValidationError as error:
            raise LibraryError(str(error)) from error
        object.__setattr__(self, "name", name)

    @classmethod
    def load(cls, root: str | Path = ".") -> "Library":
        """Load a library from its SQLite database."""

        root = Path(root).expanduser()
        try:
            name = database.library_name(root / "album-maestro.db")
        except database.DatabaseError as error:
            raise LibraryError(str(error)) from error

        return cls(root=root, name=name)

    def initialize(self) -> Path:
        """Create the library root and SQLite database."""

        if self.database_path.exists():
            raise LibraryError(f"{self.database_path} already exists")

        self.root.mkdir(parents=True, exist_ok=True)
        self.sources_path.mkdir(exist_ok=True)
        self.specs_path.mkdir(exist_ok=True)
        try:
            return database.initialize(self.database_path, self.name)
        except database.DatabaseError as error:
            raise LibraryError(str(error)) from error

    def validate(self) -> None:
        """Verify that the SQLite database exists."""

        if not self.database_path.is_file():
            raise LibraryError(f"database does not exist: {self.database_path}")

    @property
    def database_path(self) -> Path:
        """Return the SQLite database containing the catalog."""

        return self.root / "album-maestro.db"

    @property
    def specs_path(self) -> Path:
        return self.root / "specs"

    @property
    def sources_path(self) -> Path:
        """Return the directory containing library-relative source files."""

        return self.root / "sources"

    def album_source_dir(self, reference: str) -> Path:
        return validation.album_source_dir(self.root, reference)

    def resolve_file_source(self, reference: str, value: str | None) -> Path:
        """Recheck a recording before processing it."""
        try:
            directory = self.album_source_dir(reference)
            name = validation.validate_file_source(value, directory)
            if name is None:
                raise LibraryError("file source is required")
            return directory / name
        except validation.ValidationError as error:
            raise LibraryError(str(error)) from error

    def list_albums(self) -> list[AlbumSummary]:
        """Return album summaries stored in SQLite."""

        try:
            return database.list_albums(self.database_path)
        except database.DatabaseError as error:
            raise LibraryError(str(error)) from error

    def search_albums(
        self,
        *,
        title: str | None = None,
        artist: str | None = None,
        composer: str | None = None,
        genre: str | None = None,
    ) -> list[AlbumSummary]:
        """Search album metadata using case-insensitive substrings."""

        try:
            return database.search_albums(
                self.database_path,
                title=title,
                artist=artist,
                composer=composer,
                genre=genre,
            )
        except database.DatabaseError as error:
            raise LibraryError(str(error)) from error

    def album_references(self) -> list[str]:
        """Return every album reference in database order."""

        return [album.reference for album in self.list_albums()]

    def album_exists(self, reference: str) -> bool:
        """Check if an album exists in database."""

        return reference in self.album_references()

    def load_album(self, reference: str) -> Album:
        """Load one album, its tracks, and its chapters from SQLite."""

        try:
            return database.load_album(self.database_path, reference)
        except database.DatabaseError as error:
            raise LibraryError(str(error)) from error

    def create_album(
        self,
        album: Album,
        *,
        overwrite: bool = False,
        reference: str | None = None,
    ) -> str:
        """Create or replace one complete album model in the catalog.

        Returns:
            str: The supplied or title-derived album reference.
        """

        try:
            if reference is None:
                reference = validation.reference_from_text(
                    album.title, label="album title"
                )
            checked = validation.validate_album(album, self.album_source_dir(reference))
            return database.create_album(
                self.database_path, checked, overwrite=overwrite, reference=reference
            )
        except (database.DatabaseError, validation.ValidationError) as error:
            raise LibraryError(str(error)) from error

    def update_album(self, reference: str, **fields: str | None) -> None:
        """Update album metadata in the SQLite catalog."""

        try:
            checked = validation.validate_album_fields(
                fields, self.album_source_dir(reference)
            )
            database.update_album(self.database_path, reference, **checked)
        except (database.DatabaseError, validation.ValidationError) as error:
            raise LibraryError(str(error)) from error

    def delete_album(self, reference: str) -> None:
        """Delete one album from the catalog."""

        try:
            database.delete_album(self.database_path, reference)
        except database.DatabaseError as error:
            raise LibraryError(str(error)) from error

    def create_track(self, reference: str, track: AlbumTrack) -> int:
        """Append a track to an album and return its one-based position."""

        try:
            checked = validation.validate_track(track, self.album_source_dir(reference))
            return database.create_track(self.database_path, reference, checked)
        except (database.DatabaseError, validation.ValidationError) as error:
            raise LibraryError(str(error)) from error

    def update_track(
        self, reference: str, position: int, **fields: str | int | None
    ) -> None:
        """Update one track's metadata or time range."""

        try:
            checked = validation.validate_track_fields(
                fields, self.album_source_dir(reference)
            )
            database.update_track(self.database_path, reference, position, **checked)
        except (database.DatabaseError, validation.ValidationError) as error:
            raise LibraryError(str(error)) from error

    def delete_track(self, reference: str, position: int) -> None:
        """Delete one track from an album."""

        try:
            database.delete_track(self.database_path, reference, position)
        except database.DatabaseError as error:
            raise LibraryError(str(error)) from error
