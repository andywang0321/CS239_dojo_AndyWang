"""User configuration, as a value.

API keys never live here; they come from the environment. The settings file is opened by
`dojo settings` and edited by hand.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from dojo.domain.ids import CurriculumId


@dataclass(frozen=True, slots=True)
class Settings:
    editor: str | None = None
    provider: str = "deepseek"
    model: str = "deepseek-chat"
    base_url: str | None = None
    models: Mapping[str, str] = field(default_factory=dict)
    active_curriculum: CurriculumId | None = None
    warmup_budget: int = 2


DEFAULT_SETTINGS = Settings(
    models={
        "tutor": "deepseek-chat",
        "teacher": "deepseek-chat",
        "reviewer": "deepseek-chat",
        "auditor": "deepseek-chat",
    }
)
