"""One interval of the complete community, in watt-hours. No test here may touch the database."""

from fractions import Fraction

from metering.settlement.reconcile import Share, Tally, compare_aggregate, compare_interval


def failed(consumption, production):
    return {(c.check, c.direction, c.key) for c in compare_interval(consumption, production) if not c.fits}


def shares(*rows):
    return {f"P{n}": Share(*row) for n, row in enumerate(rows, 1)}


def test_exact_split():
    result = list(compare_interval(shares((6000, 3000, 3000), (4000, 2000, 2000)), shares((5000, 5000, 0))))
    assert all(c.delta == 0 for c in result)


def test_balanced_shortfall():
    # Both local sums agree and every member balances, yet 8 kWh were available.
    assert failed(shares((10000, 4000, 6000)), shares((8000, 4000, 4000))) == {
        ("exchange", "consumption", None), ("exchange", "production", None),
        ("share", "consumption", "P1"), ("share", "production", "P1"),
        ("residual", "consumption", "P1"), ("residual", "production", "P1"),
    }


def test_wrong_proportion():
    # 4 and 1 add up to the 5 kWh produced. Only the member comparison finds the error.
    assert failed(shares((6000, 4000, 2000), (4000, 1000, 3000)), shares((5000, 5000, 0))) == {
        ("share", "consumption", "P1"), ("share", "consumption", "P2"),
        ("residual", "consumption", "P1"), ("residual", "consumption", "P2"),
    }


def test_three_thirds():
    result = list(compare_interval(shares(*[(1000, 333, 667)] * 3), shares((1000, 1000, 0))))
    assert all(c.fits for c in result)
    by_check = {(c.check, c.direction): c for c in result}
    assert by_check["exchange", "consumption"].delta == -1
    assert by_check["exchange", "consumption"].bound == Fraction(3, 2)
    assert by_check["share", "consumption"].delta == Fraction(-1, 3)
    # Moving the remainder to one member is not independent rounding.
    assert failed(shares((1000, 334, 666), (1000, 333, 667), (1000, 333, 667)), shares((1000, 1000, 0))) == {
        ("share", "consumption", "P1"), ("residual", "consumption", "P1"),
    }


def test_half_watt_hour_rounds_up():
    # Both allocations fit the aggregate bounds. Only 501 Wh fits a 500.5 Wh share.
    production = shares((1001, 1001, 0))
    assert not failed(shares(*[(1000, 501, 500)] * 2), production)
    assert failed(shares(*[(1000, 500, 500)] * 2), production) == {
        ("share", "consumption", "P1"), ("share", "consumption", "P2"),
    }
    # The independent remainder is 499.5 Wh even though the rounded local share is 501 Wh.
    assert failed(shares(*[(1000, 501, 499)] * 2), production) == {
        ("residual", "consumption", "P1"), ("residual", "consumption", "P2"),
    }


def test_full_exchange_leaves_no_residual():
    exact = shares((1000, 1000, 0))
    extra = shares((1000, 1000, 1))
    assert failed(extra, exact) == {("residual", "consumption", "P1")}
    assert failed(exact, extra) == {("residual", "production", "P1")}


def test_zero_flow():
    assert not failed(shares((1000, 0, 1000), (0, 0, 0)), shares((0, 0, 0)))
    assert ("share", "consumption", "P1") in failed(shares((1000, 1, 999)), shares((0, 0, 0)))
    assert ("balance", "consumption", "P2") in failed(shares((1000, 500, 500), (0, 0, 1)), shares((500, 500, 0)))


def test_aggregate_gap():
    members = shares(*[(1000, 333, 667)] * 3)
    rounded = compare_aggregate("consumption", Share(3000, 1000, 2000), members, 1000)
    assert [(c.delta, c.fits) for c in rounded] == [(0, True), (1, True), (-1, True)]
    wrong = compare_aggregate("consumption", Share(3001, 1003, 2000), members, 1000)
    assert [c.fits for c in wrong] == [False, False, True]


def test_tally():
    tally = Tally()
    for row in compare_interval(shares(*[(1000, 333, 667)] * 3), shares((1000, 990, 0))):
        if row.check == "share":
            tally.add(row)
    assert (tally.exact, tally.inside, tally.outside, tally.count) == (0, 3, 1, 4)
    assert (tally.low, tally.high, tally.sum) == (-10, 0, -11)
    assert tally.steps == [0, 3, 0, 1, 0]
