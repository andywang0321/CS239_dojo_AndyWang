"""Install local or git curriculum sources under the curricula directory.

A local source is symlinked into place and is never copied or deleted. A git source is
shallow-cloned into ``.tmp-<uuid>`` inside the curricula directory, validated by the
caller, then moved into ``curricula_dir/<id>``. Only directories this installer created
as temporary clones are ever removed.
"""

import shutil
import subprocess
import uuid
from pathlib import Path
from urllib.parse import urlparse

from dojo.app.enroll import InstallError
from dojo.domain.ids import CurriculumId

CLONE_TIMEOUT_SECONDS = 300
_GIT_SCHEMES = frozenset({"http", "https", "ssh", "git", "file"})
_GITHUB_PREFIX = "github.com/"


class CurriculumInstaller:
    def __init__(self, curricula_dir: Path, *, timeout: float = CLONE_TIMEOUT_SECONDS) -> None:
        self._curricula_dir = curricula_dir
        self._timeout = timeout
        self._temporary: set[Path] = set()

    def prepare(self, source: str) -> Path:
        """Return a local source resolved, or a shallow clone in a temporary directory."""
        if _is_git_source(source):
            return self._clone(source)
        return _local_source(source)

    def commit(self, prepared: Path, curriculum_id: CurriculumId) -> Path:
        """Put the prepared curriculum at ``curricula_dir/<id>`` and return that root."""
        target = self._curricula_dir / curriculum_id
        self._curricula_dir.mkdir(parents=True, exist_ok=True)
        if prepared in self._temporary:
            result = self._commit_clone(prepared, target)
            self._temporary.discard(prepared)
            return result
        return self._commit_local(prepared, target)

    def discard(self, prepared: Path) -> None:
        """Remove a prepared clone; a local source is never touched."""
        if prepared in self._temporary:
            self._temporary.discard(prepared)
            shutil.rmtree(prepared, ignore_errors=True)

    def _clone(self, source: str) -> Path:
        self._curricula_dir.mkdir(parents=True, exist_ok=True)
        destination = self._curricula_dir / f".tmp-{uuid.uuid4().hex}"
        self._temporary.add(destination)
        try:
            _clone(_clone_url(source), destination, self._timeout)
        except InstallError:
            self._temporary.discard(destination)
            shutil.rmtree(destination, ignore_errors=True)
            raise
        return destination

    def _commit_clone(self, prepared: Path, target: Path) -> Path:
        if target.is_symlink():
            raise InstallError(
                f"{target} links to a local curriculum; remove it before installing a git source"
            )
        if target.exists():
            _remove(target)
        try:
            prepared.rename(target)
        except OSError as exc:
            raise InstallError(f"cannot move {prepared} into place at {target}: {exc}") from None
        return target

    def _commit_local(self, source: Path, target: Path) -> Path:
        if target.is_symlink():
            if target.resolve() == source.resolve():
                return target
            raise InstallError(
                f"{target} already links to {target.resolve()}, not {source}; "
                "refusing to replace it"
            )
        if target.exists():
            raise InstallError(f"{target} already exists and is not a curriculum link")
        target.symlink_to(source, target_is_directory=True)
        return target


def _local_source(source: str) -> Path:
    try:
        resolved = Path(source).expanduser().resolve(strict=True)
    except OSError as exc:
        raise InstallError(f"cannot use local source {source!r}: {exc}") from None
    if not resolved.is_dir():
        raise InstallError(f"local source {source!r} is not a directory")
    return resolved


def _is_git_source(source: str) -> bool:
    if source.startswith(_GITHUB_PREFIX) or source.startswith("git@"):
        return True
    return urlparse(source).scheme in _GIT_SCHEMES


def _clone_url(source: str) -> str:
    if source.startswith(_GITHUB_PREFIX):
        return f"https://{source}"
    return source


def _clone(url: str, destination: Path, timeout: float) -> None:
    command = ["git", "clone", "--depth", "1", "--quiet", url, str(destination)]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired:
        raise InstallError(f"timed out after {timeout:g}s cloning {url}") from None
    except OSError as exc:
        raise InstallError(f"cannot run git to clone {url}: {exc}") from None
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "git clone failed").strip()
        raise InstallError(f"could not clone {url}: {detail}")


def _remove(target: Path) -> None:
    if target.is_symlink() or target.is_file():
        target.unlink()
    else:
        shutil.rmtree(target)
