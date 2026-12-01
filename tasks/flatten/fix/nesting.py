def flatten(items):
    """Flatten one level: list elements are expanded, other elements are kept."""
    out = []
    for item in items:
        if isinstance(item, list):
            out.extend(item)
        else:
            out.append(item)
    return out
