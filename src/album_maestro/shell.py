"""Interactive command loop for an open library."""

import argparse
import cmd
import logging
import os
import shlex
from contextlib import contextmanager
from typing import Any

from album_maestro.library import Library

logger = logging.getLogger(__name__)


class AlbumShell(cmd.Cmd):
    """Run commands against one open library.

    cmd.Cmd reads a line and looks for a method named do_<first word>.
    For example, "help show" calls do_help("show"). If no method matches,
    cmd.Cmd passes the whole line to default(). That's how "show symphony"
    reaches the same argument parser and command as a standalone invocation.

    A truthy return from a handler ends the session. Returning None or False
    brings back the prompt.
    """

    def __init__(self, library: Library, parser: argparse.ArgumentParser):
        super().__init__()
        self.library = library
        self.parser = parser
        self.prompt = f"\n{library.name}> "
        self.intro = (
            f"Library: {library.name}\n"
            f"Directory: {library.root}\n"
            "Type help for commands or exit to leave."
        )
        self.subparsers = _command_parsers(parser)

    def cmdloop(self, intro=None):
        """Let cmd.Cmd run the prompt until exit, restarting after Ctrl+C."""
        with _completion_delimiters():
            while True:
                try:
                    return super().cmdloop(intro)
                except KeyboardInterrupt:
                    print("\nCancelled.")
                    intro = ""  # Resume without repeating the welcome message.

    def default(self, line: str) -> None:
        """Parse a command line and call the handler registered in cli.py."""
        try:
            args = self.parser.parse_args(shlex.split(line))
            # Even a nonzero command exit code should leave the shell open.
            args.run(args)
        except SystemExit:
            pass  # argparse already printed help or a syntax error.
        except (ValueError, OSError) as error:
            logger.error("%s", error)

    def emptyline(self) -> bool:
        """Never repeat the previous command on blank input."""
        return False

    def do_help(self, arg: str) -> None:
        """Translate "help show" to "show --help" and "help" to "--help"."""
        self.default(f"{arg} --help")

    def do_exit(self, arg: str) -> bool:
        return True

    # cmd.Cmd translates end-of-input (Ctrl+D) into the command "EOF".
    do_quit = do_EOF = do_exit

    def completenames(self, text: str, *args: Any) -> list[str]:
        """Tab on the first word suggests application and shell commands."""
        names = [*self.subparsers, "help", "exit", "quit"]
        return [name for name in names if name.startswith(text)]

    # Tab after a command calls complete_<command> if present.
    complete_help = completenames

    def completedefault(self, *args: Any) -> list[str]:
        """Suggest arguments when no complete_<command> method exists.

        For "show sy<Tab>", cmd.Cmd supplies "sy", "show sy", 5 and 7.
        The last two values mark the word's start and end in the input line.
        """
        text, line, begidx, _ = args
        name = line.split()[0]
        if name not in self.subparsers:
            return []
        if text.startswith("-"):
            options = self.subparsers[name]._option_string_actions
        elif line[:begidx].rstrip("\"' \t").endswith("--output"):
            parent, prefix = os.path.split(text)
            try:
                options = [
                    os.path.join(parent, path.name, "")
                    for path in (self.library.root / parent).iterdir()
                    if path.name.startswith(prefix) and path.is_dir()
                ]
            except OSError:
                return []
        elif name in {"show", "new", "process"}:
            options = self.library.album_references()
        else:
            return []
        quoted = line[:begidx].endswith(('"', "'"))
        return [s if quoted else shlex.quote(s) for s in options if s.startswith(text)]


def _command_parsers(
    parser: argparse.ArgumentParser,
) -> dict[str, argparse.ArgumentParser]:
    """Look up the shell's available commands and flags for Tab completion."""
    # argparse stores the name-to-parser mapping on the subparsers action.
    return next(
        action.choices
        for action in parser._actions
        if isinstance(action, argparse._SubParsersAction) and action.dest == "command"
    )


@contextmanager
def _completion_delimiters():
    """Keep flags, kebab-case references and paths together during completion."""
    try:
        import readline
    except ImportError:
        yield
        return

    previous = readline.get_completer_delims()
    readline.set_completer_delims(" \t\"'")
    try:
        yield
    finally:
        readline.set_completer_delims(previous)
