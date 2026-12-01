from primes import is_prime


def test_small():
    assert not is_prime(0)
    assert not is_prime(1)
    assert is_prime(2)
    assert is_prime(13)


def test_squares():
    assert not is_prime(9)
    assert not is_prime(25)
