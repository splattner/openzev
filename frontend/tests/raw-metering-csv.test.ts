import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, createElement } from 'react'
import { RawMeteringTable, rawDailySummaryCsv } from '../src/components/RawMeteringTable'
import { downloadBlob } from '../src/lib/downloadBlob'
import { renderWithProviders } from './helpers/render'
import { flush } from './pdf-test-utils'
import type { RawMeteringDailyRow } from '../src/types/api'

const api = vi.hoisted(() => ({ days: [] as RawMeteringDailyRow[] }))

vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'en' } }),
}))

vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }),
    formatShortDate: (d: string) => d,
}))

vi.mock('../src/lib/api/metering', () => ({
    fetchRawMeteringData: () => Promise.resolve(api.days),
    fetchRawMeteringDay: () => Promise.resolve([]),
}))

vi.mock('../src/lib/api/zev', () => ({
    fetchMeteringPointAssignments: () => Promise.resolve([]),
}))

vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: vi.fn() }))

const cleanups: Array<() => void> = []

async function renderTable() {
    const { container } = await renderWithProviders(createElement(RawMeteringTable, {
        meteringPointId: 'mp1', meterId: 'CH-123', dateFrom: '2026-01-01', dateTo: '2026-02-09',
        hasOut: false, canReadAssignments: false, canReadHeld: false,
    }), cleanups)
    // Settle the summary query inside act.
    for (let i = 0; i < 3; i++) await flush()
    return container
}

const downloadButton = (container: HTMLElement) => [...container.querySelectorAll('button')].find((b) =>
    b.textContent?.includes('pages.meteringData.rawTable.downloadCsv'))

afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => cleanup())
    vi.mocked(downloadBlob).mockClear()
})

describe('rawDailySummaryCsv', () => {
    it('writes one row per day with fixed columns and raw values', () => {
        expect(rawDailySummaryCsv([
            { date: '2026-01-01', in_kwh: 12.5, out_kwh: 0, readings_count: 96 },
            { date: '2026-01-02', in_kwh: 3, out_kwh: -1.25, readings_count: 95 },
        ])).toBe('date,in_kwh,out_kwh,readings_count\n2026-01-01,12.5,0,96\n2026-01-02,3,-1.25,95\n')
    })
})

describe('raw metering table CSV download', () => {
    it('exports the whole period, not just the visible page', async () => {
        // 31 January days, then 9 February days.
        api.days = Array.from({ length: 40 }, (_, i) => ({
            date: i < 31 ? `2026-01-${String(i + 1).padStart(2, '0')}` : `2026-02-${String(i - 30).padStart(2, '0')}`,
            in_kwh: i, out_kwh: 0, readings_count: 96,
        }))
        const container = await renderTable()
        expect(container.querySelectorAll('tr.raw-metering-day')).toHaveLength(31)
        expect(container.textContent).not.toContain('2026-02-09')

        await act(async () => { downloadButton(container)!.click() })
        expect(downloadBlob).toHaveBeenCalledTimes(1)
        const [blob, filename] = vi.mocked(downloadBlob).mock.calls[0]
        expect(filename).toBe('CH-123_2026-01-01_2026-02-09_daily-totals.csv')
        const lines = (await blob.text()).trimEnd().split('\n')
        expect(lines).toHaveLength(41)
        expect(lines[0]).toBe('date,in_kwh,out_kwh,readings_count')
        expect(lines[40]).toBe('2026-02-09,39,0,96')
    })

    it('offers no download when the period has no days', async () => {
        api.days = []
        const container = await renderTable()
        expect(container.textContent).toContain('pages.meteringData.noRawReadings')
        expect(downloadButton(container)).toBeUndefined()
    })
})
