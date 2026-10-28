"""Tests for the static curriculum manifest loader."""

import hashlib
import os
import shutil
import tomllib
from pathlib import Path

import pytest

from dojo.domain.catalog import Agent, Curriculum
from dojo.domain.hints import parse_policy
from dojo.domain.ids import Assurance
from dojo.protocol.errors import ManifestError, ManifestErrors
from dojo.protocol.manifest import load_manifest

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = REPO_ROOT / "curriculum-kit" / "example"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

BASE = """
[dojo]
format = 1
engine = ">=0.1,<1"
id = "fixture"
title = "Fixture"
version = "0.1.0"
source = "https://example.invalid/fixture"
license = "CC0-1.0"
contracts = []

[display]
topic = "Module"
item = "Exercise"
outline = "Path"
difficulty = ["intro", "core"]

[[topic]]
id = "basics"
title = "Basics"
summary = "Start here."
prereqs = []

[[item]]
id = "hello"
topic = "basics"
title = "Hello"
difficulty = "intro"
statement = "content/hello/statement.md"
workspace = "content/hello/workspace"
check = ["python", "check.py"]
"""

SERVER = """
[server]
command = ["python", "-m", "server"]
transport = "stdio"
"""

EVALUATOR = """
[[evaluator]]
id = "visible"
tool = "assess.visible"
assurance = "machine"
required = true
timeout = 30
"""

HINTS = """
reset_markers = ["stuck"]

[[level]]
name = "articulate"
may = "Ask what they tried."

[[level]]
name = "concept"
may = "Name one invariant."
"""

ADVANCED_TOPIC = """
[[topic]]
id = "advanced"
title = "Advanced"
summary = "Later."
prereqs = ["basics"]
"""

FULL = """
[dojo]
format = 1
engine = ">=0.1,<1"
id = "full"
title = "Full fixture"
version = "1.2.3"
source = "https://example.invalid/full"
license = "private"
contracts = [
    "assessment.v1",
    "assist.v1",
    "discuss.v1",
    "instruct.v1",
    "review.v1",
    "audit.v1",
    "variant.v1",
    "grade.v1",
]

[display]
topic = "Pattern"
item = "Problem"
outline = "Roadmap"
difficulty = ["intro", "core"]

[server]
command = ["no-such-binary-dojo-test"]
transport = "stdio"

[[evaluator]]
id = "visible"
tool = "assess.visible"
assurance = "machine"
required = true
timeout = 30

[[topic]]
id = "basics"
title = "Basics"
summary = "Start here."
prereqs = []

[[topic]]
id = "more"
title = "More"
summary = "Continue."
prereqs = ["basics"]

[[item]]
id = "hello"
topic = "basics"
title = "Hello"
difficulty = "intro"
statement = "content/hello/statement.md"
workspace = "content/hello/workspace"
check = ["python", "check.py"]
evaluators = ["visible"]
claims = ["time"]
external_id = "EXT-1"
retired = true

[[item]]
id = "world"
topic = "more"
title = "World"
statement = "content/world/statement.md"
workspace = "content/world/workspace"
check = ["python", "check.py"]

[agents.reviewer]
url = "http://127.0.0.1:8765/"

[capabilities.assist]
impl = "llm"
prompt = "prompts/tutor.md"
model = "standard"
hint_policy = "policies/hints.toml"

[capabilities.variant]
impl = "mcp"
tool = "variant.make"

[capabilities.review]
impl = "a2a"
agent = "reviewer"
skill = "review"

[capabilities.grade]
impl = "default"

[aliases.topics]
legacy = "basics"

[aliases.items]
old_hello = "hello"
"""


def _make(
    tmp_path: Path,
    manifest: str = BASE,
    *,
    content_items: tuple[str, ...] = ("hello",),
    files: dict[str, str] | None = None,
) -> Path:
    root = tmp_path / "curriculum"
    root.mkdir()
    for item_id in content_items:
        item_root = root / "content" / item_id
        item_root.mkdir(parents=True)
        (item_root / "statement.md").write_text(f"# {item_id}\n", encoding="utf-8")
        workspace = item_root / "workspace"
        workspace.mkdir()
        (workspace / "solution.py").write_text("", encoding="utf-8")
    for relative, text in (files or {}).items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    (root / "curriculum.toml").write_text(manifest, encoding="utf-8")
    return root


def _second_item(*, item_id: str = "second", external_id: str | None = None) -> str:
    external = f'external_id = "{external_id}"\n' if external_id is not None else ""
    return f'''
[[item]]
id = "{item_id}"
topic = "basics"
title = "Second"
statement = "content/{item_id}/statement.md"
workspace = "content/{item_id}/workspace"
check = ["python", "check.py"]
{external}'''


def _item_using(evaluator: str, *, check: bool = True) -> str:
    retained = 'check = ["python", "check.py"]\n' if check else ""
    return BASE.replace(
        'check = ["python", "check.py"]\n',
        f'{retained}evaluators = ["{evaluator}"]\n',
    )


