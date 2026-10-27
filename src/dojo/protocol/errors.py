"""The errors a static manifest check collects. Validation never stops at the first
problem: each rule appends to a report and the loader raises once at the end."""

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ManifestError:
    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


class ManifestErrors(Exception):
    def __init__(self, errors: list[ManifestError]) -> None:
        self.errors = list(errors)
        super().__init__(str(self))

    def __str__(self) -> str:
        return "\n".join(str(error) for error in self.errors)


@dataclass
class Report:
    source: Path
    errors: list[ManifestError] = field(default_factory=list)

    def add(self, locator: str, message: str) -> None:
        self.errors.append(ManifestError(f"{self.source}:{locator}", message))
