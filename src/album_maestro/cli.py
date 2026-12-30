"""Run a single command or open a library shell."""

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from album_maestro.commands import COMMANDS
from album_maestro.library import Library, LibraryError
from album_maestro.shell import AlbumShell

DESCRIPTION = "Turn recordings into albums you can browse and play."
LOG_FORMAT = "[%(levelname)s] %(message)s"
logger = logging.getLogger(__name__)


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    arguments = sys.argv[1:] if argv is None else argv

    if not arguments:
        _single_command_parser(Path(".")).print_help()
        return 0

    workspace, command = _split_workspace(arguments)
    # With no arguments we showed help above. A directory alone opens its shell.
    if not command:
        return _open_shell(workspace)

    args = _single_command_parser(workspace).parse_args(command)
    try:
        return args.run(args)
    except (LibraryError, OSError) as error:
        logger.error("%s", error)
        return 1


def _split_workspace(arguments: Sequence[str]) -> tuple[Path, Sequence[str]]:
    """Split nonempty arguments into the library directory and command tokens.

    The workspace is the path where Album Maestro looks for the library.
    A registered command or flag takes precedence over a directory name.
    Use ./list to open a directory named list.

        album-maestro list             -> Path("."), ["list"]
        album-maestro Music show bach  -> Path("Music"), ["show", "bach"]
        album-maestro Music            -> Path("Music"), []
    """
    first = arguments[0]
    if first in COMMANDS or first.startswith("-"):
        return Path("."), arguments
    return Path(first).expanduser(), arguments[1:]


def _open_shell(workspace: Path) -> int:
    try:
        library = Library.load(workspace)
    except (LibraryError, OSError) as error:
        logger.error("Cannot open library: %s", error)
        return 1

    parser = _shell_parser(library)
    AlbumShell(library, parser).cmdloop()
    return 0


def _single_command_parser(workspace: Path) -> argparse.ArgumentParser:
    """Parse one invocation. Commands load the library only if they need it."""
    parser = argparse.ArgumentParser(
        prog="album-maestro",
        description=DESCRIPTION,
        usage="%(prog)s [DIRECTORY] [COMMAND ...]",
        epilog=(
            "Pass a directory alone to open the shell, or follow it with a command. "
            "The default directory is the current directory."
        ),
    )
    parser.set_defaults(workspace=workspace, library=None)
    _register_commands(parser, allow_init=workspace == Path("."))
    return parser


def _shell_parser(library: Library) -> argparse.ArgumentParser:
    """Parse each line at the prompt using the already open library."""
    parser = argparse.ArgumentParser(
        prog="",
        description=DESCRIPTION,
        epilog="Use help COMMAND for details or exit to leave.",
    )
    parser.set_defaults(workspace=library.root, library=library)
    _register_commands(parser, allow_init=False)
    return parser


def _register_commands(parser: argparse.ArgumentParser, *, allow_init: bool) -> None:
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)
    for name, command in COMMANDS.items():
        if name == "init" and not allow_init:
            continue

        prog = f"{parser.prog} {name}" if parser.prog else name
        subparser = commands.add_parser(name, prog=prog, help=command.help)
        command.configure(subparser)
        subparser.set_defaults(run=command.run)


if __name__ == "__main__":
    raise SystemExit(main())
