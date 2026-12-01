from stats import mean


def test_empty():
    assert mean([]) == 0.0


def test_values():
    assert mean([1, 2, 3]) == 2
