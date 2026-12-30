"""Browse workspace files without leaving the CLI."""

import argparse

from album_maestro.commands.base import LibraryCommand
from album_maestro.library import Library


class SourcesCommand(LibraryCommand):
    name = "sources"
    help = "List files under sources/."
    pattern = "*"

    def configure(self, parser: argparse.ArgumentParser) -> None:
        pass

    def run_library(self, library: Library, args: argparse.Namespace) -> int:
        directory = library.root / self.name
        files = sorted(path for path in directory.rglob(self.pattern) if path.is_file())
        for path in files:
            print(path.relative_to(library.root))
        if not files:
            print(f"No files in {self.name}/.")
        return 0


class SpecsCommand(SourcesCommand):
    name = "specs"
    help = "List JSON files under specs/."
    pattern = "*.json"
