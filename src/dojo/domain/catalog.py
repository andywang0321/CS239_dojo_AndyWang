"""What a curriculum declares: its identity, its outline, and the files it points at.

These are values. The loader builds them; the store persists them; the session reads
them. None of them performs IO.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from dojo.domain.ids import Assurance, CurriculumId, EvaluatorId, ItemId, TopicId

type CapabilityImpl = Literal["llm", "mcp", "a2a", "default"]


@dataclass(frozen=True, slots=True)
class Display:
    topic: str
    item: str
    outline: str
    difficulty: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Topic:
    id: TopicId
    title: str
    summary: str
    prereqs: tuple[TopicId, ...]
    position: int


@dataclass(frozen=True, slots=True)
class Evaluator:
    id: EvaluatorId
    tool: str
    assurance: Assurance
    required: bool
    timeout_seconds: float


@dataclass(frozen=True, slots=True)
class Item:
    id: ItemId
    topic: TopicId
    title: str
    difficulty: str | None
    position: int
    external_id: str | None
    retired: bool
    statement: Path
    workspace: Path
    check: tuple[str, ...] | None
    evaluators: tuple[EvaluatorId, ...]
    claims: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ServerSpec:
    command: tuple[str, ...]
    transport: str = "stdio"


@dataclass(frozen=True, slots=True)
class Capability:
    impl: CapabilityImpl
    prompt: str | None = None
    model: str | None = None
    hint_policy: str | None = None
    agent: str | None = None
    skill: str | None = None
    tool: str | None = None


@dataclass(frozen=True, slots=True)
class Aliases:
    topics: Mapping[TopicId, TopicId] = field(default_factory=dict)
    items: Mapping[ItemId, ItemId] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Agent:
    id: str
    url: str
    command: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class ReflectionQuestion:
    id: str
    prompt: str


@dataclass(frozen=True, slots=True)
class Curriculum:
    id: CurriculumId
    title: str
    version: str
    source: str
    license: str
    root: Path
    manifest_hash: str
    topics: tuple[Topic, ...]
    items: tuple[Item, ...]
    evaluators: tuple[Evaluator, ...]
    display: Display
    server: ServerSpec | None
    capabilities: Mapping[str, Capability]
    contracts: tuple[str, ...]
    aliases: Aliases = field(default_factory=Aliases)
    agents: Mapping[str, Agent] = field(default_factory=dict)
    reflection: tuple[ReflectionQuestion, ...] = ()
