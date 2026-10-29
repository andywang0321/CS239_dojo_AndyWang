# Configuration

dojo has one settings file, one provider and one API key for the engine and every
curriculum. The key is not in the file.

## Where things live

| path | default | what it holds |
|---|---|---|
| config | `~/.config/dojo/settings.toml` | provider, model, editor, active curriculum and per-curriculum settings |
| data | `~/.local/share/dojo` | database, workbench and installed curricula |
| database | `<data>/dojo.db` | one learner, one SQLite database |
| workbench | `<data>/workbench` | per-session working copies and snapshots |
| curricula | `<data>/curricula` | installed curricula (a symlink for a local source) |
| shell rc | `~/.zshrc` / `~/.bashrc` / fish config | the marked `DOJO_API_KEY` block |

`XDG_CONFIG_HOME` and `XDG_DATA_HOME` are respected when the dojo-specific variables are
not set. Every path can be redirected, which is how the tests and isolated profiles work:

| variable | overrides |
|---|---|
| `DOJO_CONFIG_DIR` | the settings directory |
| `DOJO_DATA_DIR` | the data directory |
| `DOJO_DB_PATH` | the database file |
| `DOJO_WORKBENCH_DIR` | the workbench directory |
| `DOJO_CURRICULA_DIR` | installed curricula |
| `DOJO_EDITOR` | `[editor].command` for one shell |
| `DOJO_API_KEY` | the single provider key |
| `DOJO_NO_SETUP` | set to `1` to skip the setup wizard |

## `settings.toml`

```toml
[editor]
command = "code --wait"

[llm]
provider = "deepseek"          # deepseek | openai | anthropic | mock
model = "deepseek-chat"
# base_url = "http://localhost:8080/v1"   # optional

[models]
# tutor = "deepseek-chat"      # optional per-role override
# teacher = "deepseek-chat"
# reviewer = "deepseek-reasoner"
# auditor = "deepseek-chat"

[study]
curriculum = "neetcode-150"    # written by enroll/progress selection
warmup_budget = 2

[curricula."neetcode-150".reviewer]
# model = "deepseek-reasoner"  # read by the curriculum's A2A reviewer
```

`dojo settings` opens this file; dojo writes it atomically during setup and when the
active curriculum changes. `[curricula.<id>]` tables are preserved without interpretation
so a curriculum's own agent can read its settings from the same file.

## Providers and models

| provider | default model | wire |
|---|---|---|
| `deepseek` | `deepseek-chat` | OpenAI-compatible |
| `openai` | `gpt-4.1-mini` | OpenAI |
| `anthropic` | `claude-sonnet-4-5` | Anthropic Messages |
| `mock` | `mock` | offline, deterministic, no key |

The provider is global. `model` is the default for every role; `[models]` can override
`tutor`, `teacher`, `reviewer` and `auditor` independently. A curriculum's capability
names a **role key** from `[models]`, never a vendor model name; the engine owns the
provider and key. An optional `base_url` points at a local or compatible server.

`mock` is useful for trying the full UI and test suite offline. It returns deterministic
text; it is not a substitute for a real model.

## The API key

The only key is `DOJO_API_KEY`. The first-run wizard writes it into a marked block in
your shell rc, never into `settings.toml`. There is no username and no per-provider key.
A curriculum's MCP server does not receive it. A curriculum's A2A reviewer reads the same
config and environment read-only; a remote agent may have its own credentials, but dojo
does not send this key.

When the settings file exists with a live provider but the key is missing, setup asks for
the key alone and leaves the file unchanged. Outside a terminal, setup never prompts;
`--no-setup` or `DOJO_NO_SETUP=1` skips it and the command fails with an actionable error
instead of guessing.

## Editor

`open` launches `[editor].command`. `DOJO_EDITOR` overrides it for one shell. `$EDITOR` and
`$VISUAL` are deliberately not read, so dojo does not guess an editor you did not choose.
Examples:

```toml
[editor]
command = "code --wait"
# command = "zed"
# command = "nvim"
```

## Data and backups

Your attempts, cards, snapshots, installed curricula and workbench are under
`~/.local/share/dojo`. The database is a normal SQLite file. To back up everything, copy
the data directory while dojo is not running:

```bash
cp -a ~/.local/share/dojo ~/dojo-backup-$(date +%Y%m%d)
```

Settings are separate; copy `~/.config/dojo` too if you want to preserve them. Removing
the data directory starts a fresh learner with no history. The schema migrates forward
automatically; do not point a newer dojo at an older database and expect a downgrade.

## Troubleshooting

- **“DOJO_API_KEY is not set”** — open a new terminal after setup, or export the key in
  the current shell. `mock` needs no key.
- **Setup does not prompt** — it only prompts in a TTY. Use `--no-setup` for scripts and
  provide the config/key yourself.
- **The editor did not open** — set `[editor].command` or `DOJO_EDITOR`; `open` is the only
  command that launches it.
- **A curriculum cannot enroll** — enrollment starts its MCP server and, for A2A, probes
  the reviewer card. Check the path, the server command and the reviewer URL.
- **I lost my history** — restore the data backup. There is no cloud sync and no recovery
  service.
