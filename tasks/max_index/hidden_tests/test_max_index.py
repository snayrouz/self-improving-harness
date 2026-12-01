from search import max_index


def test_middle():
    assert max_index([1, 5, 2]) == 1


def test_last():
    assert max_index([1, 2, 9]) == 2
