"""The inner loop: one frozen model, one harness, one task.

Each turn the harness decides what the model sees (context), whether to keep going
(control), what an action does (actions), and whether the agent may stop (verify).
"""

from __future__ import annotations

import importlib.util
import itertools
import json
import shutil
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from types import SimpleNamespace

from runtime.models import Model
from runtime.state import State, Step, snapshot
from runtime.tasks import Task, grade

HARNESS_MODULES = ("context", "control", "actions", "verify")
_load_counter = itertools.count()


@dataclass
class Trace:
    task_id: str
    harness: str
    exit_reason: str
    resolved: bool
    turns: int
    tokens: int
    diff: str
    steps: list[dict]

    def to_dict(self) -> dict:
        return asdict(self)


def load_harness(harness_dir: Path) -> SimpleNamespace:
    """Import the four harness modules from a directory under fresh module names.

    Candidate harnesses live in their own directories, so loading by path lets us
    evaluate several versions side by side in one process.
    """
    harness_dir = harness_dir.resolve()
    tag = next(_load_counter)
    modules = {}
    for name in HARNESS_MODULES:
        path = harness_dir / f"{name}.py"
        spec = importlib.util.spec_from_file_location(f"_harness_{tag}_{name}", str(path))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        modules[name] = module
    return SimpleNamespace(name=harness_dir.name, **modules)


def _wants_to_finish(harness: SimpleNamespace, action: dict, state: State) -> bool:
    """An explicit finish, or whatever the harness's optional control hook treats as one."""
    if action.get("tool") == "finish":
        return True
    hook = getattr(harness.control, "treat_as_finish", None)
    return bool(hook and hook(action, state))


def estimate_tokens(obj: object) -> int:
    """Rough token count (about 4 characters per token). Consistent across models."""
    text = obj if isinstance(obj, str) else json.dumps(obj)
    return max(1, len(text) // 4)


def run_task(task: Task, model: Model, harness: SimpleNamespace) -> Trace:
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp) / "repo"
        shutil.copytree(task.repo, workdir)
        state = State(
            task_id=task.id, prompt=task.prompt, workdir=workdir, original=snapshot(workdir)
        )
        exit_reason = "turn_limit"
        try:
            while harness.control.should_continue(state):
                prompt = harness.context.build_prompt(state)
                action = model.next_action(prompt)
                reply = getattr(model, "last_reply", None)
                tokens = estimate_tokens(prompt) + estimate_tokens(action)
                state.tokens += tokens

                if action.get("tool") == "refusal":
                    observation = "the API refused to respond"
                    state.history.append(Step(state.turn, action, observation, tokens, reply))
                    state.turn += 1
                    exit_reason = "refusal"
                    break

                if _wants_to_finish(harness, action, state):
                    allowed, reason = harness.verify.pre_stop_check(state)
                    if allowed:
                        state.history.append(Step(state.turn, action, "finished", tokens, reply))
                        state.turn += 1
                        exit_reason = "finished"
                        break
                    observation = f"FINISH BLOCKED: {reason}"
                else:
                    observation = harness.actions.execute(action, state)

                state.history.append(Step(state.turn, action, observation, tokens, reply))
                state.turn += 1
        except Exception as exc:  # a broken candidate harness must not crash evaluation
            exit_reason = f"harness_error: {type(exc).__name__}: {exc}"

        return Trace(
            task_id=task.id,
            harness=harness.name,
            exit_reason=exit_reason,
            resolved=grade(task, workdir),
            turns=state.turn,
            tokens=state.tokens,
            diff=state.diff(),
            steps=[asdict(step) for step in state.history],
        )