def _load_errors(root: Path) -> ManifestErrors:
    with pytest.raises(ManifestErrors) as caught:
        load_manifest(root)
    return caught.value


def _error_at(errors: ManifestErrors, locator: str) -> ManifestError:
    suffix = f":{locator}"
    for error in errors.errors:
        if error.path.endswith(suffix):
            return error
    raise AssertionError(f"no error at {locator}; got:\n{errors}")


def _invalid(root: Path, locator: str, *fragments: str) -> ManifestError:
    errors = _load_errors(root)
    error = _error_at(errors, locator)
    for fragment in fragments:
        assert fragment in error.message
    return error


def _locators(errors: ManifestErrors) -> set[str]:
    return {error.path.rsplit(":", 1)[-1] for error in errors.errors}


def test_example_curriculum_loads(tmp_path: Path) -> None:
    root = tmp_path / "example"
    shutil.copytree(EXAMPLE, root)

    curriculum = load_manifest(root)

    assert curriculum.id == "example"
    assert curriculum.title == "dojo example"
    assert curriculum.version == "0.1.0"
    assert curriculum.root == root.resolve()
    assert (
        curriculum.manifest_hash
        == hashlib.sha256((root / "curriculum.toml").read_bytes()).hexdigest()
    )
    assert curriculum.contracts == ("assessment.v1",)
    assert curriculum.server is not None
    assert curriculum.server.command == (
        "uv",
        "run",
        "--project",
        ".",
        "python",
        "server.py",
    )
    assert curriculum.server.transport == "stdio"
    assert len(curriculum.evaluators) == 1
    evaluator = curriculum.evaluators[0]
    assert evaluator.id == "tests"
    assert evaluator.tool == "tests.run"
    assert evaluator.assurance is Assurance.MACHINE
    assert evaluator.required is True
    assert evaluator.timeout_seconds == 30.0
    assert set(curriculum.capabilities) == {"assist", "instruct", "review", "audit"}
    assert curriculum.capabilities["assist"].impl == "llm"
    assert curriculum.capabilities["assist"].prompt == "prompts/tutor.md"
    assert curriculum.capabilities["assist"].model == "tutor"
    assert curriculum.capabilities["assist"].hint_policy == "policies/hints.toml"
    assert curriculum.capabilities["instruct"].prompt == "prompts/teacher.md"
    assert curriculum.capabilities["instruct"].model == "teacher"
    assert curriculum.capabilities["review"].impl == "a2a"
    assert curriculum.capabilities["review"].agent == "reviewer"
    assert curriculum.capabilities["review"].skill == "review"
    assert curriculum.capabilities["review"].prompt is None
    assert curriculum.capabilities["audit"].prompt == "prompts/leak.md"
    assert curriculum.capabilities["audit"].model == "auditor"
    assert dict(curriculum.aliases.topics) == {}
    assert dict(curriculum.aliases.items) == {}
    assert curriculum.display.topic == "Module"
    assert curriculum.display.item == "Exercise"
    assert curriculum.display.outline == "Path"
    assert curriculum.display.difficulty == ("intro", "core")
    assert curriculum.agents == {"reviewer": Agent(id="reviewer", url="http://127.0.0.1:8765/")}

    assert len(curriculum.topics) == 2
    assert [topic.id for topic in curriculum.topics] == ["basics", "collections"]
    assert [topic.position for topic in curriculum.topics] == [0, 1]
    assert curriculum.topics[1].prereqs == ("basics",)

    assert len(curriculum.items) == 3
    assert [item.id for item in curriculum.items] == ["shout", "sum_evens", "dedupe"]
    assert [item.topic for item in curriculum.items] == [
        "basics",
        "basics",
        "collections",
    ]
    assert [item.position for item in curriculum.items] == [0, 1, 0]
    assert curriculum.items[0].check == ("python", "check.py")
    assert curriculum.items[0].statement == (root / "content" / "shout" / "statement.md").resolve()
    assert curriculum.items[0].workspace == (root / "content" / "shout" / "workspace").resolve()
    assert curriculum.items[0].retired is False
    assert curriculum.items[0].external_id is None
    assert [item.evaluators for item in curriculum.items] == [
        ("tests",),
        ("tests",),
        ("tests",),
    ]
    assert curriculum.items[0].claims == ()


