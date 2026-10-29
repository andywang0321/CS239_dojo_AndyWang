# curriculum-kit

The authoring kit for dojo curricula.

- [`example/`](example/) is a complete, tiny curriculum in the contract. It is the
  executable specification, the loader's test double and the skeleton a new curriculum
  copies.
- [`a2a-reviewer/`](a2a-reviewer/) is the reference A2A reviewer. It serves the `review`
  skill for `review.v1` at `http://127.0.0.1:8765/`, deterministically and without an LLM.
  The example has no launch command, so start the reviewer yourself before enrolling;
  a curriculum can instead declare an `[agents.reviewer].command` and let dojo start it.
- The normative reference is
  [`../docs/curriculum-reference.md`](../docs/curriculum-reference.md); the guided
  authoring path is [`../docs/curriculum-authoring.md`](../docs/curriculum-authoring.md).

The kit covers the whole authoring ladder: manifest, outline, workspace and visible check;
the `assessment.v1` MCP evaluator contract; declarative LLM capabilities with prompts and
an ordered hint policy; and the A2A `review.v1` reviewer. Start with the example and grow
only the parts you need.

## Starting a curriculum

```bash
cp -r curriculum-kit/example ../my-curriculum.dojo
cd ../my-curriculum.dojo
git init
dojo enroll .
```

To review over A2A, declare the agent and either run it yourself or give dojo a command:

```toml
[agents.reviewer]
url = "http://127.0.0.1:8765/"
# command = ["uv", "run", "--project", ".", "python", "-m", "my_curriculum.reviewer"]

[capabilities.review]
impl = "a2a"
agent = "reviewer"
skill = "review"
```

Authoring is third-party. dojo ships the specification, the example and the conformance
tests; it does not generate, curate or repair content. See
[Build a curriculum](../docs/curriculum-authoring.md).
