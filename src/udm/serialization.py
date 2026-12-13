import json

from dataclasses import fields, is_dataclass
from typing import cast

from .models import UnifiedDocument

type JsonValue = (
    None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]
)


def _serialize(value: object) -> JsonValue:
    """Convert a UDM value into a JSON-compatible value."""

    if value is None or isinstance(value, (bool, int, float, str)):
        return value

    if is_dataclass(value) and not isinstance(value, type):
        result: dict[str, JsonValue] = {"__type__": type(value).__name__}

        for definition in fields(value):
            property_value = cast(
                object,
                getattr(value, definition.name),
            )

            result[definition.name] = _serialize(property_value)

        return result

    if isinstance(value, (list, tuple)):
        return [
            _serialize(item)
            for item in cast(
                list[object] | tuple[object, ...],
                value,
            )
        ]

    if isinstance(value, dict):
        result = {}

        for key, item in cast(dict[object, object], value).items():

            if not isinstance(key, str):
                raise TypeError("JSON dictionary keys must be strings.")

            result[key] = _serialize(item)

        return result

    raise TypeError(f"Unsupported UDM value: {type(value).__name__}")


def to_dict(
    document: UnifiedDocument,
) -> dict[str, JsonValue]:
    """Convert a UDM document into a JSON-compatible dictionary."""

    result = _serialize(document)

    if not isinstance(result, dict):
        raise TypeError("Serialized UDM must be a dictionary.")

    return result


def to_json(
    document: UnifiedDocument,
    *,
    indent: int | None = None,
) -> str:
    """Serialize a UDM document into JSON."""

    return json.dumps(
        to_dict(document),
        ensure_ascii=False,
        allow_nan=False,
        indent=indent,
    )
