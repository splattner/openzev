from decimal import Decimal


def limit_local_price(price: Decimal, grid: Decimal, floor: bool, cap: Decimal | None) -> Decimal:
    if floor:
        price = max(Decimal(0), price)
    if cap is not None:
        # A percentage of a negative grid price is higher than the grid price itself.
        price = min(price, grid, cap / 100 * grid)
    return price
