# curriculum-kit

The authoring interface for dojo curricula.

- [`example/`](example/) is a complete, tiny curriculum in the contract. It is the
  executable specification, the loader's test double and the skeleton a new curriculum
  copies.
- The normative contract is [`../docs/curriculum-contract.md`](../docs/curriculum-contract.md).

Phase 1 covers the manifest, outline, workspace and visible check. Phase 2 adds the
`assessment.v1` evaluator contract, the example's real MCP server and its private cases.
Phase 3 adds the four LLM capabilities, their prompts and the ordered hint policy. An A2A
agent arrives with phase 4; the example will grow with it rather than being replaced.

## Starting a curriculum

```bash
cp -r curriculum-kit/example ../my-curriculum
dojo enroll ../my-curriculum
```

Authoring is third-party. dojo ships the specification, this example and the conformance
tests; it does not generate, curate or repair content.
