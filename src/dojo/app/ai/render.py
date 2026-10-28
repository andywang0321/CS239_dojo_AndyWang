"""Render view material into stable, labeled text blocks for the agent messages."""

import json
from collections.abc import Mapping

from dojo.domain.ids import Grade
from dojo.domain.learning import Evidence, SubmissionFile


def sections(*blocks: tuple[str, str]) -> str:
    return "\n\n".join(f"{label}:\n{body}" for label, body in blocks)


def files_block(files: tuple[SubmissionFile, ...]) -> str:
    if not files:
        return "(none)"
    return "\n\n".join(f"--- {file.path} ---\n{file.content}" for file in files)


def solution_block(files: tuple[SubmissionFile, ...]) -> str:
    """The student's working solution, called out so the tutor reads it first."""
    for file in files:
        if file.path == "solution.py":
            return file.content
    return "(none)"


def other_files_block(files: tuple[SubmissionFile, ...]) -> str:
    """Every non-solution file; the solution has its own labeled block."""
    rest = tuple(file for file in files if file.path != "solution.py")
    return files_block(rest)


def evidence_block(evidence: tuple[Evidence, ...]) -> str:
    if not evidence:
        return "(none)"
    return "\n".join(_evidence_line(item) for item in evidence)


def grade_text(grade: Grade | None) -> str:
    return "not graded" if grade is None else f"{grade}/4"


def claims_block(claims: Mapping[str, str]) -> str:
    if not claims:
        return "(none)"
    return "\n".join(f"- {key}: {claims[key]}" for key in sorted(claims))


def _evidence_line(item: Evidence) -> str:
    score = f", score {item.score:.2f}" if item.score is not None else ""
    details = json.dumps(item.details, sort_keys=True, default=str)
    return "\n".join(
        (
            f"- {item.evaluator} ({item.assurance}{score}): {item.outcome}",
            f"  summary: {item.summary}",
            f"  details: {details}",
        )
    )
