"""Create JSON specifications and reconcile them with the catalog."""

import argparse
import logging
import os
from collections import defaultdict
from pathlib import Path

from album_maestro import specs, validation
from album_maestro.commands.base import LibraryCommand
from album_maestro.library import Library
from album_maestro.models import Album

logger = logging.getLogger(__name__)


def _raise_scan_error(error: OSError) -> None:
    # An unreadable subtree must never be mistaken for deleted files.
    raise error


def _scan_specs(directory: Path, *, prune: bool = False) -> dict[str, list[Path]]:
    """Group specs by filename across all folders so duplicates are visible."""
    try:
        directory.stat()
    except FileNotFoundError:
        # Older libraries may have a catalog but no specs directory.
        if prune:
            raise specs.SpecError("Cannot prune without a specs directory") from None
        return {}

    files = defaultdict(list)
    for root, _, names in os.walk(directory, onerror=_raise_scan_error):
        for name in sorted(names):
            if name.endswith(".json"):
                files[name[:-5]].append(Path(root) / name)
    return files


def _new_spec_path(directory: Path, reference: str) -> Path:
    folder, name = os.path.split(reference)
    ref = specs.catalog_reference(name, label="album")
    relative = Path(folder)
    if relative.anchor or ".." in relative.parts:
        raise specs.SpecError("Use a relative folder under specs/ without '..'")

    directory.mkdir(exist_ok=True)
    if ref in _scan_specs(directory):
        raise specs.SpecError(f"Specification already exists for {ref}")

    for part in relative.parts:
        directory /= part
        if directory.is_symlink():
            raise specs.SpecError(f"Cannot create specs through a symlink: {directory}")
        directory.mkdir(exist_ok=True)

    return directory / f"{ref}.json"


def _initial_spec(library: Library, ref: str) -> dict[str, object]:
    """Recover a catalog entry or start a new draft."""
    if library.album_exists(ref):
        return specs.dump_album(library.load_album(ref))

    return {
        "title": ref.replace("-", " ").title(),
        "artist": None,
        "composer": None,
        "genre": None,
        "file_source": None,
        "tracks": [{"title": "Track 1", "start": "0:00"}],
    }


class NewCommand(LibraryCommand):
    name = "new"
    help = "Create an editable JSON specification."

    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "reference",
            metavar="[FOLDER/]ALBUM",
            help="Lowercase kebab-case ID, optionally prefixed by folders under specs/",
        )

    def run_library(self, library: Library, args: argparse.Namespace) -> int:
        try:
            path = _new_spec_path(library.specs_path, args.reference)
            data = _initial_spec(library, path.stem)
            library.album_source_dir(path.stem).mkdir(parents=True, exist_ok=True)
            specs.write_json(path, data)
        except (ValueError, OSError) as error:
            logger.error("%s", error)
            return 1

        print(f"Created {path.relative_to(library.root)}. Edit it, then run sync.")
        return 0


def _load_spec(root: Path, ref: str, paths: list[Path]) -> Album:
    specs.catalog_reference(ref, label="album")
    if len(paths) > 1:
        names = ", ".join(str(path.relative_to(root)) for path in paths)
        raise specs.SpecError(f"duplicate reference: {names}")

    album = specs.load_album(paths[0])
    return validation.validate_album(album, validation.album_source_dir(root, ref))


def _report_missing(missing: list[str], *, failed: bool) -> None:
    for ref in missing:
        print(f"Missing spec  {ref}")

    if failed:
        print("Resolve errors before pruning missing entries.")
    else:
        print(
            "Use new ALBUM to recover a spec or sync --prune to remove missing entries."
        )


class StatusCommand(LibraryCommand):
    name = "status"
    help = "Check JSON specifications and preview catalog changes."

    def configure(self, parser: argparse.ArgumentParser) -> None:
        pass

    def run_library(self, library: Library, args: argparse.Namespace) -> int:
        return self._reconcile(library, prune=False)

    def _reconcile(self, library: Library, *, prune: bool) -> int:
        try:
            files = _scan_specs(library.specs_path, prune=prune)
        except (ValueError, OSError) as error:
            logger.error("%s", error)
            return 1

        catalog = set(library.album_references())
        missing = sorted(catalog - files.keys())
        changed = False
        failed = False

        for ref, paths in sorted(files.items()):
            try:
                album = _load_spec(library.root, ref, paths)
                exists = ref in catalog
                if exists and album == library.load_album(ref):
                    continue

                self._handle_change(library, ref, album, exists=exists)
                changed = True
            except (ValueError, OSError) as error:
                logger.error("%s: %s", paths[0].relative_to(library.root), error)
                failed = True

        if missing and prune and not failed:
            for ref in missing:
                library.delete_album(ref)
                print(f"Removed  {ref}")
        elif missing:
            _report_missing(missing, failed=failed)
        elif not changed and not failed:
            print("Catalog is up to date.")

        return int(failed)

    def _handle_change(
        self, library: Library, ref: str, album: Album, *, exists: bool
    ) -> None:
        action = "Modified" if exists else "New"
        print(f"{action}  {ref}")


class SyncCommand(StatusCommand):
    name = "sync"
    help = "Apply valid JSON specifications to the catalog."

    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--prune",
            action="store_true",
            help="Remove catalog entries without specifications after a clean scan",
        )

    def run_library(self, library: Library, args: argparse.Namespace) -> int:
        return self._reconcile(library, prune=args.prune)

    def _handle_change(
        self, library: Library, ref: str, album: Album, *, exists: bool
    ) -> None:
        library.create_album(album, reference=ref, overwrite=exists)
        action = "Updated" if exists else "Created"
        print(f"{action}  {ref}")
