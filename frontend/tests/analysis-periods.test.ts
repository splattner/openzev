import { expect, it } from 'vitest'
import { comparisonPeriod, consumptionHours, loadDuration, periodTotals } from '../src/features/analysis/consumption'
import { analysisPeriod, analysisShortcuts } from '../src/features/analysis/periods'
import type { BillingInterval, BillingRange } from '../src/lib/billingPeriod'
import { businessDayStartMs, formatBusinessIsoDate, nextIsoDate } from '../src/lib/dates'

function selection(period: BillingRange, today: string, preset?: string, compare?: string, interval: BillingInterval = 'monthly') {
    const params = new URLSearchParams({ period_start: period.from, period_end: period.to })
    if (preset) params.set('analysis_period', preset)
    if (compare) params.set('compare', compare)
    return analysisPeriod(period, today, interval, params)
}

it('uses the Swiss date at month and year rollover and only offers eligible billing intervals', () => {
    const today = formatBusinessIsoDate(new Date('2026-12-31T23:30:00Z'))
    const presets = (interval: BillingInterval) => Object.fromEntries(analysisShortcuts(today, interval).map(s => [s.id, s.range]))
    const month = { from: '2026-12-01', to: '2026-12-31' }
    const quarter = { from: '2026-10-01', to: '2026-12-31' }
    expect(presets('monthly')).toEqual({
        7: { from: '2026-12-25', to: '2026-12-31' },
        28: { from: '2026-12-04', to: '2026-12-31' },
        91: { from: '2026-10-02', to: '2026-12-31' },
        month, quarter, billing: month,
    })
    expect(presets('quarterly').billing).toEqual(quarter)
    expect(presets('semi_annual').billing).toBeUndefined()
    expect(presets('annual').billing).toBeUndefined()
})

it.each([
    ['2026-11-01', '2026-11-30', '2026-10-01', '2026-10-31'],
    ['2024-03-01', '2024-03-31', '2024-02-01', '2024-02-29'],
    ['2026-01-01', '2026-01-31', '2025-12-01', '2025-12-31'],
    ['2024-01-01', '2024-03-31', '2023-10-01', '2023-12-31'],
    ['2026-07-01', '2026-09-30', '2026-04-01', '2026-06-30'],
])('steps a completed period starting %s across real calendar boundaries', (from, to, previous, end) => {
    const period = { from, to }
    const today = '2026-12-10'
    const { calendar, compare, step } = selection(period, today)
    expect(compare).toBe('previous')
    expect(step(-1)).toEqual({ from: previous, to: end })
    expect(comparisonPeriod(period, compare, calendar)).toEqual(step(-1))
    expect(selection(step(-1), today).step(1)).toEqual(period)
})

it.each([
    ['2026-03-01', '28', 'month', 'monthly', '2026-01-04', '2026-01-01'],
    ['2026-07-01', '91', 'quarter', 'quarterly', '2025-12-31', '2026-01-01'],
] as const)('keeps coincident rolling and calendar choices distinct on %s and on reload', (today, length, id, interval, rollingStart, calendarStart) => {
    const shortcuts = analysisShortcuts(today, interval)
    const period = shortcuts.find(s => s.id === length)!.range
    expect(shortcuts.filter(s => s.range.from === period.from)).toHaveLength(3)
    const rolling = selection(period, today, length)
    expect(rolling.calendar).toBeUndefined()
    expect(selection(period, today).calendar).toBe(interval)
    expect(rolling.step(-1).from).toBe(rollingStart)
    if (length === '28') expect(analysisPeriod(period, today, interval, new URLSearchParams()).calendar).toBeUndefined()
    for (const preset of [id, 'billing']) {
        const selected = selection(period, today, preset, undefined, interval)
        expect(selected.active).toBe(preset)
        expect(selected.calendar).toBe(interval)
        expect(selected.step(-1).from).toBe(calendarStart)
        expect(selection(period, '2027-01-01', preset, 'year', interval).compare).toBe('year')
    }
})

it('retains explicit matching modes and ignores a stale or incomplete calendar choice', () => {
    const period = { from: '2026-11-01', to: '2026-11-30' }
    const today = '2026-12-01'
    const selected = selection(period, today, 'month', 'weeks')
    expect(selected.compare).toBe('weeks')
    expect(comparisonPeriod(period, selected.compare, selected.calendar)).toEqual({ from: '2026-09-27', to: '2026-10-26' })
    const current = selection(period, '2026-11-30', 'month')
    expect(current.calendar).toBeUndefined()
    expect(current.step(-1)).toEqual({ from: '2026-10-01', to: '2026-10-31' })
    expect(selection({ ...period, from: '2026-11-02' }, today, 'quarter')).toMatchObject({ calendar: undefined, compare: 'weeks' })
})

