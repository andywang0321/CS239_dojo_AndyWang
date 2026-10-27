"""Resolve manifest paths against the curriculum root without letting them leave it."""

from pathlib import Path


class PathProblem(ValueError):
    """A declared path is absolute, unresolvable, or resolves outside the root."""


def resolve_inside(root: Path, declared: str) -> Path:
    if not declared:
        raise PathProblem("path is empty; it must be relative to the curriculum root")
    relative = Path(declared)
    if relative.is_absolute():
        raise PathProblem(f"{declared!r} is absolute; paths are relative to the curriculum root")
    try:
        base = root.resolve()
        resolved = (base / relative).resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise PathProblem(f"{declared!r} cannot be resolved: {exc}") from None
    if resolved == base:
        raise PathProblem(f"{declared!r} resolves to the curriculum root, not a path inside it")
    if not resolved.is_relative_to(base):
        raise PathProblem(f"{declared!r} escapes the curriculum root")
    return resolved
