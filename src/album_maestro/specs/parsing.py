"""Parse and format values from declarative album specifications."""

import math
from collections.abc import Mapping
from typing import Any

from album_maestro.specs.errors import SpecError
from album_maestro.validation import ValidationError, optional_text, required_text

__all__ = [
    "optional_text_field",
    "optional_timestamp",
    "required_text_field",
    "parse_timestamp",
    "format_timestamp",
]


def required_text_field(
    data: Mapping[str, Any], key: str, error_type: type[ValueError] = SpecError
) -> str:
    """Read a required string, using the caller's domain-specific error."""

    try:
        return required_text(data.get(key), key)
    except ValidationError as error:
        raise error_type(f"'{key}' must be a non-empty string") from error


def optional_text_field(data: Mapping[str, Any], key: str) -> str | None:
    """Read an optional string field, normalizing blanks to ``None``."""

    try:
        return optional_text(data.get(key), key)
    except ValidationError as error:
        raise SpecError(f"'{key}' must be a string") from error


def optional_timestamp(data: Mapping[str, Any], key: str) -> int | None:
    """Read an optional timestamp field as milliseconds."""

    value = optional_text_field(data, key)
    return parse_timestamp(value) if value is not None else None


def parse_timestamp(value: str) -> int:
    """Convert ``hh:mm:ss``, ``mm:ss``, or seconds into milliseconds."""

    parts = value.split(":")
    if not 1 <= len(parts) <= 3 or any(not part for part in parts):
        raise SpecError(f"invalid timestamp: {value!r}")

    try:
        numbers = [float(part) for part in parts]
    except ValueError as error:
        raise SpecError(f"invalid timestamp: {value!r}") from error

    if any(not math.isfinite(number) or number < 0 for number in numbers):
        raise SpecError(f"invalid timestamp: {value!r}")

    while len(numbers) < 3:
        numbers.insert(0, 0.0)
    hours, minutes, seconds = numbers
    return round((hours * 3600 + minutes * 60 + seconds) * 1000)


def format_timestamp(milliseconds: int | None) -> str:
    """Format milliseconds, displaying a missing value as an em dash."""

    if milliseconds is None:
        return "—"
    total_seconds, remainder = divmod(milliseconds, 1000)
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        prefix = f"{hours}:{minutes:02}:{seconds:02}"
    else:
        prefix = f"{minutes}:{seconds:02}"
    return f"{prefix}.{remainder:03}" if remainder else prefix
