# curriculum-kit

The authoring interface for dojo curricula.

- [`example/`](example/) is a complete, tiny curriculum in the contract. It is the
  executable specification, the loader's test double and the skeleton a new curriculum
  copies.
- [`a2a-reviewer/`](a2a-reviewer/) is the reference A2A reviewer. It serves the `review`
  skill for the `review.v1` contract at `http://127.0.0.1:8765/`, deterministically and
  without an LLM. Start it before enrolling the example; dojo never starts the agent.
- The normative contract is [`../docs/curriculum-contract.md`](../docs/curriculum-contract.md).

Phase 1 covers the manifest, outline, workspace and visible check. Phase 2 adds the
`assessment.v1` evaluator contract, the example's real MCP server and its private cases.
Phase 3 adds the four LLM capabilities, their prompts and the ordered hint policy. Phase 4
adds the A2A reviewer: the example's post-solve review is now one `review.v1` request to
the reference agent, and `example/prompts/reviewer.md` stays as the documented LLM
fallback. The engine's LLM reviewer remains a first-class capability.

## Starting a curriculum

```bash
cp -r curriculum-kit/example ../my-curriculum.dojo
dojo enroll ../my-curriculum.dojo
```

A curriculum that reviews over A2A declares the agent and makes sure it is running:

```toml
[agents.reviewer]
url = "http://127.0.0.1:8765/"

[capabilities.review]
impl = "a2a"
agent = "reviewer"
skill = "review"
```

Authoring is third-party. dojo ships the specification, this example and the conformance
tests; it does not generate, curate or repair content.
