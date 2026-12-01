# Experiments

Real-model runs, in the order they were done. Every number here comes from a run in
this repo; the commands to reproduce each one are included.

## 1. The toy tasks are saturated

The seed harness on all 12 tasks, one run each:

| Agent model | Solved | Mean tokens/task | Turns wasted on unparseable replies |
|---|---|---|---|
| claude-haiku-5-5 | 12/12 | 2,490 | 18 of 71 (25%) |
| claude-haiku-4-5 | 12/12 | 3,004 | 6 of 75 (8%) |

Both models solve every task even with the naive seed harness, so an accuracy
objective has nothing to fix. The paper's seed scored 5% on SWE-bench Lite; harness
gains show up where the seed fails, and these tasks are too easy for that.

The traces still show a real harness bug. When Haiku 5.5 finished, it usually wrote a
plain-English summary instead of `{"tool": "finish"}`. The seed harness answered
`ERROR: unknown tool 'invalid'`, which costs a turn. In one run the agent then sent
eight empty replies in a row and hit the turn limit after the fix was already written.

## 2. Optimizing for cost

Because accuracy was saturated, the loop gained a cost objective
(`--objective cost`): diagnose wasted turns in successful runs too, and require a
patch to lower mean tokens per task without losing a passing run.

```bash
python -m evolve.loop --agent-model claude-haiku-5-5 --optimizer-model claude-opus-5-5 \
    --objective cost --repeats 2 --workers 4 --rounds 3 --run-name haiku55-cost-1
```

Diagnosis found the right problem every round (`waste:invalid_action -> actions`), and
Opus 5.5 proposed sensible patches: a clear error that shows the expected format, plus
recovery of a JSON action embedded in prose. The gate, scoring on 8 validation runs,
rejected all three:

| Round | Gate result | Mean tokens/task on val (seed: 1,735) |
|---|---|---|
| 1 | rejected: not cheaper | 2,194 |
| 2 | rejected: not cheaper | 1,844 |
| 3 | rejected: not cheaper | 1,935 |

The same run also scored the *unchanged* seed harness twice on the held-out split:
2,152 and 2,887 tokens/task. Nothing had been accepted, so that 34% gap is pure noise.

## 3. Measuring properly

All 12 tasks, three runs each (36 runs per harness):

```bash
python scripts/compare_harnesses.py claude-haiku-5-5 3 \
    seed=runs/haiku55-cost-1/harness_v0 \
    patch_r1=runs/haiku55-cost-1/candidate_r1 \
    patch_r3=runs/haiku55-cost-1/candidate_r3
```

| Harness | Solved | Mean tokens/task | Spread across the 3 passes | Wasted turns | Turn-limit hits |
|---|---|---|---|---|---|
| Seed | 35/36 | 1,955 | 1,819 – 2,105 | 29 | 1 |
| Opus patch, round 1 | 36/36 | 1,850 (−5%) | 1,694 – 2,045 | 17 | 0 |
| Opus patch, round 3 | 36/36 | 1,805 (−8%) | 1,733 – 1,873 | 14 (−52%) | 0 |

The round 3 patch is in
[`examples/patches/actions_recover_invalid_opus.py`](../examples/patches/actions_recover_invalid_opus.py).

## What this shows

- **The gate was right in principle and wrong in practice.** It rejected patches that,
  measured over 36 runs, halve wasted turns and cut tokens by 5–8%. With 8 runs, noise
  between passes of the *same* harness is as large as the effect being measured.
- **Gate on a less noisy metric, or run more samples.** Wasted turns are counted
  directly and moved by half. Mean tokens move by single digits and are noisy. A gate
  needs enough runs to detect the effect size you care about.
- **The editable surface sets the ceiling.** The remaining waste is about one turn per
  affected run: the agent writes a summary, the harness asks for JSON, then it finishes.
  The cleanest fix would treat a prose reply after an edit as "finish", but that
  decision lives in `runtime/agent.py`, which the optimizer is not allowed to edit.
- **Small samples.** These runs use 12 toy tasks and one agent model. They show the
  mechanics and the pitfalls, not a general result.
