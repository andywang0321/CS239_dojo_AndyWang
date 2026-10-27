from pathlib import Path

SOURCE = Path(__file__).parents[1] / "src" / "dojo"
CORE = ("domain", "app", "protocol")


def line_count(path: Path) -> int:
    return len(path.read_text().splitlines())


def test_core_files_stay_small() -> None:
    offenders = {
        str(path.relative_to(SOURCE)): line_count(path)
        for package in CORE
        for path in (SOURCE / package).rglob("*.py")
        if line_count(path) >= 150
    }
    assert not offenders, f"core files must stay under 150 lines: {offenders}"


def test_no_source_file_is_huge() -> None:
    offenders = {
        str(path.relative_to(SOURCE)): line_count(path)
        for path in SOURCE.rglob("*.py")
        if line_count(path) >= 300
    }
    assert not offenders, f"source files must stay under 300 lines: {offenders}"
