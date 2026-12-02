"""Map a validated manifest into the domain catalog. No rule lives here: the loader
validates first, then calls ``build_curriculum``."""

from pathlib import Path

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
from dojo.protocol.models import ItemSection, Manifest
from dojo.protocol.paths import resolve_inside


def build_curriculum(manifest: Manifest, root: Path, manifest_hash: str) -> Curriculum:
    positions: dict[str, int] = {}
    return Curriculum(
        id=manifest.dojo.id,
        title=manifest.dojo.title,
        version=manifest.dojo.version,
        source=manifest.dojo.source,
        license=manifest.dojo.license,
        root=root,
        manifest_hash=manifest_hash,
        topics=tuple(
            Topic(
                id=topic.id,
                title=topic.title,
                summary=topic.summary,
                prereqs=topic.prereqs,
                position=index,
            )
            for index, topic in enumerate(manifest.topic)
        ),
        items=tuple(_item(item, positions, root) for item in manifest.item),
        evaluators=tuple(
            Evaluator(
                id=evaluator.id,
                tool=evaluator.tool,
                assurance=evaluator.assurance,
                required=evaluator.required,
                timeout_seconds=float(evaluator.timeout),
            )
            for evaluator in manifest.evaluator
        ),
        display=Display(
            topic=manifest.display.topic,
            item=manifest.display.item,
            outline=manifest.display.outline,
            difficulty=manifest.display.difficulty,
        ),
        server=ServerSpec(command=manifest.server.command, transport=manifest.server.transport)
        if manifest.server is not None
        else None,
        capabilities={
            name: Capability(
                impl=capability.impl,
                prompt=capability.prompt,
                model=capability.model,
                hint_policy=capability.hint_policy,
                agent=capability.agent,
                skill=capability.skill,
                tool=capability.tool,
            )
            for name, capability in manifest.capabilities.items()
        },
        contracts=manifest.dojo.contracts,
        aliases=Aliases(topics=dict(manifest.aliases.topics), items=dict(manifest.aliases.items)),
        agents={
            agent_id: Agent(id=agent_id, url=section.url, command=section.command)
            for agent_id, section in manifest.agents.items()
        },
        reflection=tuple(
            ReflectionQuestion(id=section.id, prompt=section.prompt)
            for section in manifest.reflection
        ),
    )


def _item(section: ItemSection, positions: dict[str, int], root: Path) -> Item:
    position = positions.get(section.topic, 0)
    positions[section.topic] = position + 1
    return Item(
        id=section.id,
        topic=section.topic,
        title=section.title,
        difficulty=section.difficulty,
        position=position,
        external_id=section.external_id,
        retired=section.retired,
        statement=resolve_inside(root, section.statement),
        workspace=resolve_inside(root, section.workspace),
        check=section.check,
        evaluators=section.evaluators,
        claims=section.claims,
    )
