from ranking import second_largest


def test_duplicates():
    assert second_largest([5, 5, 3, 1]) == 3


def test_plain():
    assert second_largest([1, 4, 2]) == 2
