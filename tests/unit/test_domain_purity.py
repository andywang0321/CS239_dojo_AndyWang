"""The functional core stays pure: no IO imports, no clocks, no environment reads."""

import ast
from pathlib import Path

import pytest

DOMAIN = Path(__file__).resolve().parents[2] / "src" / "dojo" / "domain"

_IO_IMPORTS = frozenset({"os", "subprocess", "sqlite3", "httpx", "socket", "urllib"})
_CLOCK_CALLS = frozenset(
    {
        "datetime.now",
        "datetime.datetime.now",
        "datetime.utcnow",
        "datetime.datetime.utcnow",
        "datetime.today",
        "datetime.date.today",
        "date.today",
        "time.time",
        "time.monotonic",
    }
)
_IO_CALLS = frozenset({"open", "input"})
_IO_METHODS = frozenset(
    {
        "open",
        "read",
        "read_text",
        "read_bytes",
        "write",
        "write_text",
        "write_bytes",
        "iterdir",
        "glob",
        "rglob",
        "mkdir",
        "unlink",
        "rename",
        "replace",
        "touch",
        "exists",
        "is_file",
        "is_dir",
        "stat",
    }
)
_ENV_NAMES = frozenset({"environ", "getenv"})


def _dotted(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _dotted(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    return ""


def _violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in _IO_IMPORTS:
                    problems.append(f"{path.name}:{node.lineno}: imports {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in _IO_IMPORTS:
                problems.append(f"{path.name}:{node.lineno}: imports from {node.module}")
        elif isinstance(node, ast.Call):
            name = _dotted(node.func)
            if name in _CLOCK_CALLS or name in _IO_CALLS or name.rsplit(".", 1)[-1] in _IO_METHODS:
                problems.append(f"{path.name}:{node.lineno}: calls {name}()")
        elif isinstance(node, ast.Name) and node.id in _ENV_NAMES:
            problems.append(f"{path.name}:{node.lineno}: reads {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in _ENV_NAMES:
            problems.append(f"{path.name}:{node.lineno}: reads {node.attr}")
    return problems


def test_the_domain_package_is_where_we_think_it_is() -> None:
    modules = {path.stem for path in DOMAIN.glob("*.py")}

    assert {"schedule", "evidence", "progress"} <= modules


@pytest.mark.parametrize("path", sorted(DOMAIN.glob("*.py")), ids=lambda path: path.name)
def test_domain_module_is_pure(path: Path) -> None:
    problems = _violations(path)

    assert not problems, "domain modules must stay pure:\n" + "\n".join(problems)