it('steps a custom length through an exact month and back without switching to calendar navigation', () => {
    const period = { from: '2026-10-01', to: '2026-10-30' }
    const today = '2026-10-31'
    const custom = selection(period, today)
    const previous = custom.step(-1)
    expect(previous).toEqual({ from: '2026-09-01', to: '2026-09-30' })
    const stepped = selection(previous, today, custom.stepPreset(previous))
    expect(stepped.active).toBeNull()
    expect(stepped.calendar).toBeUndefined()
    expect(stepped.step(1)).toEqual(period)
    expect(stepped.stepPreset(period)).toBeUndefined()
    expect(selection(previous, today).calendar).toBe('monthly')
})

const reading = (bucket_start: string, total: number) => ({
    hourly_load_coverage: 'complete' as const,
    direction: 'in' as const, bucket_start, participant_id: 'a', total_kwh: total, grid_kwh: total, local_kwh: 0,
})

it('orders equal decimal loads chronologically across the autumn fold even with unsorted shares', () => {
    const data = consumptionHours({ from: '2026-10-25', to: '2026-10-25' }, [
        reading('2026-10-25T02:00:00+01:00', 0.1),
        { ...reading('2026-10-25T02:00:00+01:00', 0.2), participant_id: 'b' },
        reading('2026-10-25T02:00:00+02:00', 0.3),
    ])
    expect(loadDuration(data).map(({ kw, repeated }) => [kw, repeated])).toEqual([[0.3, false], [0.3, true]])
})

it('keeps energy but ranks only hours with explicit eligibility for every visible share', () => {
    const data = consumptionHours({ from: '2026-06-09', to: '2026-06-10' }, [
        { ...reading('2026-06-09T00:00:00+02:00', 24), hourly_load_coverage: 'daily' },
        { ...reading('2026-06-09T15:00:00+02:00', 1), participant_id: 'b' },
        { ...reading('2026-06-10T01:00:00+02:00', 3), hourly_load_coverage: undefined },
        reading('2026-06-10T02:00:00+02:00', 2),
        { ...reading('2026-06-10T02:00:00+02:00', 1), participant_id: 'b', hourly_load_coverage: 'partial' },
        reading('2026-06-10T03:00:00+02:00', 0),
    ])
    expect(periodTotals(data)).toMatchObject({ total: 31, count: 5 })
    expect(loadDuration(data)).toEqual([{ rank: 1, kw: 0, date: '2026-06-10', hour: 3, repeated: false }])
})

function constantLoad(from: string, to: string) {
    const start = businessDayStartMs(from)
    const count = (businessDayStartMs(nextIsoDate(to)) - start) / 3600000
    return consumptionHours({ from, to }, Array.from({ length: count }, (_, i) =>
        reading(new Date(start + i * 3600000).toISOString(), 1)))
}

it('keeps the 31st, both autumn hours and actual civil days in independent totals', () => {
    expect(periodTotals(constantLoad('2026-11-01', '2026-11-30'))).toMatchObject({
        count: 720, expected: 720, days: 30, total: 720, daily: { total: 24 },
    })
    expect(periodTotals(constantLoad('2026-10-01', '2026-10-31'))).toMatchObject({
        count: 745, expected: 745, days: 31, total: 745, daily: { total: 745 / 31 },
    })
    const spring = constantLoad('2026-03-29', '2026-03-29')
    expect(loadDuration(spring)).toHaveLength(23)
    expect(periodTotals(spring)).toMatchObject({ days: 1, sparse: false, daily: { total: 23 } })
})

it('ranks real consumption hours, sums simultaneous shares, retains zeros and skips gaps and exports', () => {
    const data = consumptionHours({ from: '2026-10-25', to: '2026-10-27' }, [
        reading('2026-10-25T02:00:00+02:00', 2),
        { ...reading('2026-10-25T00:00:00Z', 1), participant_id: 'b' },
        reading('2026-10-25T02:00:00+01:00', 5),
        reading('2026-10-27T10:00:00+01:00', 0),
        { direction: 'out', bucket_start: '2026-10-26T10:00:00+01:00', total_kwh: 99, participant_id: null, feed_in_kwh: 99 },
    ])
    expect(loadDuration(data)).toEqual([
        { rank: 1, kw: 5, date: '2026-10-25', hour: 2, repeated: true },
        { rank: 2, kw: 3, date: '2026-10-25', hour: 2, repeated: false },
        { rank: 3, kw: 0, date: '2026-10-27', hour: 10, repeated: false },
    ])
    expect(periodTotals(data)).toMatchObject({
        count: 3, expected: 73, days: 3, recordedDays: 2, daily: { grid: 4 }, sparse: true,
    })
    const empty = consumptionHours({ from: '2026-10-25', to: '2026-10-25' }, [])
    expect(loadDuration(empty)).toEqual([])
    expect(periodTotals(empty).daily).toBeNull()
})