def test_the_example_agent_assets_load_and_parse() -> None:
    curriculum = load_manifest(EXAMPLE)

    for name in ("assist", "instruct", "audit"):
        capability = curriculum.capabilities[name]
        assert capability.impl == "llm"
        assert capability.prompt is not None
        prompt = curriculum.root / capability.prompt
        assert prompt.is_file()
        _assert_prompt_text(prompt)

    review = curriculum.capabilities["review"]
    assert review.impl == "a2a"
    assert (review.agent, review.skill) == ("reviewer", "review")
    assert review.prompt is None
    fallback = curriculum.root / "prompts" / "reviewer.md"
    assert fallback.is_file()
    _assert_prompt_text(fallback)

    assist = curriculum.capabilities["assist"]
    assert assist.hint_policy is not None
    policy_path = curriculum.root / assist.hint_policy
    assert policy_path.is_file()
    policy = parse_policy(tomllib.loads(policy_path.read_text(encoding="utf-8")))

    assert [level.name for level in policy.levels] == [
        "articulate",
        "clarify",
        "concept",
        "strategy",
        "pseudocode",
    ]
    assert policy.reset_markers


def _assert_prompt_text(prompt: Path) -> None:
    text = prompt.read_text(encoding="utf-8")
    assert text.strip()
    assert "ß" not in text
    assert "def shout" not in text


def test_full_manifest_maps_every_domain_field(tmp_path: Path) -> None:
    root = _make(
        tmp_path,
        FULL,
        content_items=("hello", "world"),
        files={
            "prompts/tutor.md": "A tutor prompt.\n",
            "policies/hints.toml": HINTS,
        },
    )

    curriculum = load_manifest(root)

    assert curriculum.source == "https://example.invalid/full"
    assert curriculum.license == "private"
    assert curriculum.display.topic == "Pattern"
    assert curriculum.display.difficulty == ("intro", "core")
    assert [topic.id for topic in curriculum.topics] == ["basics", "more"]
    assert curriculum.topics[1].prereqs == ("basics",)
    assert curriculum.items[0].retired is True
    assert curriculum.items[0].external_id == "EXT-1"
    assert curriculum.items[0].claims == ("time",)
    assert curriculum.items[0].evaluators == ("visible",)
    assert curriculum.items[1].external_id is None
    assert curriculum.items[1].position == 0
    assert curriculum.server is not None
    assert curriculum.server.command == ("no-such-binary-dojo-test",)
    assert curriculum.server.transport == "stdio"
    assert len(curriculum.evaluators) == 1
    evaluator = curriculum.evaluators[0]
    assert evaluator.id == "visible"
    assert evaluator.tool == "assess.visible"
    assert evaluator.assurance is Assurance.MACHINE
    assert evaluator.required is True
    assert evaluator.timeout_seconds == 30.0
    assert curriculum.capabilities["assist"].impl == "llm"
    assert curriculum.capabilities["assist"].prompt == "prompts/tutor.md"
    assert curriculum.capabilities["assist"].model == "standard"
    assert curriculum.capabilities["variant"].tool == "variant.make"
    assert curriculum.capabilities["review"].agent == "reviewer"
    assert curriculum.capabilities["review"].skill == "review"
    assert curriculum.capabilities["grade"].impl == "default"
    assert curriculum.agents == {"reviewer": Agent(id="reviewer", url="http://127.0.0.1:8765/")}
    assert curriculum.contracts == (
        "assessment.v1",
        "assist.v1",
        "discuss.v1",
        "instruct.v1",
        "review.v1",
        "audit.v1",
        "variant.v1",
        "grade.v1",
    )
    assert dict(curriculum.aliases.topics) == {"legacy": "basics"}
    assert dict(curriculum.aliases.items) == {"old_hello": "hello"}


def test_manifest_errors_render_one_problem_per_line() -> None:
    errors = ManifestErrors(
        [
            ManifestError("curriculum.toml:dojo.id", "bad id"),
            ManifestError("curriculum.toml:item[0]", "bad item"),
        ]
    )

    assert str(errors) == "curriculum.toml:dojo.id: bad id\ncurriculum.toml:item[0]: bad item"
    assert errors.errors == [
        ManifestError("curriculum.toml:dojo.id", "bad id"),
        ManifestError("curriculum.toml:item[0]", "bad item"),
    ]


def test_missing_manifest_is_a_collected_error(tmp_path: Path) -> None:
    root = tmp_path / "empty"
    root.mkdir()

    errors = _load_errors(root)

    assert len(errors.errors) == 1
    assert errors.errors[0].path == str((root / "curriculum.toml").resolve())
    assert "cannot read manifest" in errors.errors[0].message


def test_malformed_toml_is_a_collected_error(tmp_path: Path) -> None:
    errors = _load_errors(_make(tmp_path, BASE + "\n[broken\n"))

    assert len(errors.errors) == 1
    assert errors.errors[0].path.endswith("curriculum.toml")
    assert "invalid TOML" in errors.errors[0].message


def test_missing_sections_are_collected(tmp_path: Path) -> None:
    errors = _load_errors(_make(tmp_path, "", content_items=()))

    assert _error_at(errors, "dojo").message == "missing required key"
    assert _error_at(errors, "display").message == "missing required key"


def test_empty_topic_list_is_rejected(tmp_path: Path) -> None:
    manifest = BASE[: BASE.index("[[topic]]")] + BASE[BASE.index("[[item]]") :]

    errors = _load_errors(_make(tmp_path, manifest))

    assert _error_at(errors, "topic").message == "the manifest must declare at least one topic"
    assert _error_at(errors, "item[0].topic").message.startswith("unknown topic")


