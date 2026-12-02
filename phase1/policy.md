# Policies

These are the requirements dojo is intended to satisfy. Enforcement notes name the
mechanism currently used; a policy remains a requirement even where enforcement is
partial.

## P1. Never solve the learner's exercise

The in-solve tutor must not reveal a complete solution, a complete function body,
runnable code, one-step pseudocode, hidden tests, a reference solution or a grading
rubric. It may give one hint at the current tier. Every candidate tutor answer is
reviewed by a leak auditor that returns `allow`, `revise` or `block`; a malformed,
unavailable or blocking audit withholds the answer and does not advance the tier.

## P2. Evidence is authoritative

An attempt's grade and FSRS card are determined by the declared evaluator evidence and
the curriculum's grade policy, not by the tutor, reviewer or learner's self-report.
Reviews and discussion are advisory and cannot change the recorded grade, evidence or
schedule. An unresolved or required-error submission is recorded but creates no card.

## P3. Least-privilege context

Each agent receives only the context required for its capability. In-solve agents must
not receive evidence, hidden tests, a reference solution or the learner's history. The
reviewer receives the statement, submitted files, claims, grade and evidence, never the
private assessment tree. The teacher never receives the item statement or files. The
application must not forward `DOJO_API_KEY` to a curriculum's MCP server.

## P4. Spaced repetition and a bounded daily queue

The application should schedule practice with FSRS: one new item plus a bounded number of
due review items per daily plan (default warm-up budget: 2), while each `dojo` session
serves one item. A due card is re-solved as a warm-up. A failing or unresolved attempt
stays in the queue; a pass reviews the card.

## P5. Persistence, provenance and inspectability

Every submitted attempt, evidence row, review, tutor/discussion turn and solution snapshot
must be persisted with enough provenance to inspect it later. `dojo history [N|all]` and
`dojo show <n>` must expose the saved solution, evidence, claims, review, conversation and
snapshot timeline without requiring the user to remember a hash.

## P6. Local-first, single learner, key isolation

dojo is a single-user local application. Its database and workbench live on the user's
machine; there is no account system, cloud sync or telemetry. The single provider key is
read from `DOJO_API_KEY` in the environment, never stored in `settings.toml`, and never
forwarded to a curriculum's MCP server. A curriculum must explicitly declare a remote A2A
agent before a submission can leave the machine.

## P7. Hub-and-spoke agent communication

Agents must not call each other directly. The engine/orchestrator invokes each capability,
passes a typed context, receives a typed result and decides the next step. The
tutor-to-auditor hand-off is mediated by the engine; the auditor returns a verdict or
revised text rather than calling the tutor. Curriculum evaluators are MCP tools; the
reviewer is an A2A service; all other agent calls go through the engine's model gateway.
