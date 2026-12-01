## What changed

<!-- One or two sentences. -->

## Why

<!-- Link the failure pattern, trace or issue this addresses. -->

## Evidence

<!-- For harness changes: val score before/after, mean tokens per task, gate output. -->

## Checklist

- [ ] `ruff check .` and `ruff format --check .` pass
- [ ] `python -m pytest -q` passes
- [ ] Harness changes touch one module only
- [ ] No changes to graders, hidden tests or splits (unless that is the point of the PR)
