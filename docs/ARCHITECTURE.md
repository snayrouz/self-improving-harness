# Architecture

This repo implements the two loops from *Harnesses That Improve Themselves*
([arXiv:2611.22299](https://arxiv.org/abs/2611.22299)) at toy scale.

## Inner loop: one task

`runtime/agent.py::run_task`

```
copy task repo into a fresh workspace
while control.should_continue(state):
    prompt = context.build_prompt(state)
    action = model.next_action(prompt)            # the model is frozen
    if action is "finish":
        allowed, reason = verify.pre_stop_check(state)
        if allowed: stop
        else: show the model "FINISH BLOCKED: <reason>"
    else:
        observation = actions.execute(action, state)
grade the workspace against hidden tests, in a separate copy
```

| Paper component | Module | Seed behaviour |
|---|---|---|
| Context and state | `harness/context.py` | Full history replay, no compaction |
| Agent control | `harness/control.py` | Plain 12-turn cap |
| Action interface | `harness/actions.py` | Untruncated command output |
| Verification and recovery | `harness/verify.py` | Pass-through stop hook |

The seed is deliberately weak, like the paper's 142-line seed, so there is something
to improve.

## Outer loop: improving the harness

`evolve/loop.py::evolve`

| Stage | Paper | Here |
|---|---|---|
| 1. Diagnose | Cluster verifier errors, diff passing and failing traces, abstain on model knowledge gaps | `diagnose.py` classifies each failed trace (early exit, loop, turn limit, tool errors, wrong fix) and marks wrong fixes as model limits |
| 2. Propose | Lifecycle hooks and scoped module patches | `propose.py` replaces one module. The LLM prompt asks for deterministic checks over prompt text |
| 3. Validate | Syntax, non-regression on validation, new code paths execute, token caps | `gate.py` runs all of these, cheapest first |
| 4. Deploy or route | Merge, archive or route | Accepted candidates become `harness_vN`. Rejected ones stay on disk with the reason. Routing is not implemented |

## Data discipline

- **dev** is what the optimizer looks at to diagnose failures.
- **val** is what the gate scores candidates on.
- **test** is touched once, at the end, to report the held-out result.

The splits never overlap. Hidden tests are copied in only at grading time, in a copy
of the workspace, so the agent can't read or edit them.

## Safety boundaries

The paper lists prompt bloat, conflicting edits, benchmark cheating and evaluator
tampering as failure modes of self-modification. Here:

- **Scope**: a proposal can name only `context`, `control`, `actions` or `verify`. The
  gate also rejects any candidate that changes more than one file.
- **Budget**: the token cap is fixed from the seed harness, so it can't creep upward
  one accepted patch at a time.
- **Dead code**: changed lines must execute during validation, and every new function
  must be called.
- **Graders, tasks and splits live outside the harness directory** and are never
  editable by a proposal.

## Not implemented (yet)

- Routing between specialised harnesses per task type or model
- Merging independently evolved modules with conflict checks
- Persistent memory across tasks, and treating it as untrusted input
- A real sandbox (container or VM) around command execution
