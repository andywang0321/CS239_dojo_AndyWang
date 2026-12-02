# Evaluator Agent

- **Type:** scripted/deterministic MCP evaluator plane (not an LLM)
- **Available tools:** `assess.tests`, `assess.oracle`, `assess.complexity`,
  `assess.style`, `variant`, `grade`
- **Inputs:** one `assessment.v1` request per item evaluator: curriculum, item, submitted
  files and the learner's claims. The private assessment tree is read only inside the
  curriculum process.
- **Logic:** the engine calls each declared evaluator tool once. `assess.tests` runs
  private generated cases through the item's comparator in an isolated interpreter with a
  timeout; `assess.oracle` cross-checks against the item's independent oracle;
  `assess.complexity` runs a paired profiler against the reference and reports growth;
  `assess.style` runs advisory radon/ruff checks. Each result becomes evidence with the
  assurance declared in the manifest, not the assurance claimed by the tool.
- **Actions:** run sandboxed code and return `AssessmentResult`; it cannot write the
  session, grade, card or history. A timeout, tool error or malformed result becomes
  `error` evidence rather than crashing the server.
