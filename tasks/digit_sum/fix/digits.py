def digit_sum(n):
    """Return the sum of the decimal digits of n, ignoring its sign."""
    return sum(int(d) for d in str(abs(n)))
