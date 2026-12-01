from numbers_ import clamp


def test_inside():
    assert clamp(5, 0, 10) == 5


def test_edges():
    assert clamp(-1, 0, 10) == 0
    assert clamp(11, 0, 10) == 10
