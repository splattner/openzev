import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, createElement, useState } from 'react'
import { RawMeteringTable, rawDailySummaryCsv } from '../src/components/RawMeteringTable'
import { queryKeys } from '../src/lib/api/queryKeys'
import { downloadBlob } from '../src/lib/downloadBlob'
import { renderWithProviders } from './helpers/render'
import { deferred, flush } from './pdf-test-utils'

const api = vi.hoisted(() => ({ summary: vi.fn(), readings: vi.fn() }))

vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'en' } }),
}))

vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }),
    formatShortDate: (d: string) => d,
}))

vi.mock('../src/lib/api/metering', () => ({
    fetchRawMeteringData: api.summary,
    fetchRawMeteringDay: () => Promise.resolve([]),
    fetchRawReadingsCsv: api.readings,
}))

vi.mock('../src/lib/api/zev', () => ({
    fetchMeteringPointAssignments: () => Promise.resolve([]),
}))

vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: vi.fn() }))

const cleanups: Array<() => void> = []

const props = {
    meteringPointId: 'mp1', meterId: 'CH-123', dateFrom: '2026-01-01', dateTo: '2026-02-09',
    hasOut: false, canReadAssignments: false, canReadHeld: false,
}
const days = [{ date: '2026-01-01', in_kwh: 1, out_kwh: 0, readings_count: 1 }]

async function renderTable(dateTo = props.dateTo) {
    const table = await renderWithProviders(createElement(RawMeteringTable, { ...props, dateTo }), cleanups)
    // Settle the summary query inside act.
    for (let i = 0; i < 3; i++) await flush()
    return table
}

const downloadButton = (container: HTMLElement) => [...container.querySelectorAll('button')].find((b) =>
    b.textContent?.includes('pages.meteringData.rawTable.downloadCsv'))

const readingsButton = (container: HTMLElement) => [...container.querySelectorAll('button')].find((b) =>
    b.textContent?.includes('pages.meteringData.rawTable.downloadReadingsCsv'))

beforeEach(() => {
    api.summary.mockResolvedValue(days)
})

afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => cleanup())
    api.summary.mockReset()
    api.readings.mockReset()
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
        api.summary.mockResolvedValue(Array.from({ length: 40 }, (_, i) => ({
            date: i < 31 ? `2026-01-${String(i + 1).padStart(2, '0')}` : `2026-02-${String(i - 30).padStart(2, '0')}`,
            in_kwh: i, out_kwh: 0, readings_count: 96,
        })))
        const { container } = await renderTable()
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

    it('requests individual readings once for the selected period and saves the returned file', async () => {
        const request = deferred<Blob>()
        api.readings.mockReturnValueOnce(request.promise)
        const { container } = await renderTable()
        expect(api.readings).not.toHaveBeenCalled()
        const button = readingsButton(container)!
        await act(async () => { button.click() })
        await flush()
        expect(button.disabled).toBe(true)
        expect(readingsButton(container)).toBe(button)
        expect(button.getAttribute('aria-busy')).toBe('true')
        expect(api.readings).toHaveBeenCalledExactlyOnceWith({
            meteringPoint: 'mp1', dateFrom: '2026-01-01', dateTo: '2026-02-09',
            signal: expect.any(AbortSignal),
        })
        const blob = new Blob(['timestamp,direction'], { type: 'text/csv' })
        await act(async () => { request.resolve(blob) })
        await flush()
        expect(downloadBlob).toHaveBeenCalledWith(blob, 'CH-123_2026-01-01_2026-02-09_readings.csv')
        expect(button.disabled).toBe(false)
    })

    it('keeps daily totals available and lets the user retry a failed readings download', async () => {
        api.readings.mockRejectedValueOnce(new Error()).mockResolvedValueOnce(new Blob())
        const { container } = await renderTable()
        await act(async () => { readingsButton(container)!.click() })
        await flush()
        expect(downloadBlob).not.toHaveBeenCalled()
        expect(downloadButton(container)?.disabled).toBe(false)
        const alert = container.querySelector('[role="alert"]')!
        expect(alert.textContent).toContain('pages.meteringData.rawTable.readingsCsvError')
        await act(async () => { alert.querySelector('button')!.click() })
        await flush()
        expect(downloadBlob).toHaveBeenCalledTimes(1)
        expect(container.querySelector('[role="alert"]')).toBeNull()
    })

    it('finishes an active download when the summary refresh fails', async () => {
        const request = deferred<Blob>()
        api.readings.mockReturnValueOnce(request.promise)
        const { container, client } = await renderTable()
        await act(async () => { readingsButton(container)!.click() })
        api.summary.mockRejectedValueOnce(new Error())
        await act(async () => { await client.invalidateQueries() })
        await flush()
        expect(container.textContent).toContain('common.refreshError')
        expect(readingsButton(container)).toBeUndefined()
        await act(async () => { request.resolve(new Blob()) })
        await flush()
        expect(downloadBlob).toHaveBeenCalledTimes(1)
    })

    it('cancels a download when switching to a meter with a cached summary', async () => {
        const request = deferred<Blob>()
        api.readings.mockReturnValueOnce(request.promise)
        function SwitchMeter() {
            const [id, setId] = useState('mp1')
            return createElement('div', null,
                createElement('button', { onClick: () => setId('mp2') }, 'Switch'),
                createElement(RawMeteringTable, { ...props, meteringPointId: id, meterId: id }))
        }
        const { container } = await renderWithProviders(createElement(SwitchMeter), cleanups, (client) => {
            for (const id of ['mp1', 'mp2']) {
                client.setQueryData(queryKeys.metering.rawData(id, props.dateFrom, props.dateTo), days)
            }
        })
        await act(async () => { readingsButton(container)!.click() })
        await act(async () => { container.querySelector('button')!.click() })
        expect(api.readings.mock.calls[0][0].signal.aborted).toBe(true)
        expect(readingsButton(container)?.disabled).toBe(false)
        await act(async () => { request.resolve(new Blob()) })
        await flush()
        expect(downloadBlob).not.toHaveBeenCalled()
    })

    it('does not save a late response after leaving the table', async () => {
        const request = deferred<Blob>()
        api.readings.mockReturnValueOnce(request.promise)
        const { container } = await renderTable()
        await act(async () => { readingsButton(container)!.click() })
        cleanups.splice(0).forEach((cleanup) => cleanup())
        expect(api.readings.mock.calls[0][0].signal.aborted).toBe(true)
        await act(async () => { request.resolve(new Blob()) })
        await flush()
        expect(downloadBlob).not.toHaveBeenCalled()
    })

    it('limits individual readings to 3660 inclusive days without limiting daily totals', async () => {
        const atLimit = await renderTable('2036-01-08')
        expect(readingsButton(atLimit.container)?.disabled).toBe(false)
        const { container } = await renderTable('2036-01-09')
        expect(readingsButton(container)?.disabled).toBe(true)
        expect(container.textContent).toContain('pages.meteringData.rawTable.readingsCsvLimit')
        expect(downloadButton(container)?.disabled).toBe(false)
    })

    it('offers no download when the period has no days', async () => {
        api.summary.mockResolvedValue([])
        const { container } = await renderTable()
        expect(container.textContent).toContain('pages.meteringData.noRawReadings')
        expect(downloadButton(container)).toBeUndefined()
        expect(readingsButton(container)).toBeUndefined()
    })
})
