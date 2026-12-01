"""Per-task state shared between the agent loop and the harness modules."""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from pathlib import Path

_IGNORED_PARTS = {"__pycache__", ".pytest_cache"}


@dataclass
class Step:
    turn: int
    action: dict
    observation: str
    tokens: int
    # What the model actually said, if its adapter reports it (see runtime.models.Model).
    reply: str | list | None = None


@dataclass
class State:
    task_id: str
    prompt: str
    workdir: Path
    original: dict[str, str]
    history: list[Step] = field(default_factory=list)
    turn: int = 0
    tokens: int = 0
    # Scratch space harness modules may use to remember things across turns.
    notes: dict = field(default_factory=dict)

    def current_files(self) -> dict[str, str]:
        return snapshot(self.workdir)

    def changed_files(self) -> list[str]:
        current = self.current_files()
        names = set(current) | set(self.original)
        return sorted(n for n in names if current.get(n) != self.original.get(n))

    def diff(self) -> str:
        current = self.current_files()
        lines: list[str] = []
        for name in self.changed_files():
            lines.extend(
                difflib.unified_diff(
                    self.original.get(name, "").splitlines(keepends=True),
                    current.get(name, "").splitlines(keepends=True),
                    fromfile=f"a/{name}",
                    tofile=f"b/{name}",
                )
            )
        return "".join(lines)


def snapshot(root: Path) -> dict[str, str]:
    """Map every file under root (relative POSIX path) to its text content."""
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and not _IGNORED_PARTS.intersection(path.parts):
            files[path.relative_to(root).as_posix()] = path.read_text(errors="replace")
    return files
