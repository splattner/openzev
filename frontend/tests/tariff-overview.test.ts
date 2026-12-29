import { describe, it, expect, vi } from 'vitest'
import { tariffOverviewParams } from '../src/features/tariffs/tariffOverview'
import { downloadTariffOverview } from '../src/lib/api/invoices'
import { api } from '../src/lib/api/client'

vi.mock('../src/lib/api/client', () => ({ API_BASE_URL: '/api/v1', api: { get: vi.fn() } }))

describe('tariffOverviewParams', () => {
    it('maps the "valid" validity filter to scope=valid', () => {
        expect(tariffOverviewParams('zev-1', 'valid')).toEqual({ zev_id: 'zev-1', scope: 'valid' })
    })

    it('maps the "all" validity filter to scope=all', () => {
        expect(tariffOverviewParams('zev-1', 'all')).toEqual({ zev_id: 'zev-1', scope: 'all' })
    })

    it('sends the chosen date with the valid overview only', () => {
        expect(tariffOverviewParams('zev-1', 'valid', '2027-01-01')).toEqual({ zev_id: 'zev-1', scope: 'valid', as_of: '2027-01-01' })
        expect(tariffOverviewParams('zev-1', 'all', '2027-01-01')).toEqual({ zev_id: 'zev-1', scope: 'all' })
    })
})

it('uses the PDF effective date from the server even after Swiss midnight', async () => {
    vi.useFakeTimers({ now: new Date('2026-12-31T23:00:01Z') })
    try {
        const blob = new Blob()
        const filename = 'tariff-overview-2026-12-31.pdf'
        vi.mocked(api.get).mockResolvedValue({ data: blob, headers: { 'content-disposition': `attachment; filename="${filename}"` } })
        const download = downloadTariffOverview({ zev_id: 'zev-1' })
        expect(await download).toEqual({ blob, filename })
    } finally {
        vi.useRealTimers()
    }
})
