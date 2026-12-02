"""Read one curriculum back out of the normalized catalog."""

import sqlite3
from collections.abc import Mapping
from pathlib import Path

from dojo.adapters.sqlite import sql
from dojo.adapters.sqlite.rows import decode_json
from dojo.domain.catalog import (
    Agent,
    Aliases,
    Capability,
    Curriculum,
    Display,
    Evaluator,
    Item,
    ReflectionQuestion,
    ServerSpec,
    Topic,
)
from dojo.domain.ids import Assurance, CurriculumId


def load(conn: sqlite3.Connection, curriculum_id: CurriculumId) -> Curriculum | None:
    row = conn.execute(sql.SELECT_CURRICULUM, (curriculum_id,)).fetchone()
    if row is None:
        return None
    return Curriculum(
        id=row["curriculum_id"],
        title=row["title"],
        version=row["version"],
        source=row["source"],
        license=row["license"],
        root=Path(row["root"]),
        manifest_hash=row["manifest_hash"],
        topics=_topics(conn, curriculum_id),
        items=_items(conn, curriculum_id),
        evaluators=_evaluators(conn, curriculum_id),
        display=_display(row["display_json"]),
        server=_server(row["server_json"]),
        capabilities=_capabilities(row["capabilities_json"]),
        contracts=tuple(decode_json(row["contracts_json"])),
        aliases=_aliases(row["aliases_json"]),
        agents=_agents(row["agents_json"]),
        reflection=_reflection(row["reflection_json"]),
    )


def _topics(conn: sqlite3.Connection, curriculum_id: CurriculumId) -> tuple[Topic, ...]:
    return tuple(
        Topic(
            id=row["topic_id"],
            title=row["title"],
            summary=row["summary"],
            prereqs=tuple(decode_json(row["prereqs_json"])),
            position=row["position"],
        )
        for row in conn.execute(sql.SELECT_TOPICS, (curriculum_id,))
    )


def _items(conn: sqlite3.Connection, curriculum_id: CurriculumId) -> tuple[Item, ...]:
    return tuple(
        Item(
            id=row["item_id"],
            topic=row["topic_id"],
            title=row["title"],
            difficulty=row["difficulty"],
            position=row["position"],
            external_id=row["external_id"],
            retired=bool(row["retired"]),
            statement=Path(row["statement"]),
            workspace=Path(row["workspace"]),
            check=None if row["check_json"] is None else tuple(decode_json(row["check_json"])),
            evaluators=tuple(decode_json(row["evaluators_json"])),
            claims=tuple(decode_json(row["claims_json"])),
        )
        for row in conn.execute(sql.SELECT_ITEMS, (curriculum_id,))
    )


def _evaluators(conn: sqlite3.Connection, curriculum_id: CurriculumId) -> tuple[Evaluator, ...]:
    return tuple(
        Evaluator(
            id=row["evaluator_id"],
            tool=row["tool"],
            assurance=Assurance(row["assurance"]),
            required=bool(row["required"]),
            timeout_seconds=row["timeout_seconds"],
        )
        for row in conn.execute(sql.SELECT_EVALUATORS, (curriculum_id,))
    )


def _display(value: str) -> Display:
    data = decode_json(value)
    return Display(
        topic=data["topic"],
        item=data["item"],
        outline=data["outline"],
        difficulty=tuple(data["difficulty"]),
    )


def _server(value: str | None) -> ServerSpec | None:
    if value is None:
        return None
    data = decode_json(value)
    return ServerSpec(command=tuple(data["command"]), transport=data["transport"])


def _capabilities(value: str) -> Mapping[str, Capability]:
    data = decode_json(value)
    return {name: Capability(**spec) for name, spec in data.items()}


def _aliases(value: str) -> Aliases:
    data = decode_json(value)
    return Aliases(topics=dict(data["topics"]), items=dict(data["items"]))


def _reflection(value: str) -> tuple[ReflectionQuestion, ...]:
    return tuple(
        ReflectionQuestion(id=item["id"], prompt=item["prompt"]) for item in decode_json(value)
    )


def _agents(value: str) -> Mapping[str, Agent]:
    data = decode_json(value)
    return {
        agent_id: Agent(
            id=agent_id,
            url=spec["url"],
            command=None if spec.get("command") is None else tuple(spec["command"]),
        )
        for agent_id, spec in data.items()
    }
