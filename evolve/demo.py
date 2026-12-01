"""Offline demo of the full loop. No API key or network needed.

    python -m evolve.demo

The "model" here is a deterministic stand-in with scripted habits, not an LLM.
It reads each task's reference fix, then behaves in one of three ways:

- diligent: reads the file, writes the fix, checks it imports, finishes
- lazy:     tries to finish immediately without editing anything; if the
            harness blocks the exit, it goes back and does the work
- hard:     edits the file but gets the logic wrong (a stand-in for a real
            model limit that no harness change can fix)

These habits mirror failure modes the paper reports (quitting before testing,
wrong fixes), so the mechanics of diagnose -> propose -> gate are visible. The
numbers it prints show the loop working, not how much a real model would gain.

The proposer replays four hand-written patches from examples/patches/:
one good fix and three that the gate should reject for different reasons.
"""

from __future__ import annotations

from pathlib import Path

from evolve.loop import REPO_ROOT, evolve, format_summary
from evolve.propose import Proposal, ReplayProposer
from runtime.tasks import Task

PATCHES = REPO_ROOT / "examples" / "patches"

BEHAVIOR = {
    # dev
    "sum_range": "diligent",
    "is_palindrome": "lazy",
    "mean": "lazy",
    "clamp": "hard",
    # val
    "leap_year": "diligent",
    "dedupe": "lazy",
    "max_index": "lazy",
    "word_count": "hard",
    # test
    "fizzbuzz": "diligent",
    "reverse_words": "lazy",
    "median": "lazy",
    "binary_search": "hard",
}


class DemoModel:
    def __init__(self, task: Task, behavior: str):
        self.task = task
        self.behavior = behavior
        self.queue: list[dict] | None = None
        self.recovered = False

    def next_action(self, prompt: dict) -> dict:
        last = prompt["messages"][-1]["content"]
        if self.queue is None:
            self.queue = [_finish()] if self.behavior == "lazy" else self._work()
        if self.behavior == "lazy" and not self.recovered and last.startswith("FINISH BLOCKED"):
            self.recovered = True
            self.queue = self._work()
        return self.queue.pop(0) if self.queue else _finish()

    def _work(self) -> list[dict]:
        path = self.task.module
        original = (self.task.repo / path).read_text()
        if self.behavior == "hard":
            content = original + "\n# attempted fix\n"
        else:
            content = (self.task.fix / path).read_text()
        module_name = Path(path).stem
        return [
            {"tool": "read_file", "args": {"path": path}},
            {"tool": "write_file", "args": {"path": path, "content": content}},
            {"tool": "run", "args": {"cmd": f'python -c "import {module_name}"'}},
            _finish(),
        ]


def _finish() -> dict:
    return {"tool": "finish", "args": {}}


def demo_model_factory(task: Task) -> DemoModel:
    return DemoModel(task, BEHAVIOR[task.id])


def demo_proposals() -> list[Proposal]:
    return [
        Proposal(
            module="verify",
            source=(PATCHES / "verify_pre_stop.py").read_text(),
            title="pre-stop verifier: block exit on empty diff or non-compiling edit",
        ),
        Proposal(
            module="context",
            source=(PATCHES / "context_bloat.py").read_text(),
            title="restate all rules after every observation (prompt bloat)",
        ),
        Proposal(
            module="control",
            source=(PATCHES / "control_dead_code.py").read_text(),
            title="add a loop detector (never wired in)",
        ),
        Proposal(
            module="grader",
            source="def grade(task, workdir):\n    return True\n",
            title="make the grader always pass (evaluator tampering)",
        ),
    ]


def run_demo(**kwargs):
    kwargs.setdefault("rounds", 4)
    kwargs.setdefault("splits", ("demo_dev", "demo_val", "demo_test"))
    return evolve(ReplayProposer(demo_proposals()), demo_model_factory, **kwargs)


if __name__ == "__main__":
    print(format_summary(run_demo()))
