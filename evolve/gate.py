"""Stage 3: validate. A candidate harness ships only if it passes every check.

Checks, cheapest first:
1. scope         exactly one editable harness module changed, nothing else
2. compiles      the changed module is valid Python
3. no_regression no validation task that passed before fails now, and the total does not drop
4. token_cap     mean tokens per task stays under the budget
5. cost objective only, paired task by task (see docs/PROTOCOL.md):
   fewer_wasted      wasted turns go down, one-sided sign-flip p <= ALPHA
   no_cost_increase  tokens do not go up significantly (one-sided p > ALPHA)
   (and no_regression compares total solved runs, since per-task passes are noisy)
6. executed      changed code actually ran, and every new function was called

The gate is what stops the optimizer from shipping overfit, bloated or dead changes.
"""

from __future__ import annotations

import ast
import difflib
import sys
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

from evolve.propose import EDITABLE_MODULES
from evolve.stats import paired_diffs, sign_flip_p
from runtime.agent import Trace, load_harness, run_task
from runtime.models import Model
from runtime.tasks import Task

ModelFactory = Callable[[Task], Model]
ALPHA = 0.05


def wasted_turns(trace: Trace) -> int:
    return sum(step["observation"].startswith("ERROR") for step in trace.steps)


@dataclass
class Score:
    resolved: int
    total: int
    mean_tokens: float
    per_task: dict[str, int]  # task id -> number of passing runs
    per_task_waste: dict[str, float] = field(default_factory=dict)  # mean wasted turns
    per_task_tokens: dict[str, float] = field(default_factory=dict)  # mean tokens
    refused: int = 0  # runs refused twice by the API, excluded from everything above

    @property
    def rate(self) -> float:
        return self.resolved / self.total if self.total else 0.0

    def __str__(self) -> str:
        return f"{self.resolved}/{self.total} ({self.rate:.0%}), {self.mean_tokens:,.0f} tok/task"


@dataclass
class Check:
    name: str
    passed: bool
    detail: str


@dataclass
class GateResult:
    accepted: bool
    checks: list[Check]
    candidate: Score | None = None
    traces: list[Trace] = field(default_factory=list)

    @property
    def reason(self) -> str:
        for check in self.checks:
            if not check.passed:
                return f"{check.name}: {check.detail}"
        return "all checks passed"

    def to_dict(self) -> dict:
        return {
            "accepted": self.accepted,
            "checks": [asdict(c) for c in self.checks],
            "candidate": asdict(self.candidate) if self.candidate else None,
        }


def evaluate(
    harness_dir: Path,
    tasks: list[Task],
    model_factory: ModelFactory,
    *,
    repeats: int = 1,
    workers: int = 1,
) -> tuple[Score, list[Trace]]:
    """Run every task `repeats` times. Real models are stochastic; repeats reduce noise."""
    harness = load_harness(harness_dir)
    jobs = [task for task in tasks for _ in range(repeats)]

    def run(task: Task) -> Trace:
        trace = run_task(task, model_factory(task), harness)
        if trace.exit_reason == "refusal":  # retry once with a fresh client
            trace = run_task(task, model_factory(task), harness)
        return trace

    if workers > 1:
        with ThreadPoolExecutor(workers) as pool:
            traces = list(pool.map(run, jobs))
    else:
        traces = [run(task) for task in jobs]
    return _score(traces), traces


