import { beforeEach, describe, expect, it, vi } from 'vitest'
import { downloadInvoiceLines, invoiceLinesForExport } from '../src/features/invoices/invoiceLinesCsv'
import { downloadBlob } from '../src/lib/downloadBlob'
import { overview } from './fixtures/invoice-period'

vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: vi.fn() }))

const period = { zev_id: '42', period_start: '2026-01-01', period_end: '2026-01-31' }
const [first, second, missing] = overview.rows

describe('invoice lines CSV', () => {
    beforeEach(() => { vi.clearAllMocks() })

    it('exports ordered items, protecting free text and preserving signed decimals', async () => {
        const sent = {
            ...first.invoice!, participant_name: '@Müller, Zoë', invoice_number: '-001',
            total_chf: '10.81', vat_chf: '0.81', replaces: [{ id: 'old', invoice_number: 'INV-OLD' }],
        }
        const draft = { ...second.invoice!, items: second.invoice!.items!.map(item =>
            item.unit === 'month' ? { ...item, unit: '+month' } : item,
        ) }
        const result = invoiceLinesForExport({ ...overview, rows: [
            { ...first, invoice: sent }, { ...second, invoice: draft }, missing,
        ] }, period)
        if (result.state !== 'ready') throw new Error('Expected exportable invoice lines')
        downloadInvoiceLines(result)
        expect(downloadBlob).toHaveBeenCalledOnce()
        const [blob, filename] = vi.mocked(downloadBlob).mock.lastCall!
        expect(filename).toBe('invoice-lines-2026-01-01-2026-01-31-42.csv')
        expect(blob.type).toBe('text/csv;charset=utf-8')
        expect([...new Uint8Array(await blob.arrayBuffer(), 0, 3)]).toEqual([0xef, 0xbb, 0xbf])
        expect(await blob.text()).toBe(
            'zev_id,period_start,period_end,invoice_id,invoice_number,status,participant_id,participant_name,item_id,item_type,tariff_category,description,quantity,unit,unit_price_chf,amount_chf\r\n' +
            '42,2026-01-01,2026-01-31,i1,\'-001,sent,p1,"\'@Müller, Zoë",l1,local_energy,energy,"Solar, ""day""\nHT",50.0000,kWh,0.20000,10.00\r\n' +
            '42,2026-01-01,2026-01-31,i2,INV-2,draft,p2,Beat,l2,credit,energy,"\'  =SUM(1;2)",12.3456,kWh,-0.12340,-1.52\r\n' +
            '42,2026-01-01,2026-01-31,i2,INV-2,draft,p2,Beat,l3,fee,other,Monthly fee,1.0000,\'+month,11.52000,11.52\r\n',
        )
    })

    it('skips cancellations and empty zero invoices without suppressing other lines', async () => {
        const cancelled = { ...first, invoice: { ...first.invoice!, status: 'cancelled' as const } }
        const empty = { ...second, invoice: { ...second.invoice!, items: [], total_chf: '0.00' } }
        expect(invoiceLinesForExport({ ...overview, rows: [cancelled, empty, missing] }, period).state).toBe('empty')
        const result = invoiceLinesForExport({ ...overview, rows: [first, empty, missing] }, period)
        if (result.state !== 'ready') throw new Error('Expected the sent invoice')
        downloadInvoiceLines(result)
        const [file] = vi.mocked(downloadBlob).mock.lastCall!
        expect(await file.text()).toContain('INV-1')
        expect(await file.text()).not.toContain('INV-2')
    })

    it('rejects the previous overview even when its own rows agree', () => {
        expect(invoiceLinesForExport(overview, { ...period, zev_id: '43' }).state).toBe('incomplete')
        expect(invoiceLinesForExport(overview, { ...period, period_end: '2026-02-28' }).state).toBe('incomplete')
    })

    it.each([
        ['missing items', { items: undefined }],
        ['empty nonzero invoice', { items: [] }],
        ['another period', { period_end: '2026-02-28' }],
        ['another community', { zev: '43' }],
        ['another participant', { participant: 'p3' }],
    ] as const)('rejects the whole export if one invoice has %s', (_, change) => {
        const row = { ...second, invoice: { ...second.invoice!, ...change } }
        expect(invoiceLinesForExport({ ...overview, rows: [first, row, missing] }, period).state).toBe('incomplete')
    })
})