def test_empty_item_list_is_rejected(tmp_path: Path) -> None:
    manifest = BASE[: BASE.index("[[item]]")]

    errors = _load_errors(_make(tmp_path, manifest))

    assert _error_at(errors, "item").message == "the manifest must declare at least one item"


def test_empty_topic_and_item_lists_report_both_errors(tmp_path: Path) -> None:
    manifest = BASE[: BASE.index("[[topic]]")]

    errors = _load_errors(_make(tmp_path, manifest, content_items=()))

    assert _error_at(errors, "topic").message == "the manifest must declare at least one topic"
    assert _error_at(errors, "item").message == "the manifest must declare at least one item"


def test_a_topic_with_only_retired_items_is_allowed(tmp_path: Path) -> None:
    manifest = BASE.replace(
        'check = ["python", "check.py"]',
        'check = ["python", "check.py"]\nretired = true',
    )

    curriculum = load_manifest(_make(tmp_path, manifest))

    assert curriculum.items[0].retired is True


@pytest.mark.parametrize(
    ("manifest", "locator"),
    [
        (BASE.replace("[dojo]\n", '[dojo]\nbogus = "x"\n', 1), "dojo.bogus"),
        (BASE.replace("[display]\n", '[display]\ncolour = "red"\n', 1), "display.colour"),
        (BASE.replace("[[item]]\n", "[[item]]\nfavourite = 1\n", 1), "item[0].favourite"),
        (BASE + "\n[extra]\nvalue = 1\n", "extra"),
        (
            BASE + '\n[capabilities.assist]\nimpl = "default"\ncolour = "red"\n',
            "capabilities.assist.colour",
        ),
        (BASE + "\n[aliases]\ntopic = {}\n", "aliases.topic"),
    ],
    ids=[
        "dojo",
        "display",
        "item",
        "top-level",
        "capability",
        "aliases",
    ],
)
def test_unknown_keys_are_rejected(tmp_path: Path, manifest: str, locator: str) -> None:
    error = _invalid(_make(tmp_path, manifest), locator, "unknown key")

    assert "curriculum.toml" in error.path


def test_errors_include_the_manifest_path_and_key(tmp_path: Path) -> None:
    root = _make(tmp_path, BASE.replace("format = 1", "format = 2"))

    errors = _load_errors(root)

    assert len(errors.errors) == 1
    assert str((root / "curriculum.toml").resolve()) in errors.errors[0].path
    assert errors.errors[0].path.endswith(":dojo.format")


def test_every_shape_error_is_collected(tmp_path: Path) -> None:
    manifest = BASE.replace("format = 1", "format = 1.5")
    manifest = manifest.replace('id = "fixture"', 'id = "Fixture"')
    manifest = manifest.replace("[display]\n", '[display]\ncolour = "red"\n', 1)

    errors = _load_errors(_make(tmp_path, manifest))

    assert _locators(errors) == {"dojo.format", "dojo.id", "display.colour"}


def test_every_semantic_error_is_collected(tmp_path: Path) -> None:
    manifest = BASE.replace('engine = ">=0.1,<1"', 'engine = ">=99,<100"')
    manifest = manifest.replace("contracts = []", 'contracts = ["future.v1"]')
    manifest = manifest.replace(
        'check = ["python", "check.py"]',
        'check = ["python", "check.py"]\nexternal_id = "shared"',
        1,
    )
    manifest += _second_item(external_id="shared")

    errors = _load_errors(_make(tmp_path, manifest, content_items=("hello", "second")))

    assert len(errors.errors) == 3
    assert _locators(errors) == {
        "dojo.engine",
        "dojo.contracts[0]",
        "item[1].external_id",
    }
    assert str(errors).count("\n") == 2


def test_format_must_be_one(tmp_path: Path) -> None:
    _invalid(
        _make(tmp_path, BASE.replace("format = 1", "format = 2")),
        "dojo.format",
        "only 1",
    )


def test_format_must_be_an_integer(tmp_path: Path) -> None:
    _invalid(
        _make(tmp_path, BASE.replace("format = 1", "format = 1.0")),
        "dojo.format",
        "valid integer",
    )


@pytest.mark.parametrize(
    ("manifest", "locator"),
    [
        (BASE.replace('id = "fixture"', 'id = "Fixture"'), "dojo.id"),
        (BASE.replace('id = "basics"', 'id = "Basics"'), "topic[0].id"),
        (BASE.replace('id = "hello"', 'id = "Hello"'), "item[0].id"),
        (
            BASE + '\n[[evaluator]]\nid = "bad id"\ntool = "assess.visible"\n'
            'assurance = "machine"\ntimeout = 30\n',
            "evaluator[0].id",
        ),
    ],
    ids=["curriculum", "topic", "item", "evaluator"],
)
def test_id_patterns_are_enforced(tmp_path: Path, manifest: str, locator: str) -> None:
    _invalid(_make(tmp_path, manifest), locator, "match pattern")


