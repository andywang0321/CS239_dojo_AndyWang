"""Read models for the saved practice history: discussions, snapshots and attempts."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from dojo.domain.ids import SessionMode
from dojo.domain.learning import Attempt, Evidence, Review, Session, SubmissionFile


@dataclass(frozen=True, slots=True)
class DiscussionTurn:
    role: Literal["student", "reviewer"]
    content: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class SnapshotRecord:
    mode: SessionMode
    reason: str
    files: tuple[SubmissionFile, ...]
    created_at: datetime


@dataclass(frozen=True, slots=True)
class AttemptDetail:
    session: Session
    attempt: Attempt
    files: tuple[SubmissionFile, ...]
    evidence: tuple[Evidence, ...]
    review: Review | None
