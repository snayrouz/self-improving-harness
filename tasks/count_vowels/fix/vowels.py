def count_vowels(text):
    """Return the number of vowels (a, e, i, o, u, any case) in text."""
    return sum(1 for c in text.lower() if c in "aeiou")
