# Syncing the catalog with JSON specs

Keep one JSON file per album under `specs/` and recordings under `sources/<album-ref>/`.
The [quick start](quick-start.md) walks through the included Vivaldi example.

## Authoring

Run `new recital-2026` in the shell to create `specs/recital-2026.json`.
To organize by composer, run `new classical/bach/goldberg`. This creates
`specs/classical/bach/goldberg.json`, including any missing folders.
Use `show goldberg` after syncing. Album IDs must be unique across all folders.

The `new` command also creates `sources/goldberg/`. New drafts start with
`"file_source": null`. Use just the recording
filename in `file_source` at either the album or track level. A track without
its own filename inherits the album recording. Moving a spec between composer
folders leaves its source directory unchanged.

Edit the generated file in your editor. For example, if you have a recording
at `sources/recital-2026/recital.flac`, you could split it into two tracks like this.

```json
{
  "title": "Spring Recital",
  "artist": "Riverside Quartet",
  "file_source": "recital.flac",
  "tracks": [
    {"title": "Opening", "start": "0:00", "end": "4:15"},
    {"title": "Finale", "start": "4:15"}
  ]
}
```

An album needs a title and at least one track. Tracks inherit album metadata
and can supply their own source, artist, composer, genre, URL, and chapters.
See [Classical Favorites](../examples/albums/classical-favorites.json) for
multiple recordings. Each track needs a local source or reference URL,
either directly or through the album. URLs are metadata only. Processing
requires a local recording.

## Applying changes

- `status` previews changes without updating albums. It checks JSON syntax,
  the [schema](../src/album_maestro/schemas/album.schema.json), timing and
  local source paths. Formatting changes alone do not count as edits.
- `sync` creates or replaces each changed album in its own transaction.
  Errors leave that album’s previous version intact. Other valid files still
  sync. Both commands return a nonzero exit code on errors in one-shot mode.
- `list`, `search`, `show` and `process` use SQLite. Save and sync before
  processing to pick up edits. Sync never regenerates audio.

The filename stem is the album reference. Use lowercase letters, numbers
and single hyphens. Subdirectories are scanned recursively, so references
must be unique across them. Moving a file between subdirectories preserves
its identity. Renaming a file creates a new reference and leaves the old
one listed as missing.

## Existing libraries and deletions

For each missing spec you want to keep, run `new ALBUM` with the existing
reference. This writes the stored album to JSON without overwriting a file.
Some older albums need additional fields or tracks to pass validation.
Review the files and run `status` before syncing.

To remove an album, delete its JSON file and review **all** missing entries
with `status`. Plain `sync` retains them. `sync --prune` removes every missing
entry from SQLite after a successful scan and sync. An empty `specs/`
directory therefore means every entry would be removed. Source recordings
and generated tracks are left alone.


## Upgrading existing recordings

Before opening an older library, back up its catalog and specs. The catalog
upgrade converts stored paths to filenames. It leaves audio and JSON untouched.
Copy recordings into `sources/<album-ref>/` and remove directory prefixes from
each JSON `file_source`. If two recordings in one album have the same filename,
the upgrade preserves their conflicting paths. Give them distinct filenames
and update the spec before processing. Run `status` and then `sync`.
