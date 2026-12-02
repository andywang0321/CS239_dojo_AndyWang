"""Load and statically validate a curriculum's ``curriculum.toml``.

Nothing here starts a server, calls a tool or imports curriculum code. The manifest is
read once, hashed, parsed into the strict Pydantic shape and checked semantically; every
problem is collected before ``ManifestErrors`` is raised.
"""

import hashlib
import tomllib
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from dojo.domain.catalog import Curriculum
from dojo.protocol.catalog import build_curriculum
from dojo.protocol.errors import ManifestError, ManifestErrors
from dojo.protocol.models import Manifest
from dojo.protocol.validate import SUPPORTED_CONTRACTS, validate_manifest

__all__ = [
    "MANIFEST_FILENAME",
    "SUPPORTED_CONTRACTS",
    "ManifestError",
    "ManifestErrors",
    "load_manifest",
]

MANIFEST_FILENAME = "curriculum.toml"


def load_manifest(root: Path) -> Curriculum:
    resolved_root = root.resolve()
    manifest_path = resolved_root / MANIFEST_FILENAME
    data = _read(manifest_path)
    manifest = _shape(manifest_path, _decode(manifest_path, data))
    errors = validate_manifest(manifest, resolved_root, manifest_path)
    if errors:
        raise ManifestErrors(errors)
    return build_curriculum(manifest, resolved_root, hashlib.sha256(data).hexdigest())


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ManifestErrors([ManifestError(str(path), f"cannot read manifest: {exc}")]) from None


def _decode(path: Path, data: bytes) -> dict[str, Any]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ManifestErrors([ManifestError(str(path), f"manifest is not UTF-8: {exc}")]) from None
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ManifestErrors([ManifestError(str(path), f"invalid TOML: {exc}")]) from None


def _shape(path: Path, document: dict[str, Any]) -> Manifest:
    try:
        return Manifest.model_validate(document)
    except ValidationError as exc:
        raise ManifestErrors(_shape_errors(path, exc)) from None


def _shape_errors(path: Path, exc: ValidationError) -> list[ManifestError]:
    return [
        ManifestError(
            _error_path(path, error["loc"]),
            _shape_message(error["type"], error["msg"]),
        )
        for error in exc.errors()
    ]


def _error_path(path: Path, loc: tuple[int | str, ...]) -> str:
    if not loc:
        return str(path)
    return f"{path}:{_locator(loc)}"


def _locator(loc: tuple[int | str, ...]) -> str:
    text = ""
    for part in loc:
        if isinstance(part, int):
            text += f"[{part}]"
        else:
            text += f".{part}" if text else part
    return text


def _shape_message(kind: str, message: str) -> str:
    if kind == "extra_forbidden":
        return "unknown key"
    if kind == "missing":
        return "missing required key"
    return message
