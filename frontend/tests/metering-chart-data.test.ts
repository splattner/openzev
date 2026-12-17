import { describe, expect, it } from 'vitest'
import { chartGaps, linePoints, tickIndices } from '../src/features/meteringPoints/chartData'

const point = (bucket: string) => ({ bucket, in_kwh: 1, out_kwh: 0 })

describe('metering chart data', () => {
    it('breaks lines at absent hours and retains isolated readings without inventing zeroes', () => {
        const data = [1, 2, 12, 14, 15].map(hour => point(new Date(Date.UTC(2026, 0, 1, hour)).toISOString()))
        const points = linePoints(data, chartGaps(data, 'hour'), 400)
        expect(points.map(p => p.in_kwh)).toEqual([1, 1, null, 1, null, 1, 1])
        expect(points.filter(p => p.isolated).map(p => p.index)).toEqual([2])
    })

    it('uses elapsed hours but Zurich calendar days and months across clock changes', () => {
        const hours = ['2026-10-25T02:00+02:00', '2026-10-25T02:00+01:00'].map(point)
        expect(chartGaps(hours, 'hour').size).toBe(0)
        const days = ['2026-03-29T00:00+01:00', '2026-03-30T00:00+02:00',
            '2026-10-25T00:00+02:00', '2026-10-26T00:00+01:00'].map(point)
        expect([...chartGaps(days, 'day')]).toEqual([2])
        const months = ['2025-12-01T00:00+01:00', '2026-01-01T00:00+01:00', '2026-03-01T00:00+01:00'].map(point)
        expect([...chartGaps(months, 'month')]).toEqual([2])
    })

    it('bounds dense annual and multi-year plots by width and preserves both series’ extrema', () => {
        const data = Array.from({ length: 61368 }, () => point(''))
        data[1].in_kwh = 10
        data[2].in_kwh = 0
        data[3].out_kwh = 20
        for (const count of [8760, data.length]) {
            const points = linePoints(data.slice(0, count), new Set([5]), 240)
            expect(points.length).toBeLessThanOrEqual(240 * 4 + 3)
            expect(points.slice(0, 5).map(p => p.index)).toEqual([0, 1, 2, 3, 4.5])
            expect(points.at(-1)?.index).toBe(count - 1)
            const ticks = tickIndices(count, 240)
            expect(ticks).toHaveLength(4)
            expect(ticks.at(-1)).toBe(count - 1)
        }
    })
})
