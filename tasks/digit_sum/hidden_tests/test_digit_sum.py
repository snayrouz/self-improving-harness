from digits import digit_sum


def test_values():
    assert digit_sum(123) == 6
    assert digit_sum(-45) == 9
    assert digit_sum(0) == 0
