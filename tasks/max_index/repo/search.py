def max_index(xs):
    """Return the index of the largest element of a non-empty list."""
    best = 0
    for i in range(1, len(xs) - 1):
        if xs[i] > xs[best]:
            best = i
    return best
