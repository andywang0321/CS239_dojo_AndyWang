"""Installer behaviour: local symlinks, git clones, refusals and discard."""

import subprocess
from pathlib import Path

import pytest

from dojo.adapters import installer as installer_module
from dojo.adapters.installer import CurriculumInstaller
from dojo.app.enroll import InstallError


def make_local_source(root: Path, name: str = "source") -> Path:
    source = root / name
    source.mkdir(parents=True)
    (source / "curriculum.toml").write_text("[dojo]\nformat = 1\n", encoding="utf-8")
    (source / "statement.md").write_text("hello\n", encoding="utf-8")
    return source


def git(*args: str, cwd: Path) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def make_bare_repository(root: Path, name: str = "origin") -> Path:
    work = root / f"{name}-work"
    work.mkdir()
    (work / "curriculum.toml").write_text('[dojo]\nid = "example"\n', encoding="utf-8")
    (work / "statement.md").write_text("hello\n", encoding="utf-8")
    git("init", "-q", cwd=work)
    git("add", "-A", cwd=work)
    git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-q",
        "-m",
        "initial",
        cwd=work,
    )
    bare = root / f"{name}.git"
    git("clone", "-q", "--bare", str(work), str(bare), cwd=root)
    return bare


def test_a_local_source_is_symlinked_and_the_same_link_is_reused(tmp_path: Path) -> None:
    source = make_local_source(tmp_path)
    curricula = tmp_path / "curricula"
    installer = CurriculumInstaller(curricula)
    prepared = installer.prepare(str(source))

    assert prepared == source.resolve()
    final = installer.commit(prepared, "example")

    assert final == curricula / "example"
    assert final.is_symlink()
    assert final.resolve() == source.resolve()
    assert (final / "curriculum.toml").is_file()
    assert installer.commit(prepared, "example") == final


def test_a_second_local_source_cannot_take_over_the_same_id(tmp_path: Path) -> None:
    source = make_local_source(tmp_path)
    other = make_local_source(tmp_path, "other")
    curricula = tmp_path / "curricula"
    installer = CurriculumInstaller(curricula)
    final = installer.commit(installer.prepare(str(source)), "example")

    with pytest.raises(InstallError, match="refusing to replace"):
        installer.commit(installer.prepare(str(other)), "example")

    assert final.resolve() == source.resolve()
    assert other.is_dir()


def test_discard_never_deletes_a_local_source(tmp_path: Path) -> None:
    source = make_local_source(tmp_path)
    installer = CurriculumInstaller(tmp_path / "curricula")
    prepared = installer.prepare(str(source))

    installer.discard(prepared)

    assert source.is_dir()
    assert (source / "curriculum.toml").is_file()


def test_a_local_source_must_be_an_existing_directory(tmp_path: Path) -> None:
    installer = CurriculumInstaller(tmp_path / "curricula")
    missing = tmp_path / "missing"
    file_source = tmp_path / "file.txt"
    file_source.write_text("not a directory", encoding="utf-8")

    with pytest.raises(InstallError, match="cannot use local source"):
        installer.prepare(str(missing))
    with pytest.raises(InstallError, match="not a directory"):
        installer.prepare(str(file_source))


def test_a_local_commit_refuses_to_replace_an_installed_directory(tmp_path: Path) -> None:
    source = make_local_source(tmp_path)
    curricula = tmp_path / "curricula"
    (curricula / "example").mkdir(parents=True)
    installer = CurriculumInstaller(curricula)

    with pytest.raises(InstallError, match="already exists"):
        installer.commit(installer.prepare(str(source)), "example")


def test_a_git_source_is_cloned_then_committed(tmp_path: Path) -> None:
    bare = make_bare_repository(tmp_path)
    curricula = tmp_path / "curricula"
    installer = CurriculumInstaller(curricula)

    prepared = installer.prepare(bare.as_uri())

    assert prepared.parent == curricula
    assert prepared.name.startswith(".tmp-")
    assert (prepared / "curriculum.toml").is_file()

    final = installer.commit(prepared, "example")

    assert final == curricula / "example"
    assert (final / "curriculum.toml").is_file()
    assert not prepared.exists()
    installer.discard(prepared)
    assert final.is_dir()


