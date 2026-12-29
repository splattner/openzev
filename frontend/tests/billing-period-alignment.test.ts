import { describe, expect, it } from 'vitest'
import {
    adjacentBillingPeriod,
    billingPeriodName,
    billingPeriodsOfYear,
    billingRangeFromParams,
    firstAlignedBillingPeriod,
    billingPeriodContaining,
    invoiceRangeFromParams,
    isBillingAlignedPeriod,
    recentBillingPeriods,
    shiftBillingPeriod,
} from '../src/lib/billingPeriod'

/**
 * The period selector disables its prev/next arrows when the active range is not
 * exactly one billing period, so this predicate decides whether navigation is offered.
 */
describe('isBillingAlignedPeriod', () => {
  it('accepts a range spanning exactly one billing period', () => {
    expect(isBillingAlignedPeriod('2026-05-01', '2026-05-31', 'monthly')).toBe(true)
    expect(isBillingAlignedPeriod('2026-04-01', '2026-06-30', 'quarterly')).toBe(true)
    expect(isBillingAlignedPeriod('2026-07-01', '2026-12-31', 'semi_annual')).toBe(true)
    expect(isBillingAlignedPeriod('2026-01-01', '2026-12-31', 'annual')).toBe(true)
  })

  it('rejects a range that stops short of the period end', () => {
    expect(isBillingAlignedPeriod('2026-05-01', '2026-05-30', 'monthly')).toBe(false)
  })

  it('rejects a range that starts after the period start', () => {
    expect(isBillingAlignedPeriod('2026-05-02', '2026-05-31', 'monthly')).toBe(false)
  })

  it('rejects a whole month when the interval is quarterly', () => {
    expect(isBillingAlignedPeriod('2026-05-01', '2026-05-31', 'quarterly')).toBe(false)
  })

  it('handles a leap-year February', () => {
    expect(isBillingAlignedPeriod('2024-02-01', '2024-02-29', 'monthly')).toBe(true)
    expect(isBillingAlignedPeriod('2024-02-01', '2024-02-28', 'monthly')).toBe(false)
  })

  it('rejects an empty range', () => {
    expect(isBillingAlignedPeriod('', '', 'monthly')).toBe(false)
    expect(isBillingAlignedPeriod('2026-05-01', '', 'monthly')).toBe(false)
  })
})

describe('billingRangeFromParams (custom metering ranges survive the URL)', () => {
  it('accepts any well-formed range, aligned or not', () => {
    expect(billingRangeFromParams('2026-08-01', '2026-08-31')).toEqual({ from: '2026-08-01', to: '2026-08-31' })
    expect(billingRangeFromParams('2026-08-05', '2026-08-20')).toEqual({ from: '2026-08-05', to: '2026-08-20' })
  })

  it('rejects malformed or reversed ranges', () => {
    expect(billingRangeFromParams(null, '2026-08-31')).toBeNull()
    expect(billingRangeFromParams('2026-08-20', undefined)).toBeNull()
    expect(billingRangeFromParams('2026-08-31', '2026-08-01')).toBeNull()
    expect(billingRangeFromParams('not-a-date', '2026-08-31')).toBeNull()
  })

  it('rejects dates that do not exist on the calendar', () => {
    expect(billingRangeFromParams('2026-02-30', '2026-02-31')).toBeNull()
    expect(billingRangeFromParams('2026-02-29', '2026-03-01')).toBeNull() // 2026 not a leap year
    expect(billingRangeFromParams('2026-04-31', '2026-05-01')).toBeNull()
  })

  it('accepts real dates including leap-day February', () => {
    expect(billingRangeFromParams('2028-02-29', '2028-02-29')).toEqual({ from: '2028-02-29', to: '2028-02-29' })
    expect(billingRangeFromParams('2026-02-28', '2026-03-01')).not.toBeNull()
  })
})

describe('invoiceRangeFromParams (invoices page URL bound)', () => {
  it('accepts a historical period from an earlier interval after the community start', () => {
    // Leftover monthly period (Dec 2025) under a quarterly ZEV that started
    // Nov 2025: unaligned but real, so the alert link must still open it.
    expect(invoiceRangeFromParams('2025-12-01', '2025-12-31', '2025-11-10')).toEqual({
      from: '2025-12-01',
      to: '2025-12-31',
    })
  })

  it('rejects a range that starts before the community existed', () => {
    expect(invoiceRangeFromParams('2025-01-01', '2025-01-31', '2026-03-01')).toBeNull()
  })

  it('accepts anything valid when the community start is unknown', () => {
    expect(invoiceRangeFromParams('2026-08-05', '2026-08-20', null)).toEqual({
      from: '2026-08-05',
      to: '2026-08-20',
    })
  })

  it('still rejects malformed or reversed ranges', () => {
    expect(invoiceRangeFromParams('not-a-date', '2026-08-31', '2026-01-01')).toBeNull()
    expect(invoiceRangeFromParams('2026-08-31', '2026-08-01', '2026-01-01')).toBeNull()
  })
})

