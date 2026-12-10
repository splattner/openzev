from datetime import date

import pytest

from allocation.validity import DateWindow

JAN = date(2024, 1, 31)
FEB = date(2024, 2, 1)
LEAP_DAY = date(2024, 2, 29)
MAR = date(2024, 3, 1)


@pytest.mark.parametrize(("window", "day", "expected"), [
    (DateWindow(FEB, LEAP_DAY), JAN, False),
    (DateWindow(FEB, LEAP_DAY), FEB, True),
    (DateWindow(FEB, LEAP_DAY), LEAP_DAY, True),
    (DateWindow(FEB, LEAP_DAY), MAR, False),
    (DateWindow(FEB), JAN, False),
    (DateWindow(FEB), date.max, True),
    (DateWindow(FEB, FEB), FEB, True),
    (DateWindow(LEAP_DAY, FEB), LEAP_DAY, False),
])
def test_contains_inclusive_day(window, day, expected):
    assert window.contains(day) is expected


@pytest.mark.parametrize(("left", "right", "expected"), [
    (DateWindow(JAN, LEAP_DAY), DateWindow(FEB, MAR), True),
    (DateWindow(JAN, FEB), DateWindow(FEB, MAR), True),
    (DateWindow(JAN, JAN), DateWindow(FEB, MAR), False),
    (DateWindow(FEB), DateWindow(JAN, JAN), False),
    (DateWindow(JAN), DateWindow(FEB, MAR), True),
    (DateWindow(FEB, MAR), DateWindow(LEAP_DAY), True),
    (DateWindow(JAN), DateWindow(FEB), True),
    (DateWindow(LEAP_DAY, FEB), DateWindow(JAN, MAR), False),
    (DateWindow(LEAP_DAY, FEB), DateWindow(JAN), False),
])
def test_overlap_is_inclusive_and_symmetric(left, right, expected):
    assert left.overlaps(right) is expected
    assert right.overlaps(left) is expected


@pytest.mark.parametrize(("window", "days"), [
    (DateWindow(LEAP_DAY, MAR), [LEAP_DAY, MAR]),
    (DateWindow(date.max, date.max), [date.max]),
    (DateWindow(LEAP_DAY, FEB), []),
])
def test_inclusive_date_iteration(window, days):
    assert list(window.days()) == days


def test_iteration_requires_a_finite_end():
    window = DateWindow(FEB)
    with pytest.raises(ValueError, match="finite end"):
        list(window.days())
