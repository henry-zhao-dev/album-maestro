# Album Maestro

The project began with a simple frustration: a long recording may contain a
complete album, but a music library sees only one file. As a classical music
enthusiast, I find this especially noticeable. A symphony, sonata, or recital
may contain several movements that listeners expect to find, name, and play
separately.

Album Maestro turns those recordings into player-friendly albums. You provide
the album and track details in JSON—even for multi-movement recordings or compilations
with different artists—and it creates separate, tagged files that ordinary
music players can browse. It works with local audio files and is not tied to a
particular genre.

## Requirements and installation

Docker is the primary way to run Album Maestro. The project image supplies
Python, Poetry, Album Maestro, FFmpeg, and `ffprobe` together.

### Docker setup

From the repository checkout, build the image and verify the CLI:

```shell
docker build --tag album-maestro:local .
./scripts/install-docker-cli
export PATH="$HOME/.local/bin:$PATH"
album-maestro --help
```

The installer places a small Docker launcher in `~/.local/bin`. If that
directory is not already on `PATH`, add the exported line to your shell
profile. The launcher mounts `~/Music/album-maestro` by default; set
`ALBUM_MAESTRO_LIB` to mount another host directory.

The complete workflow covers library initialization, source audio, interactive
commands, batch processing, ownership, and volumes in
[`docs/quick-start.md`](docs/quick-start.md).

### Manual installation fallback

If Docker is unavailable, install the runtime dependencies directly:

