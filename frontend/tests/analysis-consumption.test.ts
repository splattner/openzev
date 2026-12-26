import { describe, expect, it } from 'vitest'
import { compareConsumption, comparisonPeriod, consumptionHours, dailyProfile, feedInHours, gridChanges, lastCompleteDays, mean, monthlyTotals, trendPeriod } from '../src/features/analysis/consumption'

const day = (date: string) => ({ from: date, to: date })
const reading = (bucket_start: string, local: number, grid: number, participant_id: string | null = null) => ({
    direction: 'in' as const, bucket_start, participant_id, local_kwh: local, grid_kwh: grid, total_kwh: local + grid,
})

describe('Analysis periods and Swiss hours', () => {
    it('compares equal civil windows through a leap day and across the new year', () => {
        const period = lastCompleteDays('2024-03-02', 7)
        expect(period).toEqual({ from: '2024-02-24', to: '2024-03-01' })
        expect(comparisonPeriod(period, 'year')).toEqual({ from: '2023-02-25', to: '2023-03-03' })
        expect(comparisonPeriod(lastCompleteDays('2026-01-05', 7), 'previous'))
            .toEqual({ from: '2025-12-22', to: '2025-12-28' })
    })

    it('uses complete Swiss days and offers a non-overlapping weekday match for 30 days', () => {
        const fourWeeks = lastCompleteDays('2026-10-01', 28)
        expect(fourWeeks).toEqual({ from: '2026-09-03', to: '2026-09-30' })
        expect(comparisonPeriod(fourWeeks, 'previous')).toEqual(comparisonPeriod(fourWeeks, 'weeks'))
        const month = lastCompleteDays('2026-10-01', 30)
        expect(comparisonPeriod(month, 'previous')).toEqual({ from: '2026-08-02', to: '2026-08-31' })
        expect(comparisonPeriod(month, 'weeks')).toEqual({ from: '2026-07-28', to: '2026-08-26' })
    })

    it('sums participations before averaging Mondays, counts a measured zero and skips absent hours', () => {
        const data = consumptionHours({ from: '2026-06-01', to: '2026-06-15' }, [
            reading('2026-05-31T22:00:00Z', 1, 2, 'a'),
            reading('2026-06-01T00:00:00+02:00', 2, 3, 'b'),
            reading('2026-06-08T00:00:00+02:00', 0, 0, 'a'),
        ])
        expect(data.hours.size).toBe(2)
        expect(mean(data.cells[0], 'total')).toBe(4)
        expect(mean(data.cells[0], 'grid')).toBe(2.5)
        expect(mean(data.cells[1], 'total')).toBeNull()
    })

    it('counts both autumn 02:00s, skips the spring gap and keeps the following day aligned', () => {
        const autumn = consumptionHours(day('2026-10-25'), [
            reading('2026-10-25T02:00:00+02:00', 0, 2),
            reading('2026-10-25T02:00:00+01:00', 0, 4),
        ])
        const spring = consumptionHours({ from: '2026-03-29', to: '2026-03-30' }, [
            reading('2026-03-29T01:00:00Z', 1, 1),
            reading('2026-03-29T22:00:00Z', 3, 0),
        ])
        const sundayTwo = 6 * 24 + 2
        expect(autumn.expected).toBe(25)
        expect(autumn.cells[sundayTwo].count).toBe(2)
        expect(mean(autumn.cells[sundayTwo], 'grid')).toBe(3)
        expect(spring.expected).toBe(47)
        expect(spring.cells[sundayTwo].count).toBe(0)
        expect(spring.cells[sundayTwo + 1].total).toBe(2)
        expect(spring.cells[0].total).toBe(3)
    })

    it('matches by clock hour and occurrence, even if only the second autumn occurrence is present', () => {
        const autumn = consumptionHours(day('2026-10-25'), [
            reading('2026-10-25T02:00:00+01:00', 0, 4),
            reading('2026-10-25T03:00:00+01:00', 0, 2),
        ])
        const normal = consumptionHours(day('2026-10-24'), [
            reading('2026-10-24T02:00:00+02:00', 0, 7),
            reading('2026-10-24T03:00:00+02:00', 0, 5),
        ])
        const { current, earlier } = compareConsumption(autumn, normal)
        expect(current).toMatchObject({ count: 1, grid: 2 })
        expect(earlier).toMatchObject({ count: 1, grid: 5 })
        expect(earlier.profile[2].grid).toBeNull()
    })

    it('uses only matched hours on both sides and weights the share by consumed kWh', () => {
        const selected = consumptionHours(day('2026-06-08'), [
            reading('2026-06-08T07:00:00+02:00', 4, 0),
            reading('2026-06-08T08:00:00+02:00', 0, 1),
            reading('2026-06-08T09:00:00+02:00', 0, 99),
        ])
        const comparison = consumptionHours(day('2026-06-07'), [
            reading('2026-06-07T07:00:00+02:00', 0, 0),
            reading('2026-06-07T08:00:00+02:00', 0, 0),
            reading('2026-06-07T10:00:00+02:00', 44, 0),
        ])
        const { current, earlier } = compareConsumption(selected, comparison)
        expect(current).toMatchObject({ count: 2, share: 80, total: 5, local: 4, grid: 1 })
        expect(earlier).toMatchObject({ count: 2, share: null, total: 0 })
        expect(earlier.profile[7].local).toBe(0)
        expect(current.profile[9].grid).toBeNull()
        expect(compareConsumption(selected, comparison).atOldMix).toBeNull()
    })

    it('separates changing consumption from the source mix and aligns differences with the selected weekday', () => {
        const selected = consumptionHours(day('2026-06-08'), [
            reading('2026-06-08T04:00:00+02:00', 1, 5),
            reading('2026-06-08T05:00:00+02:00', 2, 2),
        ])
        const earlier = consumptionHours(day('2026-06-07'), [
            reading('2026-06-07T04:00:00+02:00', 4, 5),
            reading('2026-06-07T05:00:00+02:00', 6, 5),
        ])
        const comparison = compareConsumption(selected, earlier)
        expect(comparison.shifted).toBe(true)
        expect(comparison.atOldMix).toBe(5)
        expect(mean(comparison.differences[4], 'total')).toBe(-3)
        expect(mean(comparison.differences[5], 'grid')).toBe(-3)
        expect(mean(comparison.differences[6 * 24 + 4], 'total')).toBeNull()
    })

    it('keeps recorded zero exports distinct from missing exports and production-only hours', () => {
        const data = consumptionHours(day('2026-06-08'), [
            reading('2026-06-08T07:00:00+02:00', 0, 0),
            reading('2026-06-08T08:00:00+02:00', 0, 1),
            { direction: 'out', bucket_start: '2026-06-08T07:00:00+02:00', participant_id: null, total_kwh: 0, feed_in_kwh: 0 },
            { direction: 'out', bucket_start: '2026-06-08T09:00:00+02:00', participant_id: null, total_kwh: 3, feed_in_kwh: 3 },
        ])
        expect(data.feedIn[7]).toEqual([0])
        expect(data.feedIn[8]).toEqual([])
        expect(data.productionOnly).toBe(1)
        expect(feedInHours(data)).toEqual([{ hour: 7, value: 0, positive: 0, count: 1, expected: 1 }])
        expect(data.hours.size).toBe(2)
    })

    it('separates high historical share, recorded zero feed-in and missing production', () => {
        const current = consumptionHours({ from: '2026-06-01', to: '2026-06-03' }, [
            reading('2026-06-01T12:00:00+02:00', 1, 0),
            reading('2026-06-02T12:00:00+02:00', 2, 0),
            reading('2026-06-03T12:00:00+02:00', 3, 0),
            { direction: 'out', bucket_start: '2026-06-01T12:00:00+02:00', participant_id: null, total_kwh: 1, feed_in_kwh: 0 },
            { direction: 'out', bucket_start: '2026-06-02T12:00:00+02:00', participant_id: null, total_kwh: 6, feed_in_kwh: 4 },
        ])
        expect(feedInHours(current)[0]).toMatchObject({ value: 2, positive: 1, count: 2, expected: 3 })
        const profile = dailyProfile(current)
        expect(profile.share).toBe(100)
        expect(profile.profile[12]).toMatchObject({ local: 2, grid: 0, count: 3 })
    })

    it('reconciles ranked grid changes plus the remainder, excluding unpaired readings', () => {
        const period = { from: '2026-06-01', to: '2026-06-08' }
        const instants = ['01T17', '01T18', '01T19', '01T20', '08T18', '08T21']
        const series = (values: number[]) => consumptionHours(period, values.map((kwh, i) =>
            reading('2026-06-' + instants[i] + ':00:00+02:00', 0, kwh)))
        const comparison = compareConsumption(series([1, 4, 0, 5, 4, 99]), series([0, 0, 6, 0, 0]))
        const { changes, remainder } = gridChanges(comparison)
        expect(changes.map(row => row.grid)).toEqual([8, -6, 5])
        expect(changes[0]).toMatchObject({ index: 18, count: 2 })
        expect(remainder).toBe(1)
        expect(changes.reduce((total, row) => total + row.grid, remainder)).toBe(comparison.current.grid - comparison.earlier.grid)
    })

    it('uses 12 closed Swiss months, retaining absent months and summing live participants', () => {
        const period = trendPeriod('2026-12-31', '2026-03-27')
        expect(period).toEqual({ from: '2025-03-01', to: '2026-02-28' })
        expect(trendPeriod('2026-02-28', '2026-03-27')).toEqual(period)
        const months = monthlyTotals(period, [
            reading('2025-03-01T00:00:00+01:00', 0, 0),
            reading('2026-02-01T00:00:00+01:00', 1, 2, 'a'),
            reading('2026-02-01T00:00:00+01:00', 3, 4, 'b'),
        ])
        expect(months).toHaveLength(12)
        expect(months[0].energy?.total).toBe(0)
        expect(months[1].energy).toBeUndefined()
        expect(months[11].energy).toMatchObject({ local: 4, grid: 6, total: 10 })
        expect(months[0]).toMatchObject({ days: 1, expected: 31 })
        expect(months[1]).toMatchObject({ days: 0, expected: 30 })
        expect(months[11]).toMatchObject({ days: 1, expected: 28 })
    })
})
