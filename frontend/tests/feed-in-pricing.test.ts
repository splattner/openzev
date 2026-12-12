import { expect, it } from 'vitest'
import { calculateMinimum } from '../src/features/tariffs/feedInPricing'

it.each([
    ['33', '0.05455'],
    ['33.25', '0.05414'],
    ['64', '0.02813'], // Exactly half a unit in the fifth decimal place.
    ['128', '0.01406'],
    ['149,99999', '0.01200'],
])('rounds the self-consumption minimum half up for %s kWp', (capacity, price) => {
    expect(calculateMinimum('pv', capacity, 'yes').price).toBe(price)
})
