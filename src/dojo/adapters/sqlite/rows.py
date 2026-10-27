"""Encode domain values as SQLite text and decode them back."""

import json
from datetime import datetime
from enum import StrEnum
from typing import Any, cast

from dojo.domain.ids import Grade


def encode_time(value: datetime) -> str:
    return value.isoformat()


def decode_time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def encode_optional_time(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


def decode_optional_time(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


def encode_json(value: object) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def decode_json(value: str) -> Any:
    return json.loads(value)


def decode_enum[T: StrEnum](kind: type[T], value: str) -> T:
    return kind(value)


def decode_optional_enum[T: StrEnum](kind: type[T], value: str | None) -> T | None:
    return None if value is None else kind(value)


def decode_grade(value: int | None) -> Grade | None:
    return None if value is None else cast(Grade, value)
