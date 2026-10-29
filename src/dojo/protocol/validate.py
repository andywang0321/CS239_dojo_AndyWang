"""Semantic rules from ``docs/curriculum-reference.md`` section 4.

The shape checks live in ``models.py``; this module and ``validate_items.py`` collect every
problem a valid shape can still have. They never stop at the first one.
"""

import re
from pathlib import Path

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

import dojo
from dojo.protocol.errors import ManifestError, Report
from dojo.protocol.models import (
    ITEM_ID_PATTERN,
    TOPIC_ID_PATTERN,
    AliasesSection,
    DojoSection,
    EvaluatorSection,
    Manifest,
    TopicSection,
)
from dojo.protocol.validate_items import validate_content

SUPPORTED_CONTRACTS = frozenset(
    {
        "assessment.v1",
        "assist.v1",
        "discuss.v1",
        "instruct.v1",
        "review.v1",
        "audit.v1",
        "variant.v1",
        "grade.v1",
    }
)


def validate_manifest(manifest: Manifest, root: Path, source: Path) -> list[ManifestError]:
    report = Report(source)
    if not manifest.topic:
        report.add("topic", "the manifest must declare at least one topic")
    if not manifest.item:
        report.add("item", "the manifest must declare at least one item")
    _validate_dojo(manifest.dojo, report)
    _validate_topics(manifest.topic, report)
    _validate_evaluators(manifest.evaluator, report)
    _validate_aliases(manifest.aliases, report)
    validate_content(manifest, root, report)
    return report.errors


def _validate_dojo(dojo: DojoSection, report: Report) -> None:
    if dojo.format != 1:
        report.add("dojo.format", f"unsupported manifest format {dojo.format}; only 1 is accepted")
    _validate_engine(dojo.engine, report)
    try:
        Version(dojo.version)
    except InvalidVersion:
        report.add("dojo.version", f"{dojo.version!r} is not a valid version")
    for index, contract in enumerate(dojo.contracts):
        if contract not in SUPPORTED_CONTRACTS:
            known = ", ".join(sorted(SUPPORTED_CONTRACTS))
            report.add(
                f"dojo.contracts[{index}]",
                f"unknown contract {contract!r}; expected one of {known}",
            )


def _validate_engine(engine: str, report: Report) -> None:
    try:
        specifier = SpecifierSet(engine)
    except InvalidSpecifier as exc:
        report.add("dojo.engine", f"invalid engine specifier: {exc}")
        return
    if not specifier.contains(Version(dojo.__version__)):
        report.add(
            "dojo.engine",
            f"engine {engine!r} does not include the running dojo {dojo.__version__}",
        )


def _validate_topics(topics: tuple[TopicSection, ...], report: Report) -> None:
    first_seen: dict[str, int] = {}
    all_ids = {topic.id for topic in topics}
    earlier: set[str] = set()
    for index, topic in enumerate(topics):
        if topic.id in first_seen:
            first = first_seen[topic.id]
            report.add(
                f"topic[{index}].id",
                f"duplicate topic id {topic.id!r} (first declared at topic[{first}])",
            )
        else:
            first_seen[topic.id] = index
        seen_prereqs: set[str] = set()
        for position, prereq in enumerate(topic.prereqs):
            locator = f"topic[{index}].prereqs[{position}]"
            if prereq in seen_prereqs:
                report.add(locator, f"duplicate prerequisite {prereq!r}")
            elif prereq == topic.id:
                report.add(locator, "a topic may not require itself")
            elif prereq in earlier:
                pass
            elif prereq in all_ids:
                report.add(
                    locator,
                    f"forward prerequisite {prereq!r}; prerequisites must name earlier topics",
                )
            else:
                report.add(locator, f"unknown prerequisite {prereq!r}")
            seen_prereqs.add(prereq)
        earlier.add(topic.id)


def _validate_evaluators(evaluators: tuple[EvaluatorSection, ...], report: Report) -> None:
    first_seen: dict[str, int] = {}
    for index, evaluator in enumerate(evaluators):
        if evaluator.id in first_seen:
            report.add(
                f"evaluator[{index}].id",
                f"duplicate evaluator id {evaluator.id!r} "
                f"(first declared at evaluator[{first_seen[evaluator.id]}])",
            )
        else:
            first_seen[evaluator.id] = index


def _validate_aliases(aliases: AliasesSection, report: Report) -> None:
    _validate_alias_map(aliases.topics, TOPIC_ID_PATTERN, "topic", report)
    _validate_alias_map(aliases.items, ITEM_ID_PATTERN, "item", report)


def _validate_alias_map(mapping: dict[str, str], pattern: str, noun: str, report: Report) -> None:
    section = "topics" if noun == "topic" else "items"
    for old, new in mapping.items():
        locator = f"aliases.{section}.{old}"
        if re.fullmatch(pattern, old) is None:
            report.add(locator, f"invalid {noun} id {old!r}")
        if re.fullmatch(pattern, new) is None:
            report.add(locator, f"maps to invalid {noun} id {new!r}")
