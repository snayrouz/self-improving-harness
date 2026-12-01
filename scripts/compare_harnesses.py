"""Compare harness versions on all 12 tasks with repeats, paired by task.

    python scripts/compare_harnesses.py claude-haiku-5-5 5 \\
        baseline=harness candidate=runs/<run>/candidate_r3

The first harness is the baseline. Every other harness is compared with it task by task:
for each task, the mean over repeats, then the difference from the baseline. The p-value
is an exact two-sided sign-flip permutation test on those 12 paired differences: how often
randomly flipping the signs gives a mean difference at least as large as the real one.

Needs ANTHROPIC_API_KEY. Writes runs/compare/<name>.jsonl (every run) and summary.json.
"""

import itertools
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from evolve.gate import evaluate  # noqa: E402
from runtime.models import AnthropicModel  # noqa: E402
from runtime.tasks import load_split  # noqa: E402

OUT = ROOT / "runs" / "compare"


def wasted(trace) -> int:
    return sum(step["observation"].startswith("ERROR") for step in trace.steps)


def per_task_means(traces, metric) -> dict[str, float]:
    by_task: dict[str, list[float]] = {}
    for trace in traces:
        by_task.setdefault(trace.task_id, []).append(metric(trace))
    return {task: statistics.mean(values) for task, values in by_task.items()}


def sign_flip_p(diffs: list[float]) -> float:
    """Exact two-sided permutation p-value for the mean of paired differences."""
    observed = abs(statistics.mean(diffs))
    hits = total = 0
    for signs in itertools.product((1, -1), repeat=len(diffs)):
        total += 1
        if abs(statistics.mean(s * d for s, d in zip(signs, diffs, strict=True))) >= observed:
            hits += 1
    return hits / total


def summarize(traces) -> dict:
    tokens = [t.tokens for t in traces]
    waste = [wasted(t) for t in traces]
    return {
        "runs": len(traces),
        "resolved": sum(t.resolved for t in traces),
        "mean_tokens": round(statistics.mean(tokens)),
        "median_tokens": round(statistics.median(tokens)),
        "wasted_turns": sum(waste),
        "runs_with_waste": sum(w > 0 for w in waste),
        "max_wasted_in_one_run": max(waste),
        "turn_limit_hits": sum(t.exit_reason == "turn_limit" for t in traces),
        "harness_errors": sum(t.exit_reason.startswith("harness_error") for t in traces),
    }


def compare(base, other) -> dict:
    result = {}
    for name, metric in (("tokens", lambda t: t.tokens), ("wasted_turns", wasted)):
        a, b = per_task_means(base, metric), per_task_means(other, metric)
        diffs = [b[task] - a[task] for task in sorted(a)]
        result[name] = {
            "mean_paired_diff": round(statistics.mean(diffs), 2),
            "tasks_better": sum(d < 0 for d in diffs),
            "tasks_worse": sum(d > 0 for d in diffs),
            "p_value": round(sign_flip_p(diffs), 4),
        }
    return result


def main() -> None:
    agent, repeats = sys.argv[1], int(sys.argv[2])
    harnesses = dict(arg.split("=", 1) for arg in sys.argv[3:])
    tasks = [t for split in ("dev", "val", "test") for t in load_split(split)]
    OUT.mkdir(parents=True, exist_ok=True)

    traces = {}
    for name, path in harnesses.items():
        _, runs = evaluate(
            Path(path), tasks, lambda t: AnthropicModel(model=agent), repeats=repeats, workers=6
        )
        traces[name] = runs
        (OUT / f"{name}.jsonl").write_text(
            "".join(json.dumps(r.to_dict(), default=str) + "\n" for r in runs)
        )
        print(name, json.dumps(summarize(runs)), flush=True)

    baseline = next(iter(traces))
    summary = {
        "agent": agent,
        "repeats": repeats,
        "harnesses": {n: summarize(r) for n, r in traces.items()},
        "vs_baseline": {
            n: compare(traces[baseline], r) for n, r in traces.items() if n != baseline
        },
    }
    for name, stats in summary["vs_baseline"].items():
        print(f"{name} vs {baseline}: {json.dumps(stats)}")
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
