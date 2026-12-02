# Session Orchestrator

- **Type:** rule-based/scripted engine component (not an LLM)
- **Available tools:** `assess.tests`, `assess.oracle`, `assess.complexity`,
  `assess.style`, `variant`, `grade` (called on behalf of the evaluator plane)
- **Responsibilities:** choose the next item with FSRS, materialise the workspace, build
  each agent's typed context, call the model gateway or MCP/A2A service, apply the
  auditor's verdict, ask reflection questions, record evidence, apply the grade policy,
  update the card, persist attempts/turns/snapshots, and mediate every hand-off.
- **Decision logic:** deterministic code and data. It owns the DB and process lifecycle;
  agents never receive the database. It does not generate prose and does not decide
  correctness; it routes capabilities and enforces policies.
