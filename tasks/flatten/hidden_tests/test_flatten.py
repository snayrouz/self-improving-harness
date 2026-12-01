from nesting import flatten


def test_mixed():
    assert flatten([1, [2, 3], 4, [5]]) == [1, 2, 3, 4, 5]


def test_one_level_only():
    assert flatten([[1, [2]]]) == [1, [2]]
