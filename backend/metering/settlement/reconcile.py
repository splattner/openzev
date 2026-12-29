"""Compare one interval of a LEG allocation with the expected proportional split.

Independent of storage, clock and network. Quantities are whole watt-hours.
The bound assumes that the grid operator rounded every local and residual share
on its own to the nearest watt-hour (half up), from exact totals. Whether a sender does so
needs evidence. A deviation inside the bound is only compatible with rounding.
"""

from fractions import Fraction
from typing import NamedTuple

HALF = Fraction(1, 2)
CONSUMPTION, PRODUCTION = DIRECTIONS = ("consumption", "production")
SUBSTITUTE, TEMPORARY = "56", "21"


def missing_aggregate_quality(contributors, aggregate):
    """Slots where E31 reports better quality than a contributing E66 value.

    Compare one direction and product at a time. Each mapping holds the slots
    per condition. A temporary value outranks a definitive substitute.
    """
    temporary = aggregate.get(TEMPORARY, set())
    flagged = temporary | aggregate.get(SUBSTITUTE, set())
    missing = set()
    for codes in contributors:
        missing.update(codes.get(TEMPORARY, set()) - temporary)
        missing.update(codes.get(SUBSTITUTE, set()) - flagged)
    return missing


class Share(NamedTuple):
    total: int
    local: int
    residual: int


class Comparison(NamedTuple):
    check: str
    direction: str
    key: object
    actual: int
    expected: int | Fraction
    bound: int | Fraction

    @property
    def delta(self):
        return self.actual - self.expected

    @property
    def fits(self):
        return _fits(self.check, self.delta, self.bound)


def _fits(check, delta, bound):
    # A proportional share is compared with its exact value. Sums of rounded
    # outputs have a two-sided error budget, even at the endpoints.
    if check in ("share", "residual"):
        return -bound < delta <= bound
    return abs(delta) <= bound


def _outputs(shares, local):
    """Shares that rounding can have changed. Zero demand or no local energy leaves none."""
    return sum(1 for share in shares.values() if share.total) if local else 0


def compare_interval(consumption, production):
    """Yield every comparison for the complete community.

    Pass ``{key: Share}`` per direction. Missing members make the result meaningless,
    so the caller must check coverage first.

    ``balance``  local plus residual against the total of a member
    ``share``    local against the member's proportional part of the exchange
    ``residual`` remainder against the exact complement before rounding
    ``exchange`` sum of local against the smaller of total consumption and production
    ``sides``    local consumption against local production
    """
    sides = {CONSUMPTION: consumption, PRODUCTION: production}
    totals = {direction: sum(share.total for share in shares.values()) for direction, shares in sides.items()}
    exchange = min(totals.values())
    local, outputs = {}, {}
    for direction, shares in sides.items():
        total = totals[direction]
        for key, share in shares.items():
            yield Comparison("balance", direction, key, share.local + share.residual, share.total,
                             1 if exchange and share.total else 0)
            part = exchange * share.total
            exact = Fraction(part, total) if total and part % total else part // (total or 1)
            yield Comparison("share", direction, key, share.local, exact, HALF)
            yield Comparison("residual", direction, key, share.residual, share.total - exact, HALF)
        local[direction] = sum(share.local for share in shares.values())
        outputs[direction] = _outputs(shares, exchange)
        yield Comparison("exchange", direction, None, local[direction], exchange, outputs[direction] * HALF)
    yield Comparison(
        "sides", "", None, local[CONSUMPTION], local[PRODUCTION], sum(outputs.values()) * HALF,
    )


def compare_aggregate(direction, aggregate, shares, exchange):
    """Compare one E31 interval with the sum of the E66 members of that direction."""
    for product in Share._fields:
        members = sum(getattr(share, product) for share in shares.values())
        # The aggregate is one more rounded output. Totals are exact inputs on both sides.
        rounded = product != "total" and exchange
        bound = (_outputs(shares, exchange) + 1) * HALF if rounded else 0
        yield Comparison(f"E31 {product}", direction, None, getattr(aggregate, product), members, bound)


class Tally:
    """Size and distribution of the deviations of one check."""

    STEPS = (Fraction(1, 4), HALF, 1, 10)

    def __init__(self):
        self.exact = self.inside = self.outside = 0
        self.low = self.high = self.sum = Fraction(0)
        self.steps = [0] * (len(self.STEPS) + 1)

    @property
    def count(self):
        return self.exact + self.inside + self.outside

    def add(self, comparison):
        delta = comparison.delta
        if not delta:
            self.exact += 1
            return
        if comparison.fits:
            self.inside += 1
        else:
            self.outside += 1
        self.low, self.high = min(self.low, delta), max(self.high, delta)
        self.sum += delta
        size = abs(delta)
        self.steps[next((i for i, step in enumerate(self.STEPS) if size <= step), len(self.STEPS))] += 1
