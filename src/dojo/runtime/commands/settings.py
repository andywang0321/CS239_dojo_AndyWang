"""``dojo settings``: create the config file and open it in the user's editor."""

from dojo.adapters.editor import EditorUnavailable
from dojo.app.settings import open_settings
from dojo.runtime.compose import Context
from dojo.ui import render


def run(context: Context) -> int:
    try:
        file = open_settings(context.settings_store, context.editor, context.settings)
    except EditorUnavailable as exc:
        render.errors(
            [
                f"no editor opened: {exc}",
                f"settings file: {context.settings_store.path()}",
                "set [editor].command in settings.toml, or export DOJO_EDITOR for one shell",
            ]
        )
        return 0
    render.message(f"Settings file: {file.path}", title="settings")
    return 0