describe('recentBillingPeriods (whole-period presets)', () => {
  const current = billingPeriodContaining('monthly', '2026-05-08')
  it('lists the running period first, then older ones', () => {
    const list = recentBillingPeriods('monthly', current, 5)
    expect(list).toHaveLength(6)
    expect(list[0]).toEqual(current)
    expect(list[1]).toEqual(shiftBillingPeriod(list[0].from, 'monthly', -1))
  })

  it('never offers periods before the community floor', () => {
    const floor = shiftBillingPeriod(current.from, 'monthly', -3).from
    const list = recentBillingPeriods('monthly', current, 5, floor)
    expect(list).toHaveLength(4) // current −3 .. current
    expect(list[list.length - 1].from).toBe(floor)
  })

  it('drops every preset when the community has no completed period yet', () => {
    const farFuture = shiftBillingPeriod(current.from, 'monthly', 12).from
    expect(recentBillingPeriods('monthly', current, 5, farFuture)).toEqual([])
  })
})

describe('firstAlignedBillingPeriod (community-start floor)', () => {
  it('returns the containing period when the start is aligned', () => {
    expect(firstAlignedBillingPeriod('2026-01-01', 'quarterly')).toEqual({ from: '2026-01-01', to: '2026-03-31' })
    expect(firstAlignedBillingPeriod('2026-02-01', 'monthly')).toEqual({ from: '2026-02-01', to: '2026-02-28' })
  })

  it('skips the partial containing period for a mid-period start', () => {
    expect(firstAlignedBillingPeriod('2026-02-15', 'quarterly')).toEqual({ from: '2026-04-01', to: '2026-06-30' })
    expect(firstAlignedBillingPeriod('2026-02-15', 'monthly')).toEqual({ from: '2026-03-01', to: '2026-03-31' })
  })

  it('covers semi-annual and annual boundaries', () => {
    expect(firstAlignedBillingPeriod('2026-01-01', 'semi_annual')).toEqual({ from: '2026-01-01', to: '2026-06-30' })
    expect(firstAlignedBillingPeriod('2026-03-15', 'semi_annual')).toEqual({ from: '2026-07-01', to: '2026-12-31' })
    expect(firstAlignedBillingPeriod('2026-01-01', 'annual')).toEqual({ from: '2026-01-01', to: '2026-12-31' })
    expect(firstAlignedBillingPeriod('2026-03-15', 'annual')).toEqual({ from: '2027-01-01', to: '2027-12-31' })
  })

  it('handles a missing or malformed start', () => {
    expect(firstAlignedBillingPeriod(null, 'monthly')).toBeNull()
    expect(firstAlignedBillingPeriod('2026-02-30', 'monthly')).toBeNull()
  })
})

describe('billingPeriodName (compact period trigger)', () => {
  it('names a month, a run of months and a year the way people say them', () => {
    expect(billingPeriodName('2026-09-01', '2026-09-30', 'en')).toBe('September 2026')
    expect(billingPeriodName('2026-07-01', '2026-09-30', 'de')).toBe('Juli – September 2026')
    expect(billingPeriodName('2026-01-01', '2026-12-31', 'it')).toBe('Gennaio – dicembre 2026')
    expect(billingPeriodName('2026-11-01', '2027-01-31', 'en')).toBe('November 2026 – January 2027')
  })

  it('capitalises the leading month in languages that write months in lower case', () => {
    expect(billingPeriodName('2026-09-01', '2026-09-30', 'fr')).toBe('Septembre 2026')
    expect(billingPeriodName('2026-07-01', '2026-09-30', 'fr')).toBe('Juillet – septembre 2026')
  })
})

describe('adjacentBillingPeriod (stepping from any range)', () => {
    it('steps one whole period from an aligned range', () => {
        expect(adjacentBillingPeriod('2026-07-01', 'quarterly', -1)).toEqual({ from: '2026-04-01', to: '2026-06-30' })
        expect(adjacentBillingPeriod('2026-07-01', 'quarterly', 1)).toEqual({ from: '2026-10-01', to: '2026-12-31' })
    })

    it('steps from a month left behind by a monthly community to the nearest quarters', () => {
        // September sits inside Q3: back is Q3 itself (it starts earlier), forward is Q4.
        expect(adjacentBillingPeriod('2026-09-01', 'quarterly', -1)).toEqual({ from: '2026-07-01', to: '2026-09-30' })
        expect(adjacentBillingPeriod('2026-09-01', 'quarterly', 1)).toEqual({ from: '2026-10-01', to: '2026-12-31' })
        // A quarter's first month steps back past the quarter it opens.
        expect(adjacentBillingPeriod('2026-07-01', 'annual', -1)).toEqual({ from: '2026-01-01', to: '2026-12-31' })
        expect(adjacentBillingPeriod('2026-01-01', 'semi_annual', -1)).toEqual({ from: '2025-07-01', to: '2025-12-31' })
    })
})

describe('billingPeriodsOfYear (sizing the compact trigger)', () => {
    it('lists every whole period of the range\'s year', () => {
        expect(billingPeriodsOfYear('2026-05-01', 'monthly')).toHaveLength(12)
        expect(billingPeriodsOfYear('2026-07-01', 'quarterly')).toEqual([
            { from: '2026-01-01', to: '2026-03-31' },
            { from: '2026-04-01', to: '2026-06-30' },
            { from: '2026-07-01', to: '2026-09-30' },
            { from: '2026-10-01', to: '2026-12-31' },
        ])
        expect(billingPeriodsOfYear('2026-01-01', 'annual')).toEqual([{ from: '2026-01-01', to: '2026-12-31' }])
    })
})