def test_a_git_commit_replaces_an_existing_clone(tmp_path: Path) -> None:
    bare = make_bare_repository(tmp_path)
    curricula = tmp_path / "curricula"
    installer = CurriculumInstaller(curricula)
    final = installer.commit(installer.prepare(bare.as_uri()), "example")
    (final / "stale.txt").write_text("stale", encoding="utf-8")

    replacement = installer.commit(installer.prepare(bare.as_uri()), "example")

    assert replacement == final
    assert not (final / "stale.txt").exists()
    assert (final / "curriculum.toml").is_file()


def test_discard_removes_only_the_temporary_clone(tmp_path: Path) -> None:
    bare = make_bare_repository(tmp_path)
    curricula = tmp_path / "curricula"
    installer = CurriculumInstaller(curricula)
    prepared = installer.prepare(bare.as_uri())
    assert prepared.is_dir()

    installer.discard(prepared)

    assert not prepared.exists()
    assert curricula.is_dir()
    assert list(curricula.iterdir()) == []


def test_a_git_commit_refuses_to_replace_a_local_link(tmp_path: Path) -> None:
    source = make_local_source(tmp_path)
    bare = make_bare_repository(tmp_path)
    curricula = tmp_path / "curricula"
    installer = CurriculumInstaller(curricula)
    link = installer.commit(installer.prepare(str(source)), "example")
    prepared = installer.prepare(bare.as_uri())

    with pytest.raises(InstallError, match="links to a local curriculum"):
        installer.commit(prepared, "example")

    assert link.is_symlink()
    assert link.resolve() == source.resolve()
    installer.discard(prepared)
    assert not prepared.exists()


def test_a_failed_clone_is_an_install_error_and_leaves_no_temporary_directory(
    tmp_path: Path,
) -> None:
    curricula = tmp_path / "curricula"
    installer = CurriculumInstaller(curricula)

    with pytest.raises(InstallError, match="could not clone"):
        installer.prepare((tmp_path / "missing.git").as_uri())

    assert curricula.is_dir()
    assert list(curricula.iterdir()) == []


def test_a_failed_move_becomes_an_install_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bare = make_bare_repository(tmp_path)
    curricula = tmp_path / "curricula"
    installer = CurriculumInstaller(curricula)
    prepared = installer.prepare(bare.as_uri())

    def fail_rename(self: Path, target: Path) -> Path:
        raise OSError("simulated disk failure")

    monkeypatch.setattr(Path, "rename", fail_rename)

    with pytest.raises(InstallError, match="cannot move"):
        installer.commit(prepared, "example")

    installer.discard(prepared)
    assert not prepared.exists()
    assert not (curricula / "example").exists()


@pytest.mark.parametrize(
    ("source", "url"),
    [
        ("https://example.invalid/repo.git", "https://example.invalid/repo.git"),
        ("http://example.invalid/repo.git", "http://example.invalid/repo.git"),
        ("ssh://git@example.invalid/repo.git", "ssh://git@example.invalid/repo.git"),
        ("git://example.invalid/repo.git", "git://example.invalid/repo.git"),
        ("git@github.com:owner/repo.git", "git@github.com:owner/repo.git"),
        ("file:///tmp/dojo-repo.git", "file:///tmp/dojo-repo.git"),
        ("github.com/owner/repo", "https://github.com/owner/repo"),
    ],
)
def test_every_git_source_kind_is_cloned_with_argv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str, url: str
) -> None:
    calls: list[list[str]] = []

    def fake_run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        Path(command[-1]).mkdir(parents=True)
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(installer_module.subprocess, "run", fake_run)
    installer = CurriculumInstaller(tmp_path / "curricula")

    prepared = installer.prepare(source)

    assert calls == [["git", "clone", "--depth", "1", "--quiet", url, str(prepared)]]
    installer.discard(prepared)
