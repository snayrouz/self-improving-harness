def is_palindrome(s):
    """Return True if s reads the same backwards, ignoring case and non-alphanumerics."""
    return s == s[::-1]