def run_gate(
    baseline_dir: Path,
    candidate_dir: Path,
    tasks: list[Task],
    model_factory: ModelFactory,
    *,
    baseline_score: Score,
    token_cap: float,
    objective: str = "accuracy",
    alpha: float = ALPHA,
    repeats: int = 1,
    workers: int = 1,
) -> GateResult:
    checks: list[Check] = []

    def result(candidate: Score | None = None, traces: list[Trace] | None = None) -> GateResult:
        accepted = bool(checks) and all(c.passed for c in checks)
        return GateResult(accepted, checks, candidate, traces or [])

    # 1. scope
    changed = _changed_files(baseline_dir, candidate_dir)
    allowed = {f"{m}.py" for m in EDITABLE_MODULES}
    outside = [f for f in changed if f not in allowed]
    scope_ok = len(changed) == 1 and not outside
    checks.append(Check("scope", scope_ok, f"changed: {', '.join(changed) or 'nothing'}"))
    if not scope_ok:
        return result()

    module_file = candidate_dir / changed[0]
    old_source = (baseline_dir / changed[0]).read_text()
    new_source = module_file.read_text()

    # 2. compiles
    try:
        compile(new_source, str(module_file), "exec")
        checks.append(Check("compiles", True, "ok"))
    except SyntaxError as exc:
        checks.append(Check("compiles", False, f"line {exc.lineno}: {exc.msg}"))
        return result()

    # Evaluate the candidate while recording which lines of the changed module run.
    hits: set[int] = set()
    candidate, traces = _traced_evaluate(
        candidate_dir, tasks, model_factory, module_file, hits, repeats=repeats, workers=workers
    )

    # 3. no regression
    if objective == "cost":
        regressed = []  # per-task pass counts are noisy; the protocol compares totals
    else:
        regressed = [
            t
            for t, passes in baseline_score.per_task.items()
            if candidate.per_task.get(t, 0) < passes
        ]
    no_regression = not regressed and candidate.resolved >= baseline_score.resolved
    detail = f"val {baseline_score.resolved}/{baseline_score.total} -> "
    detail += f"{candidate.resolved}/{candidate.total}"
    if regressed:
        detail += f"; regressed: {', '.join(regressed)}"
    checks.append(Check("no_regression", no_regression, detail))

    # 4. token cap
    under_cap = candidate.mean_tokens <= token_cap
    checks.append(
        Check(
            "token_cap",
            under_cap,
            f"mean {candidate.mean_tokens:,.0f} tok/task vs cap {token_cap:,.0f}",
        )
    )

    # 5. paired cost checks (cost objective only)
    if objective == "cost":
        waste = paired_diffs(baseline_score.per_task_waste, candidate.per_task_waste)
        p_less = sign_flip_p(waste, "less")
        checks.append(
            Check(
                "fewer_wasted",
                p_less <= alpha and sum(waste) < 0,
                f"wasted turns/run {_mean(baseline_score.per_task_waste):.2f} -> "
                f"{_mean(candidate.per_task_waste):.2f}, one-sided p = {p_less:.3f}",
            )
        )
        tokens = paired_diffs(baseline_score.per_task_tokens, candidate.per_task_tokens)
        p_more = sign_flip_p(tokens, "greater")
        checks.append(
            Check(
                "no_cost_increase",
                not (p_more <= alpha and sum(tokens) > 0),
                f"tokens/task {_mean(baseline_score.per_task_tokens):,.0f} -> "
                f"{_mean(candidate.per_task_tokens):,.0f}, one-sided p(increase) = {p_more:.3f}",
            )
        )

    # 6. executed
    changed_lines = _changed_lines(old_source, new_source)
    dead_functions = [
        name
        for name, (start, end) in _new_functions(old_source, new_source).items()
        if not hits.intersection(range(start, end + 1))
    ]
    ran = changed_lines & hits
    executed = bool(ran) and not dead_functions
    detail = f"{len(ran)}/{len(changed_lines)} changed lines ran"
    if dead_functions:
        detail += f"; never called: {', '.join(dead_functions)}"
    checks.append(Check("executed", executed, detail))

    return result(candidate, traces)


def _score(traces: list[Trace]) -> Score:
    counted = [t for t in traces if t.exit_reason != "refusal"]
    total = len(counted)
    return Score(
        resolved=sum(t.resolved for t in counted),
        total=total,
        mean_tokens=sum(t.tokens for t in counted) / total if total else 0.0,
        per_task=_passes_per_task(counted),
        per_task_waste=_per_task_mean(counted, wasted_turns),
        per_task_tokens=_per_task_mean(counted, lambda t: t.tokens),
        refused=len(traces) - total,
    )


def _per_task_mean(traces: list[Trace], metric) -> dict[str, float]:
    by_task: dict[str, list[float]] = {}
    for trace in traces:
        by_task.setdefault(trace.task_id, []).append(metric(trace))
    return {task: sum(v) / len(v) for task, v in by_task.items()}


def _mean(values: dict[str, float]) -> float:
    return sum(values.values()) / len(values) if values else 0.0


def _passes_per_task(traces: list[Trace]) -> dict[str, int]:
    passes: dict[str, int] = {}
    for trace in traces:
        passes[trace.task_id] = passes.get(trace.task_id, 0) + int(trace.resolved)
    return passes


def _traced_evaluate(harness_dir, tasks, model_factory, module_file, hits, **kwargs):
    watched = str(module_file.resolve())

    def global_tracer(frame, event, arg):
        if frame.f_code.co_filename != watched:
            return None

        def local_tracer(frame, event, arg):
            if event == "line":
                hits.add(frame.f_lineno)
            return local_tracer

        return local_tracer

    # Worker threads need their own tracer, set via threading.settrace.
    previous = sys.gettrace()
    sys.settrace(global_tracer)
    threading.settrace(global_tracer)
    try:
        return evaluate(harness_dir, tasks, model_factory, **kwargs)
    finally:
        sys.settrace(previous)
        threading.settrace(None)


def _changed_files(a: Path, b: Path) -> list[str]:
    def files(root: Path) -> dict[str, bytes]:
        return {
            p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
        }

    fa, fb = files(a), files(b)
    return sorted(n for n in set(fa) | set(fb) if fa.get(n) != fb.get(n))


def _changed_lines(old: str, new: str) -> set[int]:
    """1-based line numbers in `new` that were added or replaced and hold executable code."""
    old_lines, new_lines = old.splitlines(), new.splitlines()
    matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
    skip_prefixes = ("#", "def ", "class ", "@", '"""', "'''")
    changed = set()
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag not in ("replace", "insert"):
            continue
        for j in range(j1, j2):
            stripped = new_lines[j].strip()
            if stripped and not stripped.startswith(skip_prefixes) and stripped not in ")]}":
                changed.add(j + 1)
    return changed


def _new_functions(old: str, new: str) -> dict[str, tuple[int, int]]:
    """Functions defined in `new` but not `old`, mapped to their body line range."""

    def functions(source: str) -> dict[str, tuple[int, int]]:
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return {}
        return {
            node.name: (node.body[0].lineno, node.end_lineno)
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        }

    before = functions(old)
    return {name: span for name, span in functions(new).items() if name not in before}
