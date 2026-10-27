# The curriculum contract

Status: phase 1 subset. This document is normative for curriculum authors; the loader
enforces it and collects every refusal rather than stopping at the first.

## 1. What a curriculum is

A curriculum is a directory with a manifest and the content the student sees:

```
my-curriculum/
  curriculum.toml          # required
  content/                 # statements and workspace templates
  server/                  # the MCP tool server (phase 2 onward)
  agent/                   # the optional A2A agent server (phase 4 onward)
  README.md
```

dojo reads only the paths the manifest declares. Everything else — oracles, references,
hidden tests, prompts that would give an answer away — belongs in the server's private
tree and is never copied into a workspace or sent to an in-solve agent.

A curriculum is installed under `DOJO_CURRICULA_DIR/<id>`: a git clone for a remote
source, a symlink for a local working copy. Re-enrolling is how a curriculum updates.

## 2. The manifest

```toml
[dojo]
format = 1
engine = ">=0.1,<1"
id = "example"
title = "dojo example"
version = "0.1.0"
source = "https://example.invalid/dojo-example"
license = "CC0-1.0"
contracts = ["assessment.v1"]

[display]
topic = "Module"
item = "Exercise"
outline = "Path"
difficulty = ["intro", "core"]

# Phase 2 onward. The command runs in the curriculum root; transport is "stdio".
[server]
command = ["uv", "run", "--project", ".", "python", "-m", "example_curriculum.server"]
transport = "stdio"

[[topic]]
id = "basics"
title = "Basics"
summary = "Warm up with strings and loops."
prereqs = []

[[topic]]
id = "collections"
title = "Collections"
summary = "Deduplicate and count."
prereqs = ["basics"]

[[item]]
id = "shout"
topic = "basics"
title = "Shout"
difficulty = "intro"
statement = "content/shout/statement.md"
workspace = "content/shout/workspace"
check = ["python", "check.py"]
evaluators = ["visible"]
claims = []

# Phase 2 onward.
[[evaluator]]
id = "visible"
tool = "assess.visible"
assurance = "machine"
required = true
timeout = 30
```

At least one `[[topic]]` and one `[[item]]` are required. A topic may hold only retired
items; an item may declare no evaluators.

### `[dojo]`

| key | type | meaning |
|---|---|---|
| `format` | integer | manifest format; `1` is the only accepted value |
| `engine` | string | a PEP 440 specifier checked against the running dojo version |
| `id` | string | `[a-z][a-z0-9-]*`; the identity namespace for cards and history |
| `title` | string | display title |
| `version` | string | the curriculum's own semantic version |
| `source` | string | non-empty provenance: where the material came from |
| `license` | string | non-empty SPDX id, or `private` meaning never publish |
| `contracts` | list | contract versions the curriculum implements |

### `[display]`

The words the student sees. `topic`, `item` and `outline` are singular nouns (`Pattern`,
`Problem`, `Roadmap`). `difficulty` is an ordered list of labels; an item's difficulty must
be one of them when the list is non-empty.

### `[server]` (phase 2)

`command` is an argv list run with the curriculum root as the working directory.
`transport` is `stdio`. dojo starts the server, lists its tools, and verifies that every
declared `[[evaluator]].tool` exists. The server is not started in phase 1.

### `[[topic]]`

Order is declaration order. `prereqs` names earlier topics only; the loader rejects a cycle
or a forward reference. This keeps the roadmap a topological order rather than a second
graph algorithm.

### `[[item]]`

Order is declaration order within the topic. Paths are relative to the curriculum root and
must stay inside it. `workspace` is a directory whose contents are copied into the
student's workspace (or a single file). `check` is an optional argv command run in the
workspace; it is the student's visible check, never the verdict. `evaluators` references
`[[evaluator]].id`. `claims` names optional self-reported fields (`time`, `space`, …).
`external_id` is optional and unique inside the curriculum. `retired = true` keeps an item
addressable but out of the roadmap and the daily queue.

### `[[evaluator]]` (phase 2)

| key | meaning |
|---|---|
| `id` | referenced by items |
| `tool` | the MCP tool name |
| `assurance` | `machine`, `measured`, `judged` or `self` |
| `required` | whether a failure blocks a passing grade |
| `timeout` | seconds; the engine kills the call |

### `[capabilities.*]` (phase 3/4)

```toml
[capabilities.assist]
impl = "llm"                 # llm | mcp | a2a | default
prompt = "prompts/tutor.md"
model = "standard"
hint_policy = "policies/hints.toml"

[capabilities.review]
impl = "a2a"
agent = "reviewer"
skill = "review"
```

An `llm` capability's prompt path must exist. An `a2a` capability names an agent declared
in the manifest and a skill. An `mcp` capability names a tool. A missing capability means
dojo uses its default, if it has one.

### `[aliases]`

```toml
[aliases]
topics = { old_topic = "new_topic" }
items = { old_item = "new_item" }
```

Renames are declared, never implied. The loader stores them so history can be resolved.
A removed item with a card is `retired = true`, not a deletion.

## 3. Workspace semantics

- The workspace is a directory. dojo copies the declared template into it; it never
  renders or parses the template.
- The `check` command runs with the workspace as the working directory. Its output is
  shown to the student and may be included in a tutor context; it is not evidence.
- The submission is a snapshot of the workspace, excluding `.git`, `.venv`,
  `__pycache__`, `node_modules` and the usual build caches. A curriculum may declare
  further excludes later; phase 1 stores the snapshot contract only.
- Multi-file workspaces are the norm. A single-file exercise is a one-file directory.

## 4. Validation

The loader refuses, and reports every problem it finds:

- a missing/malformed `[dojo]`, an unsupported `format`, an `engine` range that excludes
  this dojo, a malformed id or version;
- unknown keys (the manifest is strict), a duplicate topic or item id, a duplicate
  `external_id`;
- a prerequisite that is missing, forward-referenced, or part of a cycle;
- an item whose topic is missing;
- a path that escapes the curriculum root or does not exist;
- a missing `check` command when evaluators are declared;
- an evaluator reference with no definition;
- a capability whose declared prompt/tool/agent is missing or malformed;
- a `contracts` entry this dojo does not know.

Validation is static in phase 1. The MCP tool handshake and the A2A agent-card check arrive
with the protocols.

## 5. Versioning

- `format` versions the manifest shape.
- `contracts` versions the request/response contracts.
- `engine` is a PEP 440 range over dojo versions.
- A curriculum's own `version` is independent; the engine records it on attempts and
  evidence so a trend can be read against the content that produced it.

## 6. Authoring rules

- `license = "private"` means never publish. Material you do not have the right to
  redistribute belongs in a private curriculum only.
- Never put an API key, a student's attempt log, a workbench file or a debug log in a
  curriculum.
- A curriculum's own evaluators are tested in its repository. dojo guarantees isolation
  and honest reporting, not that someone else's checks are good.
- Authoring is third-party. dojo ships the spec, the example, the SDK and conformance
  tests; it does not generate or repair curricula.
