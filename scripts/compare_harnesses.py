"""Compare harness versions on all 12 tasks with repeats; report tokens, waste and spread.

    python scripts/compare_harnesses.py claude-haiku-5-5 3 \
        seed=harness patch=runs/<run>/candidate_r3

Needs ANTHROPIC_API_KEY. Writes runs/compare_results.json.
"""

import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from evolve.gate import evaluate  # noqa: E402
from runtime.models import AnthropicModel  # noqa: E402
from runtime.tasks import load_split  # noqa: E402

agent = sys.argv[1]
repeats = int(sys.argv[2])
harnesses = {name: Path(path) for name, path in (a.split("=") for a in sys.argv[3:])}
tasks = [t for s in ("dev", "val", "test") for t in load_split(s)]

results = {}
(Path(__file__).resolve().parent.parent / "runs").mkdir(exist_ok=True)
for name, path in harnesses.items():
    score, traces = evaluate(
        path, tasks, lambda t: AnthropicModel(model=agent), repeats=repeats, workers=6
    )
    tokens = [t.tokens for t in traces]
    wasted = [sum(s["observation"].startswith("ERROR") for s in t.steps) for t in traces]
    # Mean tokens of each full pass over the 12 tasks, to show run-to-run spread.
    per_pass = [statistics.mean(tokens[i::repeats]) for i in range(repeats)]
    results[name] = {
        "resolved": f"{score.resolved}/{score.total}",
        "mean_tokens": round(statistics.mean(tokens)),
        "pass_means": [round(x) for x in per_pass],
        "mean_turns": round(statistics.mean(t.turns for t in traces), 2),
        "wasted_turns": sum(wasted),
        "runs_with_waste": sum(w > 0 for w in wasted),
        "turn_limit_hits": sum(t.exit_reason == "turn_limit" for t in traces),
    }
    print(name, json.dumps(results[name]), flush=True)

Path(__file__).resolve().parent.parent / "runs" / "compare_results.json".write_text(
    json.dumps(results, indent=2)
)
