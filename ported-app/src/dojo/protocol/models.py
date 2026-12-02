"""The shape of ``curriculum.toml``. Pydantic checks types, allowed keys and simple
constraints; cross-field rules live in ``validate.py``."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

from dojo.domain.ids import Assurance

CURRICULUM_ID_PATTERN = r"^[a-z][a-z0-9-]*$"
TOPIC_ID_PATTERN = r"^[a-z][a-z0-9_]*$"
ITEM_ID_PATTERN = r"^[a-z][a-z0-9_-]*$"
EVALUATOR_ID_PATTERN = r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$"

type NonEmptyStr = Annotated[str, StringConstraints(min_length=1)]
type CurriculumId = Annotated[str, StringConstraints(pattern=CURRICULUM_ID_PATTERN)]
type TopicId = Annotated[str, StringConstraints(pattern=TOPIC_ID_PATTERN)]
type ItemId = Annotated[str, StringConstraints(pattern=ITEM_ID_PATTERN)]
type EvaluatorId = Annotated[str, StringConstraints(pattern=EVALUATOR_ID_PATTERN)]
type Argv = Annotated[tuple[NonEmptyStr, ...], Field(min_length=1)]
type Timeout = Annotated[float, Field(gt=0)]


class ManifestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class DojoSection(ManifestModel):
    format: Annotated[int, Field(strict=True)]
    engine: NonEmptyStr
    id: CurriculumId
    title: NonEmptyStr
    version: NonEmptyStr
    source: NonEmptyStr
    license: NonEmptyStr
    contracts: tuple[NonEmptyStr, ...] = ()


class DisplaySection(ManifestModel):
    topic: NonEmptyStr
    item: NonEmptyStr
    outline: NonEmptyStr
    difficulty: tuple[NonEmptyStr, ...] = ()


class ServerSection(ManifestModel):
    command: Argv
    transport: Literal["stdio"] = "stdio"


class TopicSection(ManifestModel):
    id: TopicId
    title: NonEmptyStr
    summary: str = ""
    prereqs: tuple[TopicId, ...] = ()


class ItemSection(ManifestModel):
    id: ItemId
    topic: TopicId
    title: NonEmptyStr
    statement: NonEmptyStr
    workspace: NonEmptyStr
    difficulty: NonEmptyStr | None = None
    external_id: NonEmptyStr | None = None
    retired: StrictBool = False
    check: Argv | None = None
    evaluators: tuple[EvaluatorId, ...] = ()
    claims: tuple[NonEmptyStr, ...] = ()


class EvaluatorSection(ManifestModel):
    id: EvaluatorId
    tool: NonEmptyStr
    assurance: Assurance
    required: StrictBool = False
    timeout: Timeout


class CapabilitySection(ManifestModel):
    impl: Literal["llm", "mcp", "a2a", "default"]
    prompt: NonEmptyStr | None = None
    model: NonEmptyStr | None = None
    hint_policy: NonEmptyStr | None = None
    agent: NonEmptyStr | None = None
    skill: NonEmptyStr | None = None
    tool: NonEmptyStr | None = None


class AliasesSection(ManifestModel):
    topics: dict[str, str] = Field(default_factory=dict)
    items: dict[str, str] = Field(default_factory=dict)


class AgentSection(ManifestModel):
    url: NonEmptyStr
    command: Argv | None = None


class ReflectionSection(ManifestModel):
    id: NonEmptyStr
    prompt: NonEmptyStr


class Manifest(ManifestModel):
    dojo: DojoSection
    display: DisplaySection
    server: ServerSection | None = None
    topic: tuple[TopicSection, ...] = ()
    item: tuple[ItemSection, ...] = ()
    evaluator: tuple[EvaluatorSection, ...] = ()
    agents: dict[str, AgentSection] = Field(default_factory=dict)
    reflection: tuple[ReflectionSection, ...] = ()
    capabilities: dict[str, CapabilitySection] = Field(default_factory=dict)
    aliases: AliasesSection = Field(default_factory=AliasesSection)
