def mean(xs):
    """Return the arithmetic mean of xs, or 0.0 for an empty list."""
    if not xs:
        return 0.0
    return sum(xs) / len(xs)
