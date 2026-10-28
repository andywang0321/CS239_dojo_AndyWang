"""The shell rc block that exports ``DOJO_API_KEY``.

The key is written as a marked block so a re-run replaces only dojo's lines and leaves
the rest of the file untouched. The first edit backs the file up once, and every write
goes through a temporary file, so a failure never leaves a half-written rc.
"""

import os
import re
import shlex
import tempfile
from dataclasses import dataclass
from pathlib import Path

BEGIN = "# >>> dojo setup >>>"
END = "# <<< dojo setup <<<"


class ShellRcError(Exception):
    """The shell rc cannot be read, backed up or written."""


@dataclass(frozen=True, slots=True)
class Shell:
    name: str
    rc_path: Path


def detect_shell(shell: str | None, home: Path) -> Shell:
    """Map ``$SHELL`` to a supported rc file; an unknown shell defaults to zsh."""
    name = Path(shell or "").name.lower()
    if "fish" in name:
        return Shell("fish", home / ".config" / "fish" / "config.fish")
    if "bash" in name:
        return Shell("bash", home / ".bashrc")
    return Shell("zsh", home / ".zshrc")


def install_key(path: Path, key: str, shell_name: str) -> Path | None:
    """Put the key in the marked block and return the backup path, if one was made."""
    block = _block(shell_name, key)
    original = _read(path)
    backup = _backup(path, original)
    updated = _with_block(original, block)
    if updated != original:
        _write_atomic(path, updated)
    return backup


def _block(shell_name: str, key: str) -> str:
    if shell_name == "fish":
        assignment = f"set -gx DOJO_API_KEY {_fish_quote(key)}"
    else:
        assignment = f"export DOJO_API_KEY={shlex.quote(key)}"
    return f"{BEGIN}\n{assignment}\n{END}"


def _read(path: Path) -> str:
    if not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ShellRcError(f"cannot read {path}: {exc}") from None


def _backup(path: Path, original: str) -> Path | None:
    if not path.exists():
        return None
    backup = path.with_name(f"{path.name}.dojo-backup")
    if backup.exists():
        return backup
    try:
        backup.write_text(original, encoding="utf-8")
    except OSError as exc:
        raise ShellRcError(f"cannot back up {path} to {backup}: {exc}") from None
    return backup


def _with_block(text: str, block: str) -> str:
    pattern = re.compile(
        rf"^{re.escape(BEGIN)}\n.*?^{re.escape(END)}\n?",
        re.MULTILINE | re.DOTALL,
    )
    if pattern.search(text):
        return pattern.sub(lambda _match: f"{block}\n", text, count=1)
    dangling = text.find(BEGIN)
    if dangling != -1 and text.find(END, dangling) == -1:
        text = text[:dangling]
    prefix = text
    if prefix and not prefix.endswith("\n"):
        prefix += "\n"
    return f"{prefix}{block}\n"


def _fish_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("'", "\\'")
    return f"'{escaped}'"


def _write_atomic(path: Path, text: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
        )
    except OSError as exc:
        raise ShellRcError(f"cannot write {path}: {exc}") from None
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except OSError as exc:
        Path(temporary).unlink(missing_ok=True)
        raise ShellRcError(f"cannot write {path}: {exc}") from None
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
