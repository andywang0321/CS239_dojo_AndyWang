"""The subject-agnostic vocabulary. A noun that only makes sense for one curriculum
belongs in that curriculum, not here."""

from enum import StrEnum
from typing import Literal

type CurriculumId = str
type TopicId = str
type ItemId = str
type EvaluatorId = str
type SessionId = str
type AttemptId = str
type Json = dict[str, Json] | list[Json] | str | int | float | bool | None
type Grade = Literal[1, 2, 3, 4]


class Phase(StrEnum):
    SOLVING = "solving"
    POST_SOLVE = "post_solve"
    LEARNING = "learning"


class SessionMode(StrEnum):
    SOLVE = "solve"
    DISCUSSION = "discussion"
    POLISH = "polish"


class Assurance(StrEnum):
    MACHINE = "machine"
    MEASURED = "measured"
    JUDGED = "judged"
    SELF = "self"


class Outcome(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    PARTIAL = "partial"
    ERROR = "error"
    UNRESOLVED = "unresolved"


class AttemptKind(StrEnum):
    SOLVE = "solve"
    WARMUP = "warmup"
    LEARN = "learn"


class Status(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    ABANDONED = "abandoned"