def test_engine_range_must_include_the_running_dojo(tmp_path: Path) -> None:
    _invalid(
        _make(tmp_path, BASE.replace('engine = ">=0.1,<1"', 'engine = ">=99,<100"')),
        "dojo.engine",
        "does not include",
    )


def test_engine_is_checked_against_the_running_dojo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("dojo.__version__", "2.0.0")
    manifest = BASE.replace('engine = ">=0.1,<1"', 'engine = ">=2,<3"')

    curriculum = load_manifest(_make(tmp_path, manifest))

    assert curriculum.id == "fixture"


def test_engine_specifier_must_be_valid(tmp_path: Path) -> None:
    _invalid(
        _make(tmp_path, BASE.replace('engine = ">=0.1,<1"', 'engine = "not a range"')),
        "dojo.engine",
        "invalid engine specifier",
    )


def test_curriculum_version_must_be_valid(tmp_path: Path) -> None:
    _invalid(
        _make(tmp_path, BASE.replace('version = "0.1.0"', 'version = "not a version"')),
        "dojo.version",
        "not a valid version",
    )


@pytest.mark.parametrize(
    ("manifest", "locator"),
    [
        (BASE.replace('title = "Fixture"', 'title = ""'), "dojo.title"),
        (
            BASE.replace(
                'source = "https://example.invalid/fixture"',
                'source = ""',
            ),
            "dojo.source",
        ),
        (BASE.replace('license = "CC0-1.0"', 'license = ""'), "dojo.license"),
    ],
    ids=["title", "source", "license"],
)
def test_identity_strings_must_not_be_empty(tmp_path: Path, manifest: str, locator: str) -> None:
    _invalid(_make(tmp_path, manifest), locator, "at least 1 character")


def test_unknown_contract_is_rejected(tmp_path: Path) -> None:
    manifest = BASE.replace("contracts = []", 'contracts = ["future.v9"]')

    _invalid(_make(tmp_path, manifest), "dojo.contracts[0]", "unknown contract")


def test_duplicate_topic_id_is_rejected(tmp_path: Path) -> None:
    manifest = (
        BASE
        + """
[[topic]]
id = "basics"
title = "Again"
summary = "Again."
prereqs = []
"""
    )

    _invalid(_make(tmp_path, manifest), "topic[1].id", "duplicate topic id")


def test_forward_prerequisite_is_rejected(tmp_path: Path) -> None:
    manifest = BASE.replace("prereqs = []", 'prereqs = ["advanced"]') + ADVANCED_TOPIC

    _invalid(_make(tmp_path, manifest), "topic[0].prereqs[0]", "forward prerequisite")


def test_missing_prerequisite_is_rejected(tmp_path: Path) -> None:
    manifest = BASE.replace("prereqs = []", 'prereqs = ["ghost"]')

    _invalid(_make(tmp_path, manifest), "topic[0].prereqs[0]", "unknown prerequisite")


def test_duplicate_prerequisite_is_rejected(tmp_path: Path) -> None:
    manifest = (BASE + ADVANCED_TOPIC).replace(
        'prereqs = ["basics"]', 'prereqs = ["basics", "basics"]'
    )

    _invalid(_make(tmp_path, manifest), "topic[1].prereqs[1]", "duplicate prerequisite")


def test_self_prerequisite_is_rejected(tmp_path: Path) -> None:
    manifest = BASE.replace("prereqs = []", 'prereqs = ["basics"]')

    _invalid(_make(tmp_path, manifest), "topic[0].prereqs[0]", "may not require itself")


def test_prerequisite_cycle_is_rejected(tmp_path: Path) -> None:
    manifest = BASE.replace("prereqs = []", 'prereqs = ["advanced"]') + ADVANCED_TOPIC

    errors = _load_errors(_make(tmp_path, manifest))

    assert len(errors.errors) == 1
    assert "forward prerequisite" in errors.errors[0].message


def test_duplicate_item_id_is_rejected(tmp_path: Path) -> None:
    manifest = BASE + _second_item(item_id="hello")

    _invalid(_make(tmp_path, manifest), "item[1].id", "duplicate item id")


def test_missing_item_topic_is_rejected(tmp_path: Path) -> None:
    manifest = BASE.replace('topic = "basics"', 'topic = "ghost"')

    _invalid(_make(tmp_path, manifest), "item[0].topic", "unknown topic")


def test_difficulty_must_be_one_of_the_display_labels(tmp_path: Path) -> None:
    manifest = BASE.replace('difficulty = "intro"', 'difficulty = "expert"')

    _invalid(_make(tmp_path, manifest), "item[0].difficulty", "not one of")


