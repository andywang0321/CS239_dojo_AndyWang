"""Helpers shared by the integration suite.

The shipped example routes its post-solve review over A2A. The phase-3 LLM-review tests
enroll a temporary copy whose `[capabilities.review]` is rewritten back to `impl = "llm"`;
the `[agents.reviewer]` declaration stays and is simply unused. Copying the example also
keeps its `.venv` (created by the real MCP server) out of the repository.
"""

import shutil
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = REPO_ROOT / "curriculum-kit" / "example"

_A2A_REVIEW = '[capabilities.review]\nimpl = "a2a"\nagent = "reviewer"\nskill = "review"'
_LLM_REVIEW = (
    '[capabilities.review]\nimpl = "llm"\nprompt = "prompts/reviewer.md"\nmodel = "reviewer"'
)


def copy_example(tmp_path: Path, *, llm_review: bool = False, name: str = "example") -> Path:
    """Copy the example; `llm_review` selects the fallback LLM reviewer instead of A2A."""
    source = tmp_path / name
    shutil.copytree(EXAMPLE, source, ignore=shutil.ignore_patterns(".venv", "__pycache__"))
    if llm_review:
        path = source / "curriculum.toml"
        manifest = path.read_text(encoding="utf-8")
        assert _A2A_REVIEW in manifest
        path.write_text(manifest.replace(_A2A_REVIEW, _LLM_REVIEW), encoding="utf-8")
    return source


@dataclass
class DemoEditor:
    """A scripted editor: it writes the solution instead of launching anything."""

    solution: str
    opened: list[Path] = field(default_factory=list)

    def open(self, path: Path) -> None:
        self.opened.append(path)
        (path / "solution.py").write_text(self.solution, encoding="utf-8")
