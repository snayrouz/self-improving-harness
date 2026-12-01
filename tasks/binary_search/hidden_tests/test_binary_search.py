from bsearch import binary_search


def test_all_present():
    xs = [1, 3, 5, 7]
    for i, x in enumerate(xs):
        assert binary_search(xs, x) == i


def test_absent():
    assert binary_search([1, 3, 5, 7], 4) == -1
