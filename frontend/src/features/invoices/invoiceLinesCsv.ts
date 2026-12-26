import { csvBlob, csvText, formatCsv, type CsvRow } from '../../lib/csv'
import { downloadBlob } from '../../lib/downloadBlob'
import type { Invoice, InvoiceItem, InvoicePeriodOverview } from '../../types/api'
import { liveInvoice } from './invoiceRowState'

type Period = Pick<InvoicePeriodOverview, 'zev_id' | 'period_start' | 'period_end'>
type InvoiceLines = { invoice: Invoice; items: InvoiceItem[] }
type ReadyExport = Period & { state: 'ready'; invoices: InvoiceLines[] }

export function invoiceLinesForExport(overview: InvoicePeriodOverview, period: Period): ReadyExport | { state: 'empty' | 'incomplete' } {
    const { zev_id, period_start, period_end } = period
    if (overview.zev_id !== zev_id || overview.period_start !== period_start || overview.period_end !== period_end) {
        return { state: 'incomplete' }
    }

    const invoices: InvoiceLines[] = []
    for (const row of overview.rows) {
        const invoice = liveInvoice(row)
        if (!invoice) continue

        // Skipping a live invoice with missing detail would produce a partial file.
        const { items } = invoice
        if (invoice.zev !== zev_id || invoice.participant !== row.participant_id
            || invoice.period_start !== period_start || invoice.period_end !== period_end
            || !Array.isArray(items) || (!items.length && invoice.total_chf !== '0.00')) {
            return { state: 'incomplete' }
        }
        if (items.length) invoices.push({ invoice, items })
    }
    return invoices.length ? { state: 'ready', ...period, invoices } : { state: 'empty' }
}

export function downloadInvoiceLines({ zev_id, period_start, period_end, invoices }: ReadyExport) {
    const rows: CsvRow[] = [[
        'zev_id', 'period_start', 'period_end', 'invoice_id', 'invoice_number', 'status',
        'participant_id', 'participant_name', 'item_id', 'item_type', 'tariff_category',
        'description', 'quantity', 'unit', 'unit_price_chf', 'amount_chf',
    ]]
    for (const { invoice, items } of invoices) {
        for (const item of items) {
            rows.push([
                zev_id, period_start, period_end, invoice.id, csvText(invoice.invoice_number), invoice.status,
                invoice.participant, csvText(invoice.participant_name), item.id, item.item_type, item.tariff_category,
                csvText(item.description), item.quantity_kwh, csvText(item.unit), item.unit_price_chf, item.total_chf,
            ])
        }
    }
    downloadBlob(csvBlob(formatCsv(rows)), `invoice-lines-${period_start}-${period_end}-${zev_id}.csv`)
}
