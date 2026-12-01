from divisors import gcd


def test_values():
    assert gcd(12, 18) == 6
    assert gcd(7, 5) == 1
    assert gcd(10, 0) == 10