def test_difficulty_is_unconstrained_when_display_has_no_labels(tmp_path: Path) -> None:
    manifest = BASE.replace('difficulty = ["intro", "core"]', "difficulty = []")
    manifest = manifest.replace('difficulty = "intro"', 'difficulty = "expert"')

    curriculum = load_manifest(_make(tmp_path, manifest))

    assert curriculum.items[0].difficulty == "expert"


def test_duplicate_external_id_is_rejected(tmp_path: Path) -> None:
    manifest = BASE.replace(
        'check = ["python", "check.py"]',
        'check = ["python", "check.py"]\nexternal_id = "shared"',
        1,
    )
    manifest += _second_item(external_id="shared")

    _invalid(
        _make(tmp_path, manifest, content_items=("hello", "second")),
        "item[1].external_id",
        "duplicate external_id",
    )


def test_check_command_must_not_be_empty(tmp_path: Path) -> None:
    manifest = BASE.replace('check = ["python", "check.py"]', "check = []")

    _invalid(_make(tmp_path, manifest), "item[0].check", "at least 1")


def test_claims_must_not_be_empty_strings(tmp_path: Path) -> None:
    manifest = BASE.replace(
        'check = ["python", "check.py"]',
        'check = ["python", "check.py"]\nclaims = [""]',
    )

    _invalid(_make(tmp_path, manifest), "item[0].claims[0]", "at least 1 character")


def test_external_id_must_not_be_empty(tmp_path: Path) -> None:
    manifest = BASE.replace(
        'check = ["python", "check.py"]',
        'check = ["python", "check.py"]\nexternal_id = ""',
    )

    _invalid(_make(tmp_path, manifest), "item[0].external_id", "at least 1 character")


def test_statement_must_exist(tmp_path: Path) -> None:
    manifest = BASE.replace(
        'statement = "content/hello/statement.md"', 'statement = "content/missing.md"'
    )

    _invalid(_make(tmp_path, manifest), "item[0].statement", "does not exist")


def test_workspace_must_exist(tmp_path: Path) -> None:
    manifest = BASE.replace(
        'workspace = "content/hello/workspace"', 'workspace = "content/missing"'
    )

    _invalid(_make(tmp_path, manifest), "item[0].workspace", "does not exist")


def test_statement_must_be_a_file(tmp_path: Path) -> None:
    root = _make(tmp_path)
    statement = root / "content" / "hello" / "statement.md"
    statement.unlink()
    statement.mkdir()

    _invalid(root, "item[0].statement", "not a file")


def test_workspace_may_be_a_file(tmp_path: Path) -> None:
    root = _make(tmp_path)
    workspace = root / "content" / "hello" / "workspace"
    shutil.rmtree(workspace)
    workspace.write_text("", encoding="utf-8")

    curriculum = load_manifest(root)

    assert curriculum.items[0].workspace == workspace.resolve()
    assert curriculum.items[0].workspace.is_file()


def test_absolute_path_is_rejected(tmp_path: Path) -> None:
    manifest = BASE.replace('statement = "content/hello/statement.md"', 'statement = "/etc/passwd"')

    _invalid(_make(tmp_path, manifest), "item[0].statement", "absolute")


def test_path_traversal_fixture_is_rejected() -> None:
    errors = _load_errors(FIXTURES / "traversal")

    error = _error_at(errors, "item[0].statement")
    assert "'../escaped.md'" in error.message
    assert "escapes the curriculum root" in error.message


def test_symlink_escape_is_rejected(tmp_path: Path) -> None:
    root = _make(tmp_path)
    outside = tmp_path / "outside.md"
    outside.write_text("outside the curriculum\n", encoding="utf-8")
    statement = root / "content" / "hello" / "statement.md"
    statement.unlink()
    os.symlink(outside, statement)

    _invalid(root, "item[0].statement", "escapes the curriculum root")


def test_item_with_evaluators_needs_a_check_command(tmp_path: Path) -> None:
    root = _make(tmp_path, _item_using("visible", check=False) + SERVER + EVALUATOR)

    _invalid(root, "item[0].check", "no check command")


def test_item_with_evaluators_needs_a_server(tmp_path: Path) -> None:
    root = _make(tmp_path, _item_using("visible") + EVALUATOR)

    _invalid(root, "item[0].evaluators", "no [server]")


def test_evaluator_reference_must_resolve(tmp_path: Path) -> None:
    root = _make(tmp_path, _item_using("ghost") + SERVER + EVALUATOR)

    _invalid(root, "item[0].evaluators[0]", "unknown evaluator")


def test_duplicate_evaluator_id_is_rejected(tmp_path: Path) -> None:
    _invalid(
        _make(tmp_path, BASE + EVALUATOR + EVALUATOR),
        "evaluator[1].id",
        "duplicate evaluator id",
    )


def test_evaluator_assurance_must_be_known(tmp_path: Path) -> None:
    evaluator = EVALUATOR.replace('assurance = "machine"', 'assurance = "trusted"')

    _invalid(_make(tmp_path, BASE + evaluator), "evaluator[0].assurance", "Input should be")


