"""``dojo settings``: create the config file and open it in the user's editor."""

from dojo.adapters.editor import EditorUnavailable
from dojo.app.settings import open_settings
from dojo.runtime.compose import Context


def run(context: Context) -> int:
    try:
        file = open_settings(context.settings_store, context.editor, context.settings)
    except EditorUnavailable as exc:
        print(f"No editor opened: {exc}")
        print(f"Settings file: {context.settings_store.path()}")
        print("Set [editor].command in settings.toml, or export DOJO_EDITOR for one shell.")
        return 0
    print(f"Settings file: {file.path}")
    return 0
