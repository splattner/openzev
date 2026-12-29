import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { todayBusinessIso } from '../src/lib/dates'
import {
  endOfBillingPeriod,
  billingPeriodContaining,
  getPreviousBillingPeriod,
  isBillingAlignedPeriod,
  shiftBillingPeriod,
  startOfBillingPeriod,
} from '../src/lib/billingPeriod'
import { quickRangeToDates } from '../src/lib/dateRangePresets'

describe('invoice period utilities', () => {
  it('computes the inclusive boundaries from a civil date in each interval', () => {
    const day = '2026-05-15'
    expect(startOfBillingPeriod(day, 'monthly')).toBe('2026-05-01')
    expect(startOfBillingPeriod(day, 'quarterly')).toBe('2026-04-01')
    expect(startOfBillingPeriod(day, 'semi_annual')).toBe('2026-01-01')
    expect(startOfBillingPeriod(day, 'annual')).toBe('2026-01-01')
    expect(endOfBillingPeriod('2026-05-01', 'monthly')).toBe('2026-05-31')
    expect(endOfBillingPeriod('2026-04-01', 'quarterly')).toBe('2026-06-30')
    expect(endOfBillingPeriod('2026-01-01', 'semi_annual')).toBe('2026-06-30')
    expect(endOfBillingPeriod('2026-01-01', 'annual')).toBe('2026-12-31')
  })

  it('preserves four-digit years before 0100', () => {
    expect(billingPeriodContaining('monthly', '0099-02-10')).toEqual({ from: '0099-02-01', to: '0099-02-28' })
  })

  it('shifts period backward and forward', () => {
    expect(shiftBillingPeriod('2026-05-01', 'monthly', -1)).toEqual({
      from: '2026-04-01',
      to: '2026-04-30',
    })

    expect(shiftBillingPeriod('2026-04-01', 'quarterly', 1)).toEqual({
      from: '2026-07-01',
      to: '2026-09-30',
    })
  })
})

/**
 * The invoices page opens on the last complete period. The current one is still
 * running, so it carries partial metering data and no invoices — defaulting to
 * it made every billing run begin by stepping back one period.
 */
describe('Swiss billing periods and reporting presets', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllEnvs()
  })

  it.each([
    ['monthly', '2026-05-08', '2026-04-01', '2026-04-30'],
    ['quarterly', '2026-05-08', '2026-01-01', '2026-03-31'],
    ['semi_annual', '2026-05-08', '2025-07-01', '2025-12-31'],
    ['annual', '2026-05-08', '2025-01-01', '2025-12-31'],
    ['monthly', '2026-01-05', '2025-12-01', '2025-12-31'],
    ['quarterly', '2026-01-05', '2025-10-01', '2025-12-31'],
  ] as const)('returns the completed %s period before %s', (interval, day, from, to) => {
    const previous = getPreviousBillingPeriod(interval, day)
    expect(previous).toEqual({ from, to })
    expect(isBillingAlignedPeriod(previous.from, previous.to, interval)).toBe(true)
  })

  it.each(['America/Los_Angeles', 'Pacific/Kiritimati'])('uses Zurich midnight in summer from %s', zone => {
    vi.stubEnv('TZ', zone)
    vi.setSystemTime(new Date('2026-06-30T21:59:59.999Z'))
    const before = todayBusinessIso()
    const q2 = { from: '2026-04-01', to: '2026-06-30' }
    expect(billingPeriodContaining('quarterly', before)).toEqual(q2)
    expect(quickRangeToDates('this_quarter', before)).toEqual(q2)
    expect(quickRangeToDates('last_month', before)).toEqual({ from: '2026-05-01', to: '2026-05-31' })

    vi.advanceTimersByTime(1)
    const after = todayBusinessIso()
    expect(billingPeriodContaining('monthly', after)).toEqual({ from: '2026-07-01', to: '2026-07-31' })
    expect(getPreviousBillingPeriod('quarterly', after)).toEqual(q2)
    expect(getPreviousBillingPeriod('semi_annual', after)).toEqual({ from: '2026-01-01', to: '2026-06-30' })
    expect(quickRangeToDates('this_month', after)).toEqual({ from: '2026-07-01', to: '2026-07-01' })
    expect(quickRangeToDates('this_quarter', after)).toEqual(quickRangeToDates('this_month', after))
    expect(quickRangeToDates('this_year', after)).toEqual({ from: '2026-01-01', to: '2026-07-01' })
    expect(quickRangeToDates('last_month', after)).toEqual({ from: '2026-06-01', to: '2026-06-30' })
    expect(quickRangeToDates('last_quarter', after)).toEqual(q2)
    expect(quickRangeToDates('last_year', after)).toEqual({ from: '2025-01-01', to: '2025-12-31' })
  })

  it('closes the Swiss year before UTC and includes leap day in the previous month', () => {
    vi.stubEnv('TZ', 'America/New_York')
    vi.setSystemTime(new Date('2026-12-31T23:00:00Z'))
    const newYear = todayBusinessIso()
    expect(billingPeriodContaining('annual', newYear)).toEqual({ from: '2027-01-01', to: '2027-12-31' })
    expect(quickRangeToDates('last_year', newYear)).toEqual({ from: '2026-01-01', to: '2026-12-31' })
    expect(quickRangeToDates('this_year', newYear)).toEqual({ from: '2027-01-01', to: '2027-01-01' })
    expect(quickRangeToDates('last_month', '2028-03-01')).toEqual({ from: '2028-02-01', to: '2028-02-29' })
  })
})