def test_evaluator_timeout_must_be_positive(tmp_path: Path) -> None:
    evaluator = EVALUATOR.replace("timeout = 30", "timeout = 0")

    _invalid(_make(tmp_path, BASE + evaluator), "evaluator[0].timeout", "greater than 0")


def test_evaluator_tool_is_required(tmp_path: Path) -> None:
    evaluator = EVALUATOR.replace('tool = "assess.visible"\n', "")

    _invalid(_make(tmp_path, BASE + evaluator), "evaluator[0].tool", "missing required key")


def test_server_command_must_not_be_empty(tmp_path: Path) -> None:
    manifest = BASE + '\n[server]\ncommand = []\ntransport = "stdio"\n'

    _invalid(_make(tmp_path, manifest), "server.command", "at least 1")


def test_server_command_parts_must_not_be_empty(tmp_path: Path) -> None:
    manifest = BASE + '\n[server]\ncommand = ["python", ""]\n'

    _invalid(_make(tmp_path, manifest), "server.command[1]", "at least 1 character")


def test_server_transport_must_be_stdio(tmp_path: Path) -> None:
    manifest = BASE + '\n[server]\ncommand = ["python"]\ntransport = "http"\n'

    _invalid(_make(tmp_path, manifest), "server.transport", "Input should be 'stdio'")


def test_server_transport_defaults_to_stdio(tmp_path: Path) -> None:
    manifest = BASE + '\n[server]\ncommand = ["python"]\n'

    curriculum = load_manifest(_make(tmp_path, manifest))

    assert curriculum.server is not None
    assert curriculum.server.transport == "stdio"


def test_server_is_not_started_by_the_loader(tmp_path: Path) -> None:
    server = SERVER.replace('["python", "-m", "server"]', '["no-such-binary-dojo-test"]')

    curriculum = load_manifest(_make(tmp_path, BASE + server))

    assert curriculum.server is not None
    assert curriculum.server.command == ("no-such-binary-dojo-test",)


def test_llm_capability_requires_a_prompt(tmp_path: Path) -> None:
    manifest = BASE + '\n[capabilities.assist]\nimpl = "llm"\n'

    _invalid(_make(tmp_path, manifest), "capabilities.assist.prompt", "requires a prompt")


def test_llm_prompt_must_exist(tmp_path: Path) -> None:
    manifest = BASE + '\n[capabilities.assist]\nimpl = "llm"\nprompt = "prompts/missing.md"\n'

    _invalid(_make(tmp_path, manifest), "capabilities.assist.prompt", "does not exist")


def test_llm_prompt_must_stay_inside_the_root(tmp_path: Path) -> None:
    manifest = BASE + '\n[capabilities.assist]\nimpl = "llm"\nprompt = "../outside.md"\n'

    _invalid(_make(tmp_path, manifest), "capabilities.assist.prompt", "escapes")


def test_llm_hint_policy_must_exist(tmp_path: Path) -> None:
    manifest = (
        BASE
        + '\n[capabilities.assist]\nimpl = "llm"\nprompt = "prompts/tutor.md"\n'
        + 'hint_policy = "policies/missing.toml"\n'
    )

    _invalid(
        _make(tmp_path, manifest, files={"prompts/tutor.md": "A tutor prompt.\n"}),
        "capabilities.assist.hint_policy",
        "does not exist",
    )


def test_llm_hint_policy_must_stay_inside_the_root(tmp_path: Path) -> None:
    manifest = (
        BASE
        + '\n[capabilities.assist]\nimpl = "llm"\nprompt = "prompts/tutor.md"\n'
        + 'hint_policy = "../outside.toml"\n'
    )

    _invalid(
        _make(tmp_path, manifest, files={"prompts/tutor.md": "A tutor prompt.\n"}),
        "capabilities.assist.hint_policy",
        "escapes",
    )


def test_a_declared_hint_policy_must_be_a_file(tmp_path: Path) -> None:
    manifest = (
        BASE
        + '\n[capabilities.assist]\nimpl = "llm"\nprompt = "prompts/tutor.md"\n'
        + 'hint_policy = "policies/hints.toml"\n'
    )
    root = _make(tmp_path, manifest, files={"prompts/tutor.md": "A tutor prompt.\n"})
    (root / "policies" / "hints.toml").mkdir(parents=True)

    _invalid(root, "capabilities.assist.hint_policy", "not a file")


def test_mcp_capability_requires_a_tool(tmp_path: Path) -> None:
    manifest = BASE + '\n[capabilities.variant]\nimpl = "mcp"\n'

    _invalid(_make(tmp_path, manifest), "capabilities.variant.tool", "requires a tool")


