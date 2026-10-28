"""Item, path and capability rules: the content half of manifest validation."""

from pathlib import Path
from urllib.parse import urlparse

from dojo.protocol.errors import Report
from dojo.protocol.models import (
    AgentSection,
    CapabilitySection,
    ItemSection,
    Manifest,
    ServerSection,
)
from dojo.protocol.paths import PathProblem, resolve_inside


def validate_content(manifest: Manifest, root: Path, report: Report) -> None:
    topic_ids = {topic.id for topic in manifest.topic}
    evaluator_ids = {evaluator.id for evaluator in manifest.evaluator}
    seen_items: dict[str, int] = {}
    seen_external: dict[str, int] = {}
    for index, item in enumerate(manifest.item):
        locator = f"item[{index}]"
        if item.id in seen_items:
            report.add(
                f"{locator}.id",
                f"duplicate item id {item.id!r} (first declared at item[{seen_items[item.id]}])",
            )
        else:
            seen_items[item.id] = index
        if item.topic not in topic_ids:
            report.add(f"{locator}.topic", f"unknown topic {item.topic!r}")
        if item.external_id is not None:
            if item.external_id in seen_external:
                report.add(
                    f"{locator}.external_id",
                    f"duplicate external_id {item.external_id!r} "
                    f"(first declared at item[{seen_external[item.external_id]}])",
                )
            else:
                seen_external[item.external_id] = index
        if (
            item.difficulty is not None
            and manifest.display.difficulty
            and item.difficulty not in manifest.display.difficulty
        ):
            allowed = ", ".join(manifest.display.difficulty)
            report.add(
                f"{locator}.difficulty",
                f"difficulty {item.difficulty!r} is not one of: {allowed}",
            )
        _check_path(report, root, item.statement, f"{locator}.statement", is_file=True)
        _check_path(report, root, item.workspace, f"{locator}.workspace", is_file=False)
        _validate_item_evaluators(item, index, manifest.server, evaluator_ids, report)
    _validate_agents(manifest.agents, report)
    _validate_capabilities(manifest.capabilities, manifest.agents, root, report)


def _check_path(report: Report, root: Path, declared: str, locator: str, *, is_file: bool) -> None:
    try:
        path = resolve_inside(root, declared)
    except PathProblem as exc:
        report.add(locator, str(exc))
        return
    if not path.exists():
        report.add(locator, f"{declared!r} does not exist")
    elif is_file and not path.is_file():
        report.add(locator, f"{declared!r} is not a file")


def _validate_item_evaluators(
    item: ItemSection,
    index: int,
    server: ServerSection | None,
    evaluator_ids: set[str],
    report: Report,
) -> None:
    if not item.evaluators:
        return
    if server is None:
        report.add(
            f"item[{index}].evaluators",
            "item declares evaluators but the manifest has no [server]",
        )
    if item.check is None:
        report.add(f"item[{index}].check", "item declares evaluators but has no check command")
    for position, reference in enumerate(item.evaluators):
        if reference not in evaluator_ids:
            report.add(f"item[{index}].evaluators[{position}]", f"unknown evaluator {reference!r}")


def _validate_agents(agents: dict[str, AgentSection], report: Report) -> None:
    for agent_id, agent in agents.items():
        locator = f"agents.{agent_id}"
        parsed = urlparse(agent.url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            report.add(f"{locator}.url", "must be an http(s) URL")


def _validate_capabilities(
    capabilities: dict[str, CapabilitySection],
    agents: dict[str, AgentSection],
    root: Path,
    report: Report,
) -> None:
    for name, capability in capabilities.items():
        locator = f"capabilities.{name}"
        if capability.hint_policy is not None:
            _check_path(
                report,
                root,
                capability.hint_policy,
                f"{locator}.hint_policy",
                is_file=True,
            )
        match capability.impl:
            case "llm":
                if capability.prompt is None:
                    report.add(f"{locator}.prompt", "llm capability requires a prompt")
                else:
                    _check_path(report, root, capability.prompt, f"{locator}.prompt", is_file=True)
            case "mcp":
                if capability.tool is None:
                    report.add(f"{locator}.tool", "mcp capability requires a tool")
            case "a2a":
                if capability.agent is None:
                    report.add(f"{locator}.agent", "a2a capability requires an agent")
                elif capability.agent not in agents:
                    message = (
                        f"unknown agent {capability.agent!r}; "
                        f"declare it in [agents.{capability.agent}]"
                    )
                    report.add(f"{locator}.agent", message)
                if capability.skill is None:
                    report.add(f"{locator}.skill", "a2a capability requires a skill")
            case "default":
                pass
