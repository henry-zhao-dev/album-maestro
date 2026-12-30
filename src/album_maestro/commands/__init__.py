"""Registry of commands available directly beneath ``album-maestro``."""

from album_maestro.commands import (
  album, files, initialize, process, sync, version
)
from album_maestro.commands.base import Command

_registered_commands = (
    initialize.InitCommand(),
    files.SourcesCommand(),
    files.SpecsCommand(),
    version.VersionCommand(),
    sync.NewCommand(),
    sync.StatusCommand(),
    sync.SyncCommand(),
    album.ListCommand(),
    album.SearchCommand(),
    album.ShowCommand(),
    process.ProcessCommand(),
)

# Album operations are registered directly beneath the root parser.
COMMANDS: dict[str, Command] = {
    command.name: command for command in _registered_commands
}

__all__ = ["COMMANDS", "Command"]
