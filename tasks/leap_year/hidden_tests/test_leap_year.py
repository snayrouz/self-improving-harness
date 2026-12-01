from calendar_utils import is_leap_year


def test_century():
    assert not is_leap_year(1900)
    assert is_leap_year(2000)


def test_regular():
    assert is_leap_year(2024)
    assert not is_leap_year(2023)
