import json
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter, ValidationError

from album_maestro.errors import SpecError
from album_maestro.models import Album

_album_adapter = TypeAdapter(Album)


def load_album(path: str | Path) -> Album:
    spec = _load_json(path)

    try:
        return _album_adapter.validate_python(spec)
    except ValidationError as error:
        raise SpecError(str(error)) from error


def _load_json(path: str | Path) -> Any:
    try:
        with Path(path).open(encoding="utf-8") as json_file:
            return json.load(json_file)
    except OSError as error:
        raise SpecError(f"Cannot read JSON: {error}") from error
    except json.JSONDecodeError as error:
        raise SpecError(
            f"Invalid JSON at line {error.lineno}: {error.msg}"
        ) from error