def test_a2a_capability_requires_agent_and_skill(tmp_path: Path) -> None:
    manifest = BASE + '\n[capabilities.review]\nimpl = "a2a"\n'

    errors = _load_errors(_make(tmp_path, manifest))

    assert _error_at(errors, "capabilities.review.agent").message == (
        "a2a capability requires an agent"
    )
    assert _error_at(errors, "capabilities.review.skill").message == (
        "a2a capability requires a skill"
    )


def test_a2a_capability_must_name_a_declared_agent(tmp_path: Path) -> None:
    manifest = BASE + '\n[capabilities.review]\nimpl = "a2a"\nagent = "ghost"\nskill = "review"\n'

    _invalid(
        _make(tmp_path, manifest),
        "capabilities.review.agent",
        "unknown agent 'ghost'",
        "declare it in [agents.ghost]",
    )


@pytest.mark.parametrize(
    "url",
    ["ftp://example.invalid/agent", "127.0.0.1:8765/", "http://"],
    ids=["scheme", "no-scheme", "no-host"],
)
def test_an_agent_url_must_be_http(tmp_path: Path, url: str) -> None:
    manifest = BASE + f'\n[agents.reviewer]\nurl = "{url}"\n'

    _invalid(_make(tmp_path, manifest), "agents.reviewer.url", "http")


def test_an_agent_section_rejects_unknown_keys(tmp_path: Path) -> None:
    manifest = BASE + '\n[agents.reviewer]\nurl = "http://127.0.0.1:8765/"\nname = "Reviewer"\n'

    _invalid(_make(tmp_path, manifest), "agents.reviewer.name", "unknown key")


def test_capability_impl_must_be_known(tmp_path: Path) -> None:
    manifest = BASE + '\n[capabilities.assist]\nimpl = "robot"\n'

    _invalid(_make(tmp_path, manifest), "capabilities.assist.impl", "Input should be")


def test_aliases_do_not_require_old_ids_to_exist(tmp_path: Path) -> None:
    manifest = (
        BASE
        + """
[aliases.topics]
long_gone = "basics"

[aliases.items]
old_hello = "hello"
"""
    )

    curriculum = load_manifest(_make(tmp_path, manifest))

    assert dict(curriculum.aliases.topics) == {"long_gone": "basics"}
    assert dict(curriculum.aliases.items) == {"old_hello": "hello"}


@pytest.mark.parametrize(
    ("manifest", "locator", "fragment"),
    [
        (
            BASE + '\n[aliases.topics]\nOld = "basics"\n',
            "aliases.topics.Old",
            "invalid topic id",
        ),
        (
            BASE + '\n[aliases.topics]\nlegacy = "Not Valid"\n',
            "aliases.topics.legacy",
            "invalid topic id",
        ),
        (
            BASE + '\n[aliases.items]\nOld_Item = "hello"\n',
            "aliases.items.Old_Item",
            "invalid item id",
        ),
        (
            BASE + '\n[aliases.items]\nlegacy = "Not Valid"\n',
            "aliases.items.legacy",
            "invalid item id",
        ),
    ],
    ids=["topic-key", "topic-value", "item-key", "item-value"],
)
def test_alias_ids_must_be_well_formed(
    tmp_path: Path, manifest: str, locator: str, fragment: str
) -> None:
    _invalid(_make(tmp_path, manifest), locator, fragment)


def test_curriculum_type_is_returned(tmp_path: Path) -> None:
    curriculum = load_manifest(_make(tmp_path))

    assert isinstance(curriculum, Curriculum)


def test_a_curriculum_can_declare_how_to_start_an_agent(tmp_path: Path) -> None:
    manifest = FULL.replace(
        '[agents.reviewer]\nurl = "http://127.0.0.1:8765/"',
        "[agents.reviewer]\n"
        'url = "http://127.0.0.1:8765/"\n'
        'command = ["uv", "run", "python", "-m", "reviewer.server"]',
    )
    root = _make(
        tmp_path,
        manifest,
        content_items=("hello", "world"),
        files={"prompts/tutor.md": "Tutor.\n", "policies/hints.toml": HINTS},
    )

    curriculum = load_manifest(root)

    assert curriculum.agents["reviewer"].command == (
        "uv",
        "run",
        "python",
        "-m",
        "reviewer.server",
    )


def test_a_curriculum_can_declare_reflection_questions(tmp_path: Path) -> None:
    manifest = FULL + (
        "\n[[reflection]]\n"
        'id = "time_complexity"\n'
        'prompt = "What is the time complexity?"\n'
        "\n[[reflection]]\n"
        'id = "space_complexity"\n'
        'prompt = "What is the space complexity?"\n'
    )
    root = _make(
        tmp_path,
        manifest,
        content_items=("hello", "world"),
        files={"prompts/tutor.md": "Tutor.\n", "policies/hints.toml": HINTS},
    )

    curriculum = load_manifest(root)

    assert [question.id for question in curriculum.reflection] == [
        "time_complexity",
        "space_complexity",
    ]
    assert curriculum.reflection[0].prompt == "What is the time complexity?"
