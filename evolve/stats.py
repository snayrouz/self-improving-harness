"""Paired statistics for comparing two harness versions task by task."""

from __future__ import annotations

import itertools
import random
import statistics

EXACT_LIMIT = 16  # above this many tasks, sample sign patterns instead of enumerating
SAMPLES = 50_000


def sign_flip_p(diffs: list[float], alternative: str = "two-sided") -> float:
    """Exact sign-flip permutation p-value for the mean of paired differences.

    alternative: "two-sided", "less" (mean below zero) or "greater" (mean above zero).
    Exact (all 2**n sign patterns) up to EXACT_LIMIT tasks; a seeded random sample above.
    """
    if not diffs:
        return 1.0
    observed = statistics.mean(diffs)
    if len(diffs) <= EXACT_LIMIT:
        patterns = itertools.product((1, -1), repeat=len(diffs))
    else:
        rng = random.Random(0)
        patterns = ([rng.choice((1, -1)) for _ in diffs] for _ in range(SAMPLES))
    hits = total = 0
    for signs in patterns:
        total += 1
        flipped = statistics.mean(s * d for s, d in zip(signs, diffs, strict=True))
        if alternative == "less":
            hits += flipped <= observed + 1e-12
        elif alternative == "greater":
            hits += flipped >= observed - 1e-12
        else:
            hits += abs(flipped) >= abs(observed) - 1e-12
    return hits / total


def paired_diffs(baseline: dict[str, float], candidate: dict[str, float]) -> list[float]:
    """Candidate minus baseline, for every task both have a value for."""
    return [candidate[task] - baseline[task] for task in sorted(baseline) if task in candidate]
