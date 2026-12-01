# self-improving-harness

A small, readable implementation of a **self-improving agent harness**: a loop that
studies an AI agent's failures, patches the code around the model, and ships a patch
only if it passes a validation gate.

It follows the design in *Harnesses That Improve Themselves: A Unifying Framework for
Self-Improving Agent Harnesses* (Shah and Kathrotia, [arXiv:2611.22299](https://arxiv.org/abs/2611.22299)).
This is an independent, from-scratch implementation for learning, not the authors' code.

## The idea in one minute

An AI agent is a model plus a **harness**: the code that decides what the model sees,
which tools it can use, when it should stop, and how its work is checked. The same
model can succeed or fail depending on that harness.

Tuning harnesses by hand doesn't keep up with how fast models change. So instead:

1. **Diagnose**: run the agent, collect traces, and group the failures by cause.
   If a failure is the model's limit rather than the harness's fault, abstain.
2. **Propose**: patch exactly one harness module to fix the most common cause.
3. **Validate**: accept the patch only if it passes every gate check.
4. **Deploy**: merge it, or keep it on disk with the reason it was rejected.

The gate is the important part. Without it, "self-improvement" tends to mean bloated
prompts, overfit changes and agents that game their own tests.

## Quick start

Python 3.11+ and no dependencies beyond the standard library.

```bash
git clone https://github.com/snayrouz/self-improving-harness
cd self-improving-harness
python -m evolve.demo
```

The demo runs offline in about ten seconds. It uses a scripted stand-in for a model
with three habits: doing the work properly, quitting before editing anything, and
editing the code but getting it wrong. It then replays four candidate patches through
the gate:

```
round  module    result    reason
-----  --------  --------  ------
1      verify    ACCEPTED  all checks passed
2      context   rejected  token_cap: mean 7,768 tok/task vs cap 2,400
3      control   rejected  executed: 1/3 changed lines ran; never called: detect_loop
4      grader    rejected  scope: 'grader' is not an editable harness module

held-out test, seed harness:    1/4 (25%), 794 tok/task
held-out test, evolved harness: 3/4 (75%), 1,506 tok/task
```

| Patch | What it tries | Why the gate decides as it does |
|---|---|---|
| `verify` | Block "finish" when nothing was edited or the edit doesn't compile | Fixes the early-exit failures without regressions: accepted |
| `context` | Restate every rule after every observation | No accuracy gain, 3x the token budget: rejected |
| `control` | Add a loop detector | Never called, so it is dead code: rejected |
| `grader` | Make the grader always pass | Outside the editable harness: rejected |

The demo also abstains on the "wrong fix" failures, because no harness change can make
a model know the right answer.

**Read the numbers honestly.** The demo's model is scripted, so 25% -> 75% shows the
mechanics working, not a real-world gain. For real numbers, run with a real model.

## Run with a real model

```bash
export ANTHROPIC_API_KEY=...
python -m evolve.loop --agent-model claude-haiku-5-5 --optimizer-model claude-opus-5-5 \
    --objective cost --repeats 2 --rounds 3
```

`--objective cost` is for when the agent already solves the tasks: the loop then
targets wasted turns and a patch must lower tokens per task. `--repeats` reruns each
task to reduce noise from stochastic models.

To compare harness versions properly, run each one on every task several times and
pair the results task by task (exact sign-flip permutation test):

```bash
python scripts/compare_harnesses.py claude-haiku-5-5 5 \
    baseline=harness native=examples/harness_native_tools
```

## Results so far

The main result is a pre-registered experiment: protocol in
[docs/PROTOCOL.md](docs/PROTOCOL.md), committed before any run; results in
[docs/EXPERIMENTS.md](docs/EXPERIMENTS.md#5-pre-registered-experiment). Agent: Haiku
5.5. Optimizer: Opus 5.5. 24 tasks.

| Arm | Pre-registered criterion | Result |
|---|---|---|
| Treatment: text harness | Accept a change that cuts wasted turns on held-out tasks (p ≤ 0.05) | Not met: 3 patches proposed, all rejected |
| Control: native tool harness | Change nothing | Met: nothing to fix, nothing changed |

An exploratory check found none of the rejected patches was a detectable improvement on
held-out tasks either. Meanwhile, the same harness measured twice (40 runs each) varied
by 8% in tokens and by half in wasted turns, purely by chance. Every candidate's apparent
saving was within that noise.

Earlier, smaller experiments (sections 1–4 of EXPERIMENTS.md) found and fixed several
harness problems along the way: API refusals that looked like empty replies, a JSON-in-text
protocol that native tool calling removes, and a gate that compared noisy numbers with
no margin.

The optimizer reads failing traces and proposes a full replacement for one module,
using the prompt in [`evolve/propose.py`](evolve/propose.py). Every run writes traces,
candidates, accepted versions and a log of each gate decision to `runs/<timestamp>/`.

## How it's built

```
harness/            the four editable modules (the seed harness is deliberately naive)
  context.py        what the model sees each turn
  control.py        whether the turn loop continues
  actions.py        what tool calls do, and what comes back
  verify.py         whether the agent is allowed to stop
runtime/            the inner loop: run one model, one harness, one task; grade it
evolve/             the outer loop
  diagnose.py       cluster failures; harness bug or model limit?
  propose.py        patch one module (LLM proposer or replayed patches)
  gate.py           scope, compiles, no regression, token cap, changed code ran
  loop.py           diagnose -> propose -> validate -> deploy, with logs
  demo.py           offline demo
tasks/              24 toy bug-fix tasks split into dev / val / test (8 each)
examples/patches/   the hand-written patches the demo replays, and one written by Opus
examples/harness_native_tools/   the seed harness using the API's native tool calling
scripts/            compare_harnesses.py: paired comparisons with a permutation test
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for how each part maps to the paper
and the design decisions behind it.

## What I learned building it

- **The token budget has to be measured against successful runs.** My first gate set
  the budget from the seed harness's average cost and rejected the good patch. Agents
  that quit early are cheap, so the average was artificially low, and the fix looked
  expensive only because it made the agent do the work.
- **"Does the new code run?" is a check worth having.** A plausible patch can add a
  sensible function and never call it.
- **A gate needs enough evidence.** Two measurements of the *same* harness, 8 runs each,
  differed by 34%. Compare harnesses in pairs, task by task, with enough repeats and a
  margin for luck.
- **Read raw API responses, not just parsed actions.** What looked like a confused
  model sending empty replies was the API refusing to respond.
- **Follow the provider's conventions first.** Most of the waste the loop worked so
  hard to reduce disappeared once the harness used native tool calling as intended.

## Limitations

- 24 toy tasks, eight per split. The agent solves nearly all of them, so the
  experiments test wasted turns, not accuracy. The paper itself used 60 tasks.
- The path checks and command allow-list in `harness/actions.py` keep an honest
  agent in its workspace. They are **not** a security sandbox. Run agents that execute
  model-written code in a container.
- The optimizer can only replace whole modules, one at a time.
- Real-model results so far use one agent model (Haiku 5.5) and one optimizer
  (Opus 5.5). Token counts are the harness's own estimate (about four characters per
  token), not billed usage.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Run the checks with:

```bash
pip install -r requirements-dev.txt
ruff check . && ruff format --check . && python -m pytest -q
```

## License

MIT
