# Curricula

dojo is the learner; a **curriculum** is the subject. It supplies the material, the
evaluators and the prompts. A curriculum is a separate repository, not a Python package
imported into the engine.

## What a curriculum is

A curriculum is a directory with a manifest and the content the learner sees:

```text
my-subject.dojo/
├── curriculum.toml       # identity, topics, items, evaluators, capabilities
├── content/              # statements, workspace templates, visible checks
├── server/               # the MCP evaluator server (optional)
├── agent/                # the A2A reviewer (optional)
└── README.md
```

The repository is conventionally named `<id>.dojo`, where `<id>` is the manifest's
`[dojo].id` (for example `neetcode-150.dojo`). dojo never imports curriculum code. It
reads only manifest-declared student-visible files, calls evaluator tools over MCP and
calls agents over A2A. That keeps the boundary real and lets a curriculum be written in
any language.

| concern | dojo | curriculum |
|---|---|---|
| identity, enrollment, catalog | owns | declares |
| scheduling, due queue | owns | declares order and prerequisites |
| sessions, workspace lifecycle | owns | supplies the template and check |
| evaluation orchestration | owns | implements the evaluator tools |
| evidence and cards | owns | claims assurance and requirements |
| prompts, hints, rubrics | runs and guards | supplies |
| SQLite and history | owns | no access |
| what the learner sees | renders | supplies the words and content |

## Enroll and update

```bash
dojo enroll ./neetcode-150.dojo
dojo enroll git@github.com:andywang0321/neetcode-150.dojo.git
```

`dojo enroll` installs the curriculum under `DOJO_CURRICULA_DIR`, validates the manifest,
starts its MCP server and verifies every declared evaluator tool, probes every declared
A2A agent card/skill, then writes the catalog. A local path is installed as a symlink; a
git source is cloned. It becomes active if no other curriculum is active.

Re-enroll after updating a checkout to refresh the catalog:

```bash
cd neetcode-150.dojo
git pull
dojo enroll .
```

`dojo unenroll <id>` pauses an enrollment. It keeps installed files, cards and history;
re-enroll to resume. It is not a deletion.

## What dojo uses

- **Topics** define the roadmap order and prerequisites.
- **Items** define the statement, workspace template, visible check and evaluator list.
- **Evaluators** are MCP tools that return evidence. Assurance is declared by the
  curriculum, not by the tool result.
- **Capabilities** supply optional LLM prompts for the tutor, teacher, reviewer, leak
  auditor and post-solve discussion.
- **Reflection** questions become the attempt's claims before assessment.
- **Agents** declare optional A2A reviewers and a command dojo can start.
- **Aliases** and `retired` keep history addressable across renames.

## The example and the NeetCode curriculum

- The engine ships [`curriculum-kit/example/`](../curriculum-kit/example/) — two modules,
  three exercises, a real MCP evaluator and the reference A2A reviewer. It is the
  executable specification and the best starting point.
- [`neetcode-150.dojo`](https://github.com/andywang0321/neetcode-150.dojo) is the private
  NeetCode 150 curriculum: 18 patterns, 157 items (152 active), measured complexity,
  hidden cases and an A2A reviewer. It requires access and must not be published.

To build your own, read [Build a curriculum](curriculum-authoring.md) and the normative
[Curriculum reference](curriculum-reference.md). The kit’s
[`curriculum-kit/README.md`](../curriculum-kit/README.md) starts from the example.
