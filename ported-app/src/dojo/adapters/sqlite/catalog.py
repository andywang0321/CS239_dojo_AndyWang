"""Write one curriculum's catalog rows. Nothing here deletes a row."""

import sqlite3
from dataclasses import asdict

from dojo.adapters.sqlite import sql
from dojo.adapters.sqlite.rows import encode_json
from dojo.domain.catalog import Curriculum
from dojo.domain.ids import CurriculumId


def mark_absent(conn: sqlite3.Connection, curriculum_id: CurriculumId) -> None:
    for statement in (
        sql.MARK_TOPICS_ABSENT,
        sql.MARK_ITEMS_ABSENT,
        sql.MARK_EVALUATORS_ABSENT,
    ):
        conn.execute(statement, (curriculum_id,))


def save(conn: sqlite3.Connection, curriculum: Curriculum, installed_at: str) -> None:
    server_json = None if curriculum.server is None else encode_json(asdict(curriculum.server))
    capabilities_json = encode_json(
        {name: asdict(capability) for name, capability in curriculum.capabilities.items()}
    )
    agents_json = encode_json(
        {
            agent_id: {
                "url": agent.url,
                **({"command": list(agent.command)} if agent.command is not None else {}),
            }
            for agent_id, agent in curriculum.agents.items()
        }
    )
    reflection_json = encode_json(
        [{"id": question.id, "prompt": question.prompt} for question in curriculum.reflection]
    )
    conn.execute(
        sql.UPSERT_CURRICULUM,
        (
            curriculum.id,
            curriculum.title,
            curriculum.version,
            curriculum.source,
            curriculum.license,
            str(curriculum.root),
            curriculum.manifest_hash,
            installed_at,
            encode_json(asdict(curriculum.display)),
            server_json,
            capabilities_json,
            agents_json,
            reflection_json,
            encode_json(list(curriculum.contracts)),
            encode_json(
                {
                    "topics": dict(curriculum.aliases.topics),
                    "items": dict(curriculum.aliases.items),
                }
            ),
        ),
    )
    for topic in curriculum.topics:
        conn.execute(
            sql.UPSERT_TOPIC,
            (
                curriculum.id,
                topic.id,
                topic.title,
                topic.summary,
                encode_json(list(topic.prereqs)),
                topic.position,
            ),
        )
    for item in curriculum.items:
        conn.execute(
            sql.UPSERT_ITEM,
            (
                curriculum.id,
                item.id,
                item.topic,
                item.title,
                item.difficulty,
                item.external_id,
                item.position,
                int(item.retired),
                str(item.statement),
                str(item.workspace),
                None if item.check is None else encode_json(list(item.check)),
                encode_json(list(item.evaluators)),
                encode_json(list(item.claims)),
            ),
        )
    for position, evaluator in enumerate(curriculum.evaluators):
        conn.execute(
            sql.UPSERT_EVALUATOR,
            (
                curriculum.id,
                evaluator.id,
                evaluator.tool,
                str(evaluator.assurance),
                int(evaluator.required),
                evaluator.timeout_seconds,
                position,
            ),
        )
