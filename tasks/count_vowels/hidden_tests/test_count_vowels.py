from vowels import count_vowels


def test_mixed_case():
    assert count_vowels("AEIOU") == 5
    assert count_vowels("Hello World") == 3


def test_none():
    assert count_vowels("rhythm") == 0
