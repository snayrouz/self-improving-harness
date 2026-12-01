def title_case(text):
    """Capitalize the first letter of every word, lowercasing the rest."""
    return " ".join(word.capitalize() for word in text.split(" "))
