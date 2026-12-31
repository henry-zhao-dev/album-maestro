"""Contract shared by top-level commands."""

import argparse
import logging
from abc import ABC, abstractmethod
from typing import ClassVar

from album_maestro.library import Library

logger = logging.getLogger(__name__)


class Command(ABC):
    """A command that configures its parser and handles the parsed result.

    ``configure`` runs while the parser tree is built. After argparse selects a
    command, ``run`` receives the completed namespace and performs the work.
    """

    name: ClassVar[str]
    help: ClassVar[str]

    @abstractmethod
    def configure(self, parser: argparse.ArgumentParser) -> None:
        """Add this command's arguments to its parser."""

    @abstractmethod
    def run(self, args: argparse.Namespace) -> int:
        """Run this command using parsed arguments."""


class LibraryCommand(Command):
    """Base for commands that operate on an existing music library."""

    def run(self, args: argparse.Namespace) -> int:
        """Load the selected library, logging a user-facing failure."""

        try:
            library = args.library or Library.load(args.workspace)
        except (OSError, ValueError) as error:
            logger.error("Cannot load library: %s", error)
            return 1
        return self.run_library(library, args)

    @abstractmethod
    def run_library(self, library: Library, args: argparse.Namespace) -> int:
        """Run commands in the given library."""