- Python 3.11 or newer
- [Poetry](https://python-poetry.org/)
- [FFmpeg](https://ffmpeg.org/), including `ffmpeg` and `ffprobe` on `PATH`

```shell
git clone https://github.com/henry-zhao-dev/album-maestro.git
cd album-maestro
poetry install
eval $(poetry env activate)
album-maestro --help
```

Install FFmpeg with `brew install ffmpeg` on macOS or `sudo apt install ffmpeg`
on Debian and Ubuntu.

## See it in action

Open an initialized library with `album-maestro DIRECTORY`. With the Docker
launcher, `.` refers to the mounted library. For a local installation, it
refers to your current directory. This example assumes you have copied the
Vivaldi specification and recording as described in the quick start.

```console
$ album-maestro .
Library: Classical
Directory: /library
Type help for commands or exit to leave.
Classical> sources
Classical> specs
Classical> status
Classical> sync
Classical> search --composer Vivaldi
Classical> process vivaldi-autumn
Classical> exit
```

Use `help COMMAND` for options. Terminals with Python readline support offer
history and Tab completion for commands, album references, and paths. Ctrl+C
interrupts the current operation. Ctrl+D or `exit` closes the session.

For scripts, run `album-maestro DIRECTORY COMMAND`, for example
`album-maestro ~/Music/classical list`. You can omit the directory when
working in the library. Each invocation selects its own library. Relative
processing paths start at that library’s root.

After processing, the catalog shows one album with three tracks, and the
player-friendly files are written under `tracks/`:

```text
$ album-maestro list
REFERENCE                TITLE                     ARTIST                        GENRE      TRACKS
-----------------------  ------------------------  ----------------------------  ---------  ------
vivaldi-autumn  The Four Seasons: Autumn  The Modena Chamber Orchestra  Classical  3

$ album-maestro process vivaldi-autumn
[INFO] Processed .../I. Allegro.mp3
[INFO] Processed .../II. Adagio molto.mp3
[INFO] Processed .../III. Allegro.mp3
```

For complete Docker setup, source preparation, JSON editing, catalog
inspection, and local processing, see the
[quick-start guide](docs/quick-start.md).

## Commands

| Command | Purpose |
| --- | --- |
| `sources` / `specs` | List files under `sources/` or JSON files under `specs/` |
| `init [DIRECTORY]` | Create a library named after the directory or set `--name NAME` |
| `version` | Show the installed Album Maestro version |
| `new ALBUM` | Create an editable JSON file under `specs/` |
| `status` | Validate specs and preview catalog changes |
| `sync [--prune]` | Apply valid changes and optionally remove missing entries |
| `list` | List albums and track counts |
| `search` | Search title, artist, composer, and genre |
| `show ALBUM` | Show album details and tracks |
| `process ALBUM...` / `process --all` | Create tagged files from local sources; `--output` changes the destination |

Run `album-maestro COMMAND --help` for the full options. Search filters are
case-insensitive and can be combined.

## Catalog and JSON specifications

Edit the JSON files under `specs/` in your preferred editor. The filename
without `.json` is the album reference. Changing a title keeps the reference
stable. Use `new my-album` to start a template, then fill in the track details.
The album `file_source` starts as `null`. Run `status` to check your work and `sync` to
update SQLite. Search, display, and processing use the last synced data.

Deleting a file leaves the catalog entry intact until `sync --prune`.
For an existing catalog without JSON files, use `new ALBUM` with each
existing reference to recover its metadata before considering pruning.

For field requirements, inherited defaults, source validation, and a complete
workflow, see
[`docs/sync-catalog-with-json.md`](docs/sync-catalog-with-json.md).

### SQLite migrations

Album Maestro applies [migrations](src/album_maestro/migrations) automatically
and tracks the schema version with SQLite’s `PRAGMA user_version`. Migrations
are forward-only, so back up your database before upgrading.

### Optional metadata

Set artist, composer, and genre in the album JSON. Tracks inherit missing
values from their album. If every track names the same composer, sync uses
that composer when the album omits one. If the album omits the artist, sync uses the
track artist when every track names the same artist. Otherwise it uses the
album composer when available. The final artist and genre fallbacks are
`Various Artists` and `Unknown Genre`. Unset composers are omitted from tags.

### Catalog validation

[validation.py](src/album_maestro/validation.py) defines the field rules.
Each specification replaces the complete album definition on sync.

| Field | Rule | Validation function |
| --- | --- | --- |
| Library name, album and track titles | Trim whitespace and reject blank values | `required_text` |
| Artist, composer, genre, URL, chapter title | Trim whitespace and turn blanks into `None`. URLs are stored as text without checking the address. | `optional_text` |
| Album reference | Use a unique lowercase kebab-case filename stem. | `specs.catalog_reference` |
| Album or track source | Allow an unset source. Use a filename under `sources/<album-ref>/`. | `validate_file_source` |
| Track start and end | Use nonnegative integer milliseconds. An omitted start counts as zero. An explicit end must be later than the start. | `validate_timing` |
| Chapter start and end | Starts must increase strictly. Each chapter must fit within known track bounds. | `validate_timing` |
| Resolved track metadata | Require an album title, track title, album artist, artist and genre after applying defaults. | `validate_request` |

JSON parsing can run without a library. File checks run when saving and again
when resolving a source for processing. SQLite enforces unique references,
parent relationships and positions. For timing edits, the database reads
the unchanged bounds and chapters in the same transaction and calls
`validate_timing` on the combined values. The pipeline checks output paths
and compares timing with the actual recording duration.

## Processing local audio

The `album-maestro process ALBUM` command turns each catalog track into a
player-friendly audio file. Album defaults and track overrides are first
resolved into a complete request containing the source file, time range,
metadata, track number, and optional chapters. The source is resolved inside
the album's `sources/<album-ref>/` directory. For example, `new bach/goldberg`
creates `sources/goldberg/`. Set `"file_source": "disc.m4a"` to use
`sources/goldberg/disc.m4a`. Different albums can reuse that filename.
See [upgrading existing recordings](docs/sync-catalog-with-json.md#upgrading-existing-recordings)
if your library uses the older layout.

The processing pipeline then:

- uses `ffprobe` to read the source duration and verifies that the selected time
  range fits within the recording;
- uses FFmpeg to write the selected range of the first audio stream to M4A,
  keeping embedded JPEG or PNG artwork and excluding video;
- applies standard `title`, `artist`, `album_artist`, `album`, `composer`,
  `genre`, and `track` tags;
- translates catalog chapters into FFmpeg metadata relative to the trimmed
  output; and
- moves the completed file to a validated path under the selected output
  directory.

Every processed track uses the `.m4a` extension. FFmpeg copies AAC audio and
uncut Apple Lossless (ALAC) audio. It trims ALAC losslessly and encodes other
codecs, including FLAC, MP3 and WebM/Opus audio, to AAC at a target of 256 kbps.
AAC encoding is lossy. The original recordings stay in `sources/`.

```text
tracks/<album artist>/<album title>/<track title>.m4a
```

Output path components are checked before writing, so catalog values cannot
escape the output directory. By default, `process` skips existing track files.
Use `process ALBUM --overwrite` or `process --all --overwrite` to replace them.

For batch processing, `album-maestro process --all`
or multiple album references logs failures per track and continues with the
remaining work. The command returns a failure status if anything failed, making
progress possible without hiding errors.

URLs are catalog references only and are never used as audio sources. Deleting
an album removes catalog records only; source and generated audio files remain.

## License

Album Maestro is licensed under the [MIT License](LICENSE).
