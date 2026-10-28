"""The learner's state: cards, sessions, attempts, evidence and reviews.

An attempt exists if and only if the student submitted. A card is derived state: it can
always be rebuilt by replaying the attempt log. Nothing here performs IO.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from dojo.domain.ids import (
    Assurance,
    AttemptId,
    AttemptKind,
    CurriculumId,
    EvaluatorId,
    Grade,
    ItemId,
    Json,
    Outcome,
    Phase,
    SessionId,
    SessionMode,
    Status,
)


@dataclass(frozen=True, slots=True)
class Card:
    curriculum: CurriculumId
    item: ItemId
    stability: float
    difficulty: float
    reps: int
    lapses: int
    due_at: datetime
    last_review_at: datetime | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class Session:
    id: SessionId
    curriculum: CurriculumId
    item: ItemId | None
    kind: AttemptKind
    phase: Phase
    started_at: datetime
    ended_at: datetime | None
    status: Status
    workspace: Path | None = None
    check_output: str | None = None
    hint_level: int = 0
    mode: SessionMode = SessionMode.SOLVE


@dataclass(frozen=True, slots=True)
class Turn:
    role: Literal["student", "tutor"]
    content: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class SubmissionFile:
    path: str
    content: str


@dataclass(frozen=True, slots=True)
class Attempt:
    id: AttemptId
    session: SessionId
    curriculum: CurriculumId
    item: ItemId
    kind: AttemptKind
    revision: int
    submitted_at: datetime
    duration_seconds: float | None
    hint_count: int
    grade: Grade | None
    outcome: Outcome | None
    claims: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class Evidence:
    evaluator: EvaluatorId
    assurance: Assurance
    outcome: Outcome
    score: float | None
    summary: str
    details: Json
    produced_at: datetime


@dataclass(frozen=True, slots=True)
class Review:
    agent: str
    content: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class CurriculumRecord:
    id: CurriculumId
    title: str
    version: str
    source: str
    license: str
    root: Path
    enrolled: bool
    item_count: int
    done_count: int


@dataclass(frozen=True, slots=True)
class SessionRecord:
    id: SessionId
    attempt_id: AttemptId
    curriculum: CurriculumId
    item: ItemId
    item_title: str
    kind: AttemptKind
    submitted_at: datetime
    grade: Grade | None
    outcome: Outcome | None
