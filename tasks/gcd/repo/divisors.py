def gcd(a, b):
    """Return the greatest common divisor of two non-negative integers."""
    while b:
        a, b = b, a % b
    return b
