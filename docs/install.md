# Install and first run

## Requirements

- macOS, Linux, or Windows through WSL. A real terminal is required for the setup wizard.
- [uv](https://docs.astral.sh/uv/) 0.13 or newer. uv can install the Python version dojo
  needs.
- Python 3.15 (managed by uv; you do not need a system Python).
- An editor command, if you want `open` to launch your editor.
- An API key for DeepSeek, OpenAI or Anthropic, **or** the offline `mock` provider.

> **There is no official PyPI package yet.** The name `dojo` on PyPI belongs to an
> unrelated project, so `uv tool install dojo` is **not** dojo. Install from source or
> from the Git repository until a distribution name is published. See
> [Releasing](releasing.md).

## Install the engine

Clone the repository and install it as a global uv tool:

```bash
git clone https://github.com/andywang0321/dojo.git
cd dojo
uv tool install .
uv tool update-shell      # adds ~/.local/bin to PATH if needed
dojo --version
```

`uv tool install` creates an isolated environment and a global `dojo` executable. After
this, use `dojo`, not `uv run dojo`. For a development checkout where code changes should
take effect immediately, use `uv tool install --editable .` instead.

If you only want to try the current checkout without installing a tool:

```bash
uv run dojo --version
```

That is the development path; it is not the recommended way for a learner to install
dojo.

## First run

```bash
dojo
```

On the first run in a terminal, dojo starts a short setup wizard:

1. choose a provider: `deepseek`, `openai`, `anthropic` or `mock`;
2. optionally give a custom base URL;
3. choose the model (the provider's default is offered);
4. give an editor command, for example `zed` or `code --wait`;
5. paste the single `DOJO_API_KEY` — skipped for `mock`.

The wizard validates a live key with one tiny request, writes `settings.toml` atomically,
and adds `DOJO_API_KEY` to your shell rc in a marked block. It then **exits** so the next
command starts in a shell that has the key. Close the terminal, open a new one, and run
`dojo` again. On later runs, setup only asks for the key if it is missing; `--no-setup`
and `DOJO_NO_SETUP=1` skip the wizard.

The key is never written into `settings.toml`, never sent to a curriculum's MCP server,
and there is no per-provider key. To work offline, choose `mock`; it needs no key.

## Enroll a curriculum

A curriculum is a separate repository. You need one before `dojo` has anything to teach.

### NeetCode 150 (private)

With access to the private curriculum repository (from the directory that should hold
it, not inside the engine checkout):

```bash
cd ..
git clone git@github.com:andywang0321/neetcode-150.dojo.git
dojo enroll ./neetcode-150.dojo
```

Enrollment installs the curriculum, starts and verifies its evaluator server and reviewer,
and makes it active. The reviewer is started by `dojo` from the manifest; you do not run a
second server.

### The bundled example (offline, public)

The example is a tiny public curriculum in this repository. Its review uses the reference
A2A reviewer, which must be running first:

```bash
# terminal 1
cd curriculum-kit/a2a-reviewer
uv sync
uv run python server.py

# terminal 2, from the dojo checkout
dojo enroll ./curriculum-kit/example
```

Then check what is enrolled and start:

```bash
dojo curricula
dojo progress
dojo
```

`dojo` shows the next item from the due queue, or a new item when nothing is due. The
statement is shown first; `open` opens `solution.py` in your editor.

## Updating

Engine from a source checkout:

```bash
cd dojo
git pull
uv tool install . --force
```

Curriculum:

```bash
cd neetcode-150.dojo
git pull
dojo enroll .          # re-enroll to refresh the catalog and metadata
```

## Uninstalling

```bash
uv tool uninstall dojo
```

This removes the command, not your data. The database and workbench live under
`~/.local/share/dojo`, and settings under `~/.config/dojo`; remove those only if you want
to discard your history. See [Configuration](configuration.md#data-and-backups).
