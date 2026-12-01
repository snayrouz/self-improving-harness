"""The outer loop: diagnose -> propose -> validate -> deploy, one module at a time.

Run with a real model (needs ANTHROPIC_API_KEY and network access):

    python -m evolve.loop --agent-model claude-haiku-5-5 --optimizer-model claude-opus-5-5

With --objective cost, resolved runs that waste turns are diagnosed too, and a patch
must also lower mean tokens per task. Use this when accuracy is already saturated.

Every run writes traces, candidates, accepted harness versions and a JSONL log
of every gate decision to runs/<timestamp>/.
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from evolve.diagnose import Finding, diagnose
from evolve.gate import ModelFactory, Score, evaluate, run_gate
from evolve.propose import LLMProposer, Proposer, ScopeError, materialize
from runtime.tasks import TASKS_DIR, load_split

REPO_ROOT = Path(__file__).resolve().parent.parent
SEED_HARNESS = REPO_ROOT / "harness"


@dataclass
class RoundRecord:
    round: int
    module: str
    title: str
    accepted: bool
    reason: str
    val_before: str
    val_after: str | None


@dataclass
class Summary:
    run_dir: Path
    final_harness: Path
    rounds: list[RoundRecord] = field(default_factory=list)
    seed_test: Score | None = None
    final_test: Score | None = None


def evolve(
    proposer: Proposer,
    model_factory: ModelFactory,
    *,
    rounds: int = 4,
    seed_dir: Path = SEED_HARNESS,
    tasks_dir: Path = TASKS_DIR,
    runs_dir: Path = REPO_ROOT / "runs",
    token_cap_multiplier: float = 2.0,
    objective: str = "accuracy",
    repeats: int = 1,
    test_repeats: int | None = None,
    workers: int = 1,
    splits: tuple[str, str, str] = ("dev", "val", "test"),
    run_name: str | None = None,
    log: Callable[[str], None] = print,
) -> Summary:
    run_dir = runs_dir / (run_name or time.strftime("%Y%m%d-%H%M%S"))
    run_dir.mkdir(parents=True, exist_ok=False)
    version = 0
    current = run_dir / f"harness_v{version}"
    shutil.copytree(seed_dir, current, ignore=shutil.ignore_patterns("__pycache__"))

    dev, val, test = (load_split(s, tasks_dir) for s in splits)
    runs = {"repeats": repeats, "workers": workers}
    val_score, val_traces = evaluate(current, val, model_factory, **runs)
    # The budget is fixed from the seed so it cannot creep up round after round.
    # It is based on what a *successful* run costs: failed runs that quit early are
    # cheap, and averaging them in would punish patches that make the agent do the work.
    token_cap = token_cap_multiplier * _mean_cost_of_success(val_traces)
    log(f"seed harness on val: {val_score}  (token cap {token_cap:,.0f}/task)")

    summary = Summary(run_dir=run_dir, final_harness=current)
    for r in range(1, rounds + 1):
        log(f"\n=== round {r} ===")

        # Stage 1: diagnose on dev.
        dev_score, dev_traces = evaluate(current, dev, model_factory, **runs)
        _write_jsonl(run_dir / f"round{r}_dev_traces.jsonl", [t.to_dict() for t in dev_traces])
        findings = diagnose(dev_traces, include_waste=objective == "cost")
        log(f"dev: {dev_score}")
        for finding in findings:
            log(f"  finding: {_describe(finding)}")
        actionable = next((f for f in findings if f.harness_bug), None)

        # Stage 2: propose.
        proposal = proposer.propose(actionable, current)
        if proposal is None:
            log("no proposal (nothing fixable in the harness); stopping")
            break
        log(f"proposal: [{proposal.module}] {proposal.title}")

        # Stage 3: validate on val.
        try:
            candidate_dir = materialize(proposal, current, run_dir / f"candidate_r{r}")
        except ScopeError as exc:
            record = RoundRecord(
                r, proposal.module, proposal.title, False, f"scope: {exc}", str(val_score), None
            )
            summary.rounds.append(record)
            _append_jsonl(run_dir / "evolution_log.jsonl", record.__dict__)
            log(f"  REJECTED  scope: {exc}")
            continue

        gate = run_gate(
            current,
            candidate_dir,
            val,
            model_factory,
            baseline_score=val_score,
            token_cap=token_cap,
            objective=objective,
            **runs,
        )
        for check in gate.checks:
            log(f"  {'pass' if check.passed else 'FAIL'}  {check.name:<14} {check.detail}")
        record = RoundRecord(
            round=r,
            module=proposal.module,
            title=proposal.title,
            accepted=gate.accepted,
            reason=gate.reason,
            val_before=str(val_score),
            val_after=str(gate.candidate) if gate.candidate else None,
        )
        summary.rounds.append(record)
        _append_jsonl(run_dir / "evolution_log.jsonl", {**record.__dict__, **gate.to_dict()})

        # Stage 4: deploy (or archive the rejected candidate, which stays on disk).
        if gate.accepted:
            version += 1
            current = run_dir / f"harness_v{version}"
            shutil.copytree(candidate_dir, current, ignore=shutil.ignore_patterns("__pycache__"))
            val_score = gate.candidate
            log(f"  ACCEPTED -> harness_v{version}")
        else:
            log(f"  REJECTED  {gate.reason}")

    # Held-out test split: touched only once, at the very end.
    summary.final_harness = current
    test_runs = {"repeats": test_repeats or repeats, "workers": workers}
    summary.seed_test, seed_traces = evaluate(seed_dir, test, model_factory, **test_runs)
    summary.final_test, final_traces = evaluate(current, test, model_factory, **test_runs)
    _write_jsonl(run_dir / "test_seed_traces.jsonl", [t.to_dict() for t in seed_traces])
    _write_jsonl(run_dir / "test_final_traces.jsonl", [t.to_dict() for t in final_traces])
    log(f"\nheld-out test: seed {summary.seed_test}  ->  evolved {summary.final_test}")
    log(f"run saved to {run_dir}")
    return summary


def format_summary(summary: Summary) -> str:
    lines = ["", "round  module    result    reason", "-----  --------  --------  ------"]
    for rec in summary.rounds:
        result = "ACCEPTED" if rec.accepted else "rejected"
        lines.append(f"{rec.round:<5}  {rec.module:<8}  {result:<8}  {rec.reason}")
    if summary.seed_test and summary.final_test:
        lines.append("")
        lines.append(f"held-out test, seed harness:    {summary.seed_test}")
        lines.append(f"held-out test, evolved harness: {summary.final_test}")
    return "\n".join(lines)


def _mean_cost_of_success(traces) -> float:
    resolved = [t.tokens for t in traces if t.resolved] or [t.tokens for t in traces]
    return sum(resolved) / len(resolved) if resolved else 0.0


def _describe(finding: Finding) -> str:
    target = f"-> {finding.module}" if finding.harness_bug else "-> abstain (model limit)"
    return f"{finding.category} x{finding.count} {target}: {', '.join(finding.task_ids)}"


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, default=str) + "\n" for row in rows))


def _append_jsonl(path: Path, row: dict) -> None:
    with path.open("a") as f:
        f.write(json.dumps(row, default=str) + "\n")


def main() -> None:
    from runtime.models import AnthropicModel

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rounds", type=int, default=4)
    parser.add_argument("--agent-model", default=None, help="frozen agent; default HARNESS_MODEL")
    parser.add_argument("--optimizer-model", default=None, help="default HARNESS_MODEL")
    parser.add_argument("--objective", choices=["accuracy", "cost"], default="accuracy")
    parser.add_argument("--repeats", type=int, default=1, help="runs per task, to reduce noise")
    parser.add_argument("--test-repeats", type=int, default=None, help="runs per held-out task")
    parser.add_argument("--seed", type=Path, default=SEED_HARNESS, help="starting harness")
    parser.add_argument("--workers", type=int, default=4, help="tasks run in parallel")
    parser.add_argument("--run-name", default=None)
    args = parser.parse_args()

    optimizer = AnthropicModel(model=args.optimizer_model, max_tokens=8192)
    summary = evolve(
        LLMProposer(optimizer),
        lambda task: AnthropicModel(model=args.agent_model),
        rounds=args.rounds,
        objective=args.objective,
        repeats=args.repeats,
        test_repeats=args.test_repeats,
        seed_dir=args.seed,
        workers=args.workers,
        run_name=args.run_name,
    )
    print(format_summary(summary))


if __name__ == "__main__":
    main()
