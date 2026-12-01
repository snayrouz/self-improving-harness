# Contributing

## Workflow

1. Branch from `main`: `feat/...`, `fix/...`, `docs/...`, `test/...` or `chore/...`.
2. Keep commits small and use [Conventional Commits](https://www.conventionalcommits.org/):
   `feat(evolve): add loop-breaker hook`, `fix(gate): ignore __pycache__ in scope check`.
3. Open a pull request into `main`. CI (lint, format, tests) must pass before merging.
4. Squash or rebase merge; keep `main` linear and always green.

## Local checks

```bash
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
python -m pytest -q
```

## Ground rules for harness changes

The same rules the automated optimizer follows apply to humans:

- Change one harness module per PR.
- Show validation score and mean tokens per task before and after.
- Never edit graders, hidden tests or splits in the same PR as a harness change.
