"""Task loading and grading.

Each task lives in ``tasks/<id>/`` with:

- ``task.json``: the prompt shown to the agent and the module under repair
- ``repo/``: the buggy code the agent works on (copied into a fresh workspace)
- ``hidden_tests/``: tests the agent never sees; only the grader runs them
- ``fix/``: a reference fix, used by the offline demo model and never by the harness
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

TASKS_DIR = Path(__file__).resolve().parent.parent / "tasks"


@dataclass(frozen=True)
class Task:
    id: str
    prompt: str
    module: str
    root: Path

    @property
    def repo(self) -> Path:
        return self.root / "repo"

    @property
    def hidden_tests(self) -> Path:
        return self.root / "hidden_tests"

    @property
    def fix(self) -> Path:
        return self.root / "fix"


def load_task(task_id: str, tasks_dir: Path = TASKS_DIR) -> Task:
    root = tasks_dir / task_id
    meta = json.loads((root / "task.json").read_text())
    return Task(id=task_id, prompt=meta["prompt"], module=meta["module"], root=root)


def load_split(name: str, tasks_dir: Path = TASKS_DIR) -> list[Task]:
    splits = json.loads((tasks_dir / "splits.json").read_text())
    return [load_task(task_id, tasks_dir) for task_id in splits[name]]


def grade(task: Task, workdir: Path, timeout: int = 60) -> bool:
    """Run the hidden tests against a copy of the agent's workspace.

    Grading happens in a separate copy so nothing the agent wrote can see or alter
    the hidden tests, and the hidden tests never leak back into the workspace.
    """
    with tempfile.TemporaryDirectory() as tmp:
        grading_dir = Path(tmp)
        shutil.copytree(workdir, grading_dir, dirs_exist_ok=True)
        shutil.copytree(task.hidden_tests, grading_dir / "_hidden_tests")
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "_hidden_tests"],
                cwd=grading_dir,
                capture_output=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return False
        return result.returncode == 0
