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

## 4. Rerun after fixing three harness bugs

A reviewer's questions sent me back to the traces, and they turned up three problems
in my own harness:

1. **Refusals looked like empty replies.** The "eight empty replies in a row" in
   experiment 1 were API responses with `stop_reason: "refusal"` and no content.
   Replaying that conversation gave a refusal 3 times out of 3, and the harness kept
   retrying it until the turn limit. It now ends the run with `exit_reason: "refusal"`.
   I don't know what triggered these refusals on routine bug fixes. They were rare: a
   handful of runs out of several hundred.
2. **History was replayed wrongly.** A reply the harness couldn't parse was replayed to
   the model as `{"tool": "invalid", ...}`, an action it never took. The seed harness
   now replays the model's actual words.
3. **No native tool calling.** The harness asked for JSON written inside the reply text.
   [`examples/harness_native_tools`](../examples/harness_native_tools) uses the API's
   tool-use feature instead, with the standard convention that a reply with no tool
   call means "done" (still subject to the verify check).

Then all five variants ran on all 12 tasks, 5 times each (60 runs per harness), with
Haiku 5.5:

```bash
python scripts/compare_harnesses.py claude-haiku-5-5 5 \
    original=runs/haiku55-cost-1/harness_v0 fixed=harness \
    fixed_opus=<fixed harness + examples/patches/actions_recover_invalid_opus.py> \
    native_explicit=<native harness with the seed's control.py> \
    native=examples/harness_native_tools
```

| Harness | Solved | Mean tokens/task | Median | Wasted turns | Runs with waste | Refusals |
|---|---|---|---|---|---|---|
| Original seed | 59/60 | 1,930 | 1,668 | 29 | 25 | 2 |
| Fixed history replay | 60/60 | 2,067 | 1,894 | 25 | 22 | 0 |
| Fixed + Opus patch | 60/60 | 1,998 | 1,863 | 14 | 14 | 0 |
| Native tools, explicit `finish` tool | 60/60 | 5,172 | 5,238 | 126 | 47 | 0 |
| Native tools, text reply means done | 60/60 | 2,195 | 2,260 | **0** | **0** | 0 |

Paired against the original, task by task (exact sign-flip permutation test, 12 tasks):

| Harness | Wasted turns: tasks better / worse, p | Tokens: tasks better / worse, p |
|---|---|---|
| Fixed history replay | 7 / 4, p = 0.74 | 4 / 8, p = 0.46 |
| Fixed + Opus patch | 6 / 1, p = 0.047 | 5 / 6, p = 0.69 |
| Native, explicit `finish` | 2 / 10, p = 0.003 | 0 / 12, p = 0.0005 |
| Native, text means done | 8 / 0, p = 0.008 | 5 / 7, p = 0.30 |

Tokens are this harness's own estimate (about four characters per token, tool schemas
included in every native prompt), not billed usage.

### What changed in the conclusions

- **Native tool calling, used the standard way, removes the waste entirely:** 0 wasted
  turns in 60 runs. Most of the waste in experiments 1–3 came from my text protocol,
  not from the model.
- **Interface conventions matter a lot.** The same native harness with an explicit
  `finish` tool used 2.7x the tokens: the model signed off in text, as the API
  convention expects, and the harness called that an error each time.
- **Opus's patch effect replicated.** Wasted turns went from 29 to 14 again, now with
  p = 0.047. As before, the token difference is not significant.
- **The history-replay fix made no measurable difference** once refusals were handled.
- **My diagnosis step misread refusals as model confusion.** The loop, and I, mistook
  an API refusal for a model habit. Reading raw API responses, not just parsed actions,
  is what caught it.

## 5. Pre-registered experiment

The protocol in [PROTOCOL.md](PROTOCOL.md) was committed before any of these runs. Agent:
Haiku 5.5. Optimizer: Opus 5.5. 24 tasks (8 dev / 8 validation / 8 held-out), cost
objective, 3 rounds, 3 runs per validation task and 5 per held-out task.

```bash
COMMON="--agent-model claude-haiku-5-5 --optimizer-model claude-opus-5-5 --objective cost \
  --repeats 3 --test-repeats 5 --rounds 3 --workers 6"
python -m evolve.loop $COMMON --run-name prereg-treatment
python -m evolve.loop $COMMON --seed examples/harness_native_tools --run-name prereg-control-rerun
```

Raw artifacts (patches, gate logs, console output): [results/prereg](../results/prereg).

### Treatment arm: text harness

Diagnosis flagged wasted turns from unparseable replies in every round. Opus proposed an
`actions.py` patch each time. On validation (24 runs each):

| Round | Wasted turns per run | One-sided p (fewer) | Tokens per task | Gate |
|---|---|---|---|---|
| 1 | 0.25 → 0.25 | 0.688 | 2,033 → 1,895 | rejected |
| 2 | 0.25 → 0.17 | 0.312 | 2,033 → 1,826 | rejected |
| 3 | 0.25 → 0.21 | 0.500 | 2,033 → 1,781 | rejected |

All runs solved their task (24/24 throughout). No refusals survived a retry.

**Criterion not met:** the loop accepted no change.

### Control arm: native tool-calling harness

Diagnosis found nothing to fix in round 1 and the loop stopped. **Criterion met:** no
change.

*Deviation from protocol:* the first control run used a diagnosis step that counted the
native harness's normal plain-text finish as an invalid action (21 of 24 dev runs flagged,
0.00 measured wasted turns). Opus proposed two patches and returned the file unchanged
once; the gate rejected all three, so that run also met the criterion. The diagnosis was
fixed (commit `8dd12fa`) and the control arm rerun; the rerun is the reported result.

### Held-out evaluation

Because no change was accepted, the final harness of each arm is identical to its seed.
The held-out comparison therefore measures run-to-run noise (40 runs each):

| Arm | Tokens per task | Wasted turns per run | Two-sided p (tokens) |
|---|---|---|---|
| Treatment, same harness twice | 2,104 vs 1,930 (−8.2%) | 0.30 vs 0.15 | 0.148 |
| Control, same harness twice | 2,317 vs 2,191 (−5.4%) | 0.00 vs 0.00 | — |

### Exploratory (not pre-registered): were the rejections right?

Each rejected treatment patch was run on the held-out tasks, 5 runs per task, against
the seed:

| Patch | Wasted turns per run (seed 0.25) | One-sided p (fewer) | Tokens per task (seed 2,032) | Two-sided p |
|---|---|---|---|---|
| Round 1 | 0.15 | 0.25 | 1,962 | 0.52 |
| Round 2 | 0.25 | 0.59 | 1,923 | 0.54 |
| Round 3 | 0.18 | 0.42 | 1,903 | 0.33 |

None of the patches was a detectable improvement on unseen tasks either. The gate's
rejections were consistent with the held-out evidence.

### What this experiment shows

- **A gated loop's most important output can be "no".** Every candidate looked 5–12%
  cheaper on a single measurement. The same harness measured twice varies by that much.
  Under a pre-registered paired test, none held up, on validation or on held-out tasks.
- **Once the harness bugs were fixed, the remaining waste was small** (about one wasted
  turn every four runs). At this scale, 24 validation runs can't confirm a change to it.
- **The control behaved correctly:** given a harness with nothing to fix, the loop
  changed nothing.
- **Limits:** easy tasks, so this tests waste, not accuracy; one agent and one optimizer;
  estimated token counts.
