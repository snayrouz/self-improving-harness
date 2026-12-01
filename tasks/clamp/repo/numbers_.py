def clamp(x, lo, hi):
    """Limit x to the closed range [lo, hi]."""
    return min(lo, max(x, hi))
