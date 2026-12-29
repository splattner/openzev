import { describe, expect, it } from 'vitest'
import { formatStoredInterval } from '../src/features/imports/importUtils'
import type { AppSettings } from '../src/types/api'

const settings = { date_time_format: 'dd.MM.yyyy HH:mm' } as AppSettings
const format = (start: string | null, minutes: number | null = 15) => formatStoredInterval(start, minutes, settings)

describe('formatStoredInterval', () => {
    it('shows the interval in Swiss time across midnight', () => {
        expect(format('2026-01-31T22:45:00+00:00')).toBe('31.01.2026 23:45–00:00')
        expect(format('2026-07-01T10:00:00+00:00', 60)).toBe('01.07.2026 12:00–13:00')
    })

    it('shows both ends as a Swiss clock does at the clock changes', () => {
        expect(format('2026-03-29T00:45:00+00:00')).toBe('29.03.2026 01:45–03:00')
        expect(format('2026-10-25T00:45:00+00:00')).toBe('25.10.2026 02:45\u00a0GMT+02:00\u00a0– 02:00\u00a0GMT+01:00')
    })

    it('distinguishes both passes through the autumn hour', () => {
        expect(format('2026-10-25T00:00:00Z')).toContain('02:00\u00a0GMT+02:00')
        expect(format('2026-10-25T01:00:00Z')).toContain('02:00\u00a0GMT+01:00')
        expect(format('2026-10-25T00:00:00Z', 60)).toBe('25.10.2026 02:00\u00a0GMT+02:00\u00a0– 02:00\u00a0GMT+01:00')
    })

    it('shows only the start while the interval is unknown, and a dash without a reading', () => {
        expect(format('2026-01-31T22:45:00+00:00', null)).toBe('31.01.2026 23:45')
        expect(format(null)).toBe('-')
        expect(format('invalid')).toBe('-')
    })
})
