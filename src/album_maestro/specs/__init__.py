"""Loading and validation for persistent album specifications."""

from album_maestro.specs.errors import SpecError
from album_maestro.specs.parsing import (
    optional_text_field,
    optional_timestamp,
    required_text_field,
    parse_timestamp,
    format_timestamp,
)
from album_maestro.specs.catalog import (
    catalog_reference,
    dump_album,
    load_album,
)
from album_maestro.validation import reference_from_text
from album_maestro.specs.schema import validate_album
from album_maestro.specs.storage import load_json, set_json_fields, write_json

__all__ = [
    "SpecError",
    "catalog_reference",
    "dump_album",
    "load_album",
    "load_json",
    "optional_text_field",
    "optional_timestamp",
    "parse_timestamp",
    "format_timestamp",
    "required_text_field",
    "reference_from_text",
    "set_json_fields",
    "validate_album",
    "write_json",
]
