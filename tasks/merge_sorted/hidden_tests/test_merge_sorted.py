from merging import merge_sorted


def test_leftovers():
    assert merge_sorted([1, 2], [3, 4, 5]) == [1, 2, 3, 4, 5]
    assert merge_sorted([1, 5, 9], [2]) == [1, 2, 5, 9]
