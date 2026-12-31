# Quick start

Use a local recording and a JSON file to catalog and process three movements
from Vivaldi’s Autumn. See [recording credits](../examples/sources/ATTRIBUTION.md).

Docker is the primary runtime for this walkthrough. If Docker is unavailable,
use the manual installation fallback documented in the main
[`README.md`](../README.md).

## 1. Set up Docker

From the repository checkout, build the image and install the user-level
launcher:

```shell
docker build --tag album-maestro:local .
./scripts/install-docker-cli
export PATH="$HOME/.local/bin:$PATH"
```

Add the `PATH` line to your shell profile if the installer reports that
`~/.local/bin` is not already on `PATH`. From this point forward, use
`album-maestro` directly; the launcher handles Docker for every command.

The launcher mounts `~/Music/album-maestro` by default. Export
`ALBUM_MAESTRO_LIB` to make the host directory explicit, or change its value
to use another directory:

```shell
export ALBUM_MAESTRO_LIB="$HOME/Music/album-maestro"
```

## 2. Create a library

For a new library, initialize the mounted directory once. Skip this step
for an existing library.

```shell
album-maestro init . --name Classical
```

Copy the [example spec](../examples/albums/vivaldi-autumn.json) and its
recording into the mounted directory. The commands skip existing files.

```shell
mkdir -p "$ALBUM_MAESTRO_LIB/specs" "$ALBUM_MAESTRO_LIB/sources/vivaldi-autumn"
cp -n examples/albums/vivaldi-autumn.json "$ALBUM_MAESTRO_LIB/specs/"
cp -n examples/sources/vivaldi-autumn.mp3 "$ALBUM_MAESTRO_LIB/sources/vivaldi-autumn/"
```

## 3. Check and sync

```console
$ album-maestro .
Library: Classical
Directory: /library
Type help for commands or exit to leave.
Classical> sources
sources/vivaldi-autumn/vivaldi-autumn.mp3
Classical> specs
specs/vivaldi-autumn.json
Classical> status
New  vivaldi-autumn
Classical> sync
Created  vivaldi-autumn
Classical> search --composer Vivaldi
Classical> show vivaldi-autumn
```

## 4. Edit the JSON

Open `$ALBUM_MAESTRO_LIB/specs/vivaldi-autumn.json` in your editor.
Change the first track title, save, and return to the same session.

```console
Classical> status
Modified  vivaldi-autumn
Classical> sync
Updated  vivaldi-autumn
Classical> process vivaldi-autumn
Classical> exit
```

Find the three tagged files under `$ALBUM_MAESTRO_LIB/tracks/`. To run
a single command from the terminal, try `album-maestro . list`.

For your own recording, run `new my-album` in the session. Edit the generated
file to match your source and track times, then repeat `status` and `sync`.
See [sync behavior](sync-catalog-with-json.md) for validation and removal.
