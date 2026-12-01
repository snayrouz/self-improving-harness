# Pre-registered protocol: does gated self-improvement find and keep real improvements?

Written and committed before any run of this experiment. Results go in
[EXPERIMENTS.md](EXPERIMENTS.md), section 5, and are reported whatever they show.

## Question

Given a frozen agent model and a harness with a known inefficiency, does the
diagnose → propose → validate → deploy loop:

1. find a change that measurably reduces wasted turns without losing accuracy, and
2. accept only changes that hold up on held-out tasks?

And as a control: on a harness with no measurable inefficiency, does the loop leave it
unchanged?

## Setup

- **Agent (frozen):** `claude-haiku-5-5`, default sampling settings.
- **Optimizer:** `claude-opus-5-5`, using the proposer prompt in `evolve/propose.py`.
- **Tasks:** 24 small Python bug-fixing tasks, split 8 dev / 8 validation / 8 held-out
  test. The 12 new tasks are added before any run, and each is checked so that the buggy
  code fails its hidden tests and the reference fix passes.
- **Treatment arm:** seed text harness (`harness/`), which asks for JSON actions in the
  reply text and replays the model's actual replies.
- **Control arm:** native tool-calling harness (`examples/harness_native_tools/`).
- **Objective:** cost (`--objective cost`), 3 rounds per arm.

## Measurements

- **Wasted turn:** a turn whose observation starts with `ERROR`.
- **Tokens:** the harness's estimate (characters / 4 of each prompt and action).
- **Solved:** the hidden tests pass on the final workspace.
- **Refusals:** a run that ends with an API refusal is retried once with a fresh model
  client. If it is refused again, it is excluded from all metrics and counted
  separately.

## Gate decision rule (cost objective)

Each harness version is run 3 times per validation task (24 runs). A candidate is
accepted only if all of the following hold:

1. **Scope, compiles, executed:** unchanged from the existing gate.
2. **Fewer wasted turns:** the per-task mean of wasted turns is lower for the candidate,
   with a one-sided exact sign-flip permutation p ≤ 0.05 over the 8 paired tasks.
3. **No accuracy loss:** candidate solved runs ≥ baseline solved runs on validation.
4. **No significant cost increase:** a one-sided sign-flip test that tokens per task went
   *up* must not reach p ≤ 0.05. The existing token cap (2× the cost of a successful seed
   run) still applies.

## Final evaluation (held-out)

The seed harness and the final harness of each arm are each run 5 times per test task
(40 runs each) and compared task by task with the same sign-flip test, for wasted turns
and tokens. Solved counts are reported.

## Success criteria, stated in advance

- **Treatment:** the loop accepts at least one change, and on held-out tasks that change
  reduces wasted turns with p ≤ 0.05, without fewer solved runs.
- **Control:** the loop accepts no change, because diagnosis finds nothing to fix or the
  gate rejects what is proposed.

Any other outcome is reported as a failure of that criterion.

## Known limits, stated in advance

- The tasks are easy, so this tests waste, not accuracy.
- One agent model and one optimizer.
- Token counts are estimates, not billed usage.
