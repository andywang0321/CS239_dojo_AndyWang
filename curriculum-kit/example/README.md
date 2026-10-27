# dojo example

A complete, tiny curriculum. It is the executable specification of the manifest, the
loader's test double and the skeleton a new curriculum copies.

- Two modules, three exercises (`shout`, `sum_evens`, `dedupe`).
- Every exercise has a statement, a workspace template and a visible `check.py`.
- Content is CC0. It is safe to copy.

## The evaluator server

`server.py` is a local stdio MCP server. It exposes one tool, `tests.run`, named by the
`tests` evaluator in `curriculum.toml`. The tool receives one `assessment.v1` request with
the submitted files and returns one result: `pass` or `fail`, a score, a summary and one
detail per case.

The cases are **private**. The visible `check.py` in each workspace only covers the
examples in the statement; `server.py` adds cases that are deliberately not in the visible
check. A submission that is tailored to `check.py` therefore fails. The server writes the
submitted files into a temporary directory and runs the cases in a fresh interpreter with
a timeout, so a broken or hostile solution cannot crash the evaluator. An exception in
the student's code is a failed case, not a server error.

The curriculum owns its runtime: `[server].command` is
`["uv", "run", "--project", ".", "python", "server.py"]`. The first enrollment creates a
`.venv` here from `pyproject.toml` and `uv.lock`; dojo installs nothing. Run the server by
hand from this directory with:

```bash
uv run python server.py
```

## Using it

```bash
dojo enroll ./curriculum-kit/example
dojo                 # start the practice session
dojo progress
```

The evaluator contract is documented in `docs/curriculum-contract.md`; the executable
result models are `src/dojo/protocol/contracts.py`.
