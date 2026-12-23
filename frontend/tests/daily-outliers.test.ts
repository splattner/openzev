import { describe, expect, it } from 'vitest'
import { dailyOutliers } from '../src/lib/dailyOutliers'
import type { RawMeteringDailyRow } from '../src/types/api'

function day(index: number, in_kwh = 10, out_kwh = 0, readings_count = 96): RawMeteringDailyRow {
    return { date: new Date(Date.UTC(2026, 0, index)).toISOString().slice(0, 10), in_kwh, out_kwh, readings_count }
}

const steady = Array.from({ length: 13 }, (_, i) => day(i + 1))

describe('dailyOutliers', () => {
    it('needs 14 comparable days including the candidate, even for an extreme spike', () => {
        const spike = day(15, 9_000_000_000)
        expect(dailyOutliers([...steady.slice(1), spike]).inFlags.size).toBe(0)
        expect(dailyOutliers([spike, ...steady]).inFlags).toEqual(
            new Map([[spike.date, { kind: 'high', median: 10 }]]),
        )
    })

    it('allows ordinary variation and requires strictly more than three IQRs above Q3', () => {
        // Q1 = 1.1, median = 1.3, Q3 = 1.5, upper outer fence = 2.7.
        const days = Array.from({ length: 15 }, (_, i) => day(i + 1, [1.1, 1.3, 1.5][i % 3]))
        const spike = day(17, 2.7001)
        expect(dailyOutliers([...days, day(16, 2.7), spike]).inFlags).toEqual(
            new Map([[spike.date, { kind: 'high', median: 1.3 }]]),
        )
    })

    it('catches a severe drop even when subtracting three IQRs would give a zero lower fence', () => {
        // Q1 = 9, Q3 = 12. The proportional fence rounds to 3.7969 kWh.
        const days = Array.from({ length: 15 }, (_, i) => day(i + 1, [9, 11, 12][i % 3], [1, 6, 12][i % 3], 192))
        const { inFlags, outFlags } = dailyOutliers([
            ...days, day(16, 0.1, 0.1, 192), day(17, 3.7968, 6, 192), day(18, 3.7969, 6, 192),
        ])
        expect([...inFlags.keys()]).toEqual([day(16).date, day(17).date])
        // The same 0.1 kWh is unremarkable against the wider feed-in spread.
        expect(outFlags.size).toBe(0)
    })

    it('requires more than 50% and more than 1 kWh even when the spread is zero', () => {
        const days = steady.map(row => ({ ...row, out_kwh: 0.1 }))
        const { inFlags, outFlags } = dailyOutliers([
            ...days, day(14, 5, 1.1), day(15, 15, 0.0001), day(16, 4.9999, 1.1001), day(17, 15.0001),
        ])
        expect([...inFlags]).toEqual([
            [day(16).date, { kind: 'low', median: 10 }],
            [day(17).date, { kind: 'high', median: 10 }],
        ])
        expect([...outFlags.keys()]).toEqual([day(16).date])
    })

    it('does not treat absent or zero directions as a baseline or as drops', () => {
        const zeros = Array.from({ length: 30 }, (_, i) => day(15 + i, 0))
        const { inFlags, outFlags } = dailyOutliers([...steady, ...zeros, day(45, 10, 400)])
        expect(inFlags.size).toBe(0)
        expect(outFlags.size).toBe(0)
        expect(dailyOutliers([]).inFlags.size).toBe(0)
    })

    it('scores each direction independently and keeps a valid opposite total', () => {
        const days = steady.map(row => ({ ...row, out_kwh: 100, readings_count: 192 }))
        const { inFlags, outFlags } = dailyOutliers([
            ...days, day(14, 100, 10, 192), day(15, -5, 500, 192), day(16, 1, 100, 192),
        ])
        expect([...inFlags]).toEqual([
            [day(14).date, { kind: 'high', median: 10 }],
            [day(16).date, { kind: 'low', median: 10 }],
        ])
        expect([...outFlags]).toEqual([
            [day(14).date, { kind: 'low', median: 100 }],
            [day(15).date, { kind: 'high', median: 100 }],
        ])
    })

    it('compares the same total against separate baselines for two populated count groups', () => {
        const combined = steady.map((_, i) => day(i + 15, 100, 20, 192))
        const { inFlags } = dailyOutliers([...steady, day(14, 35), ...combined, day(28, 35, 20, 192)])
        expect([...inFlags]).toEqual([
            [day(14).date, { kind: 'high', median: 10 }],
            [day(28).date, { kind: 'low', median: 100 }],
        ])
    })

    it('can only group a partial quarter-hour series by its reported combined count', () => {
        // 48 readings can also mean two complete hourly streams.
        const partial = day(14, 1, 0, 48)
        expect(dailyOutliers([...steady, partial]).inFlags.size).toBe(0)
        const hourly = steady.map(row => ({ ...row, out_kwh: 2, readings_count: 48 }))
        expect(dailyOutliers([...hourly, partial]).inFlags.get(partial.date)?.kind).toBe('low')
    })

    it('excludes invalid totals, missing or partial days and other reading frequencies on both sides of the comparison', () => {
        const invalid = [
            ...[-50, NaN, Infinity, Number.MAX_VALUE].map((value, i) => day(20 + i, value)),
            ...[0, -1, 0.5, NaN, 1, 24, 95, 97, 120].map((count, i) => day(25 + i, 100, 0, count)),
            { ...day(34, 100), date: 'invalid' },
            { ...day(35, 100), date: '9999-12-31' },
        ]
        expect(dailyOutliers([...steady, day(14), ...invalid]).inFlags.size).toBe(0)
        expect(dailyOutliers([...steady.slice(1), ...invalid, day(14, 100)]).inFlags.size).toBe(0)
    })

    it('compares quarter-hourly Swiss clock-change days with ordinary days at the same frequency', () => {
        const spring = { ...day(14, 100, 0, 92), date: '2026-03-29' }
        const autumn = { ...day(15, 100, 0, 100), date: '2026-10-25' }
        expect([...dailyOutliers([...steady, spring, autumn]).inFlags.keys()]).toEqual([spring.date, autumn.date])
        expect(dailyOutliers([...steady, { ...autumn, readings_count: 96 }]).inFlags.size).toBe(0)
    })
})
