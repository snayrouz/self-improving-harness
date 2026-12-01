from words import word_count


def test_empty():
    assert word_count("") == 0


def test_spaces():
    assert word_count("a  b ") == 2
