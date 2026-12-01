from sentences import reverse_words


def test_two():
    assert reverse_words("hello world") == "world hello"


def test_three():
    assert reverse_words("a b c") == "c b a"
