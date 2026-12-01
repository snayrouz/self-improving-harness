def second_largest(xs):
    """Return the second-largest distinct value in xs (at least two distinct values)."""
    ordered = sorted(set(xs), reverse=True)
    return ordered[1]
