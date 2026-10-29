# Releasing and distribution

dojo is a Python application whose executable is `dojo`. The distribution name and the
command name do not have to match, and today they must not.

## The name problem

There is no official PyPI package yet. The PyPI name **`dojo` is already taken** by an
unrelated project (and `dojo-cli` is taken too). Publishing this project as `dojo` would
either fail or ship someone else's code to users. `uv tool install dojo` is therefore
**not** a valid install instruction.

Recommended distribution name: **`dojo-engine`**. The executable stays `dojo`:

```toml
[project]
name = "dojo-engine"

[project.scripts]
dojo = "dojo.runtime.cli:main"
```

`dojo-engine` is available on PyPI as of this writing. Confirm the name again immediately
before the first upload; PyPI names are global.

## What a user should do

### After the first PyPI release

```bash
uv tool install dojo-engine
uv tool update-shell
dojo
```

`uv tool` creates an isolated environment and puts `dojo` on the PATH. This is the
recommended primary experience: one command, no clone, no `uv run`, and upgrades with
`uv tool upgrade dojo-engine`.

For a one-off run without installing:

```bash
uvx --from dojo-engine dojo
```

`pipx install dojo-engine` is a reasonable fallback for people already using pipx. Do not
document plain `pip install` as the primary path; it fights the system Python and does not
give the isolated tool experience.

### Today, before PyPI

```bash
git clone https://github.com/andywang0321/dojo.git
cd dojo
uv tool install .
dojo
```

This is a real global install; it is not `uv run`. For a development checkout, replace
`.` with `--editable .`. A Git URL install also works:

```bash
uv tool install git+https://github.com/andywang0321/dojo.git
```

The package name in the current `pyproject.toml` is still `dojo`; the PyPI collision only
matters once a registry is involved. Rename the distribution before the first
`uv publish`.

## Homebrew

Homebrew is valuable on macOS, but it should be a **secondary** channel:

- `brew install dojo` only works if the formula is accepted into homebrew-core. That is
  unlikely for a new, single-maintainer Python application and is not a launch
  requirement.
- A tap gives the same command with a namespaced install:
  `brew install andywang0321/tap/dojo`.
- Do **not** make Homebrew the only path. It excludes Linux and Windows, and a Python
  application still needs a Python environment underneath.

When there is demand, add a small tap formula/repository:

```text
homebrew-tap/
└── Formula/dojo.rb
```

The formula should install the released wheel/sdist into a Homebrew-managed virtualenv
with `python@3.15`, pin the release URL and SHA-256, and expose `bin/dojo`. If Python 3.15
is not yet available in Homebrew, a tap formula can depend on `uv` and run
`uv tool install dojo-engine`, but that is a wrapper, not a native formula; prefer the
Python formula when possible. Test `brew install andywang0321/tap/dojo` on a clean macOS
machine before advertising it.

Do not promise `brew install dojo` until it is actually in homebrew-core.

## An install script (optional, later)

If non-uv users need a one-liner, publish a small reviewed script that installs uv and then
runs the tool install:

```sh
curl -LsSf https://<project-domain>/install.sh | sh
```

That adds a trust and security surface. It is optional; `uv tool install dojo-engine`
plus the uv install instructions is already short.

## Release checklist

1. Choose and re-check the distribution name (`dojo-engine` recommended).
2. Update `pyproject.toml`: `name`, `version`, `description`, `license`, `[project.urls]`
   and classifiers as appropriate.
3. Run all checks:

   ```bash
   uv run pytest
   uv run ruff check src tests
   uv run ruff format --check src tests
   uv run ty check src tests
   ```

4. Build and inspect:

   ```bash
   uv build
   ls dist/
   ```

5. Test the wheel in a clean environment, without the checkout on PATH:

   ```bash
   uv tool install dist/dojo_engine-0.1.0-py3-none-any.whl
   dojo --version
   uv tool uninstall dojo-engine
   ```

6. Publish with a PyPI token or trusted publishing:

   ```bash
   uv publish
   ```

7. Tag the release (`v0.1.0`) and create a GitHub release.
8. Install from PyPI on a clean machine:

   ```bash
   uv tool install dojo-engine
   dojo --version
   ```

9. Update the install docs and, if a tap exists, the Homebrew formula.

The command name stays `dojo` across all of this; only the distribution name changes.
