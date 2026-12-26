import type { createSearch } from '../../lib/search'
import type { InvoicePeriodParticipantRow } from '../../types/api'
import { invoiceRowIssues, liveInvoice, type InvoiceRowWork } from './invoiceRowState'

export type InvoiceRowFilter = 'drafts' | 'approved' | 'sent' | 'issues' | null

export type InvoiceRowCounts = {
    all: number
    invoices: number
    drafts: number
    approved: number
    sent: number
    issues: number
    pdfs: number
}

type WorkResolver = (row: InvoicePeriodParticipantRow) => InvoiceRowWork
const noWork: WorkResolver = () => ({})

function matches(row: InvoicePeriodParticipantRow, filter: InvoiceRowFilter, work: InvoiceRowWork): boolean {
    switch (filter) {
        case 'drafts': return row.invoice?.status === 'draft'
        case 'approved': return row.invoice?.status === 'approved'
        case 'sent': return row.invoice?.status === 'sent'
        case 'issues': return invoiceRowIssues(row, work).length > 0
        default: return true
    }
}

export function invoiceRowCounts(rows: InvoicePeriodParticipantRow[], getWork: WorkResolver = noWork): InvoiceRowCounts {
    return {
        all: rows.length,
        invoices: rows.filter(row => !!row.invoice).length,
        drafts: filterInvoiceRows(rows, 'drafts', getWork).length,
        approved: filterInvoiceRows(rows, 'approved', getWork).length,
        sent: filterInvoiceRows(rows, 'sent', getWork).length,
        issues: filterInvoiceRows(rows, 'issues', getWork).length,
        pdfs: rows.filter(row => !!row.invoice?.pdf_url).length,
    }
}

export function filterInvoiceRows(
    rows: InvoicePeriodParticipantRow[],
    filter: InvoiceRowFilter,
    getWork: WorkResolver = noWork,
): InvoicePeriodParticipantRow[] {
    return filter ? rows.filter(row => matches(row, filter, getWork(row))) : rows
}

/** Match the names and references shown in the period table. A person may
 * have several rows, distinguished by the locations printed under the name. */
export function searchInvoiceRows(
    rows: InvoicePeriodParticipantRow[],
    search: ReturnType<typeof createSearch>,
    repeatedPartyIds: ReadonlySet<string>,
): InvoicePeriodParticipantRow[] {
    if (!search.text) return rows
    return rows.filter(row => search.matches(
        row.participant_name,
        row.participant_name_addition,
        row.invoice?.invoice_number,
        row.invoice?.replaces?.[0]?.invoice_number,
        !liveInvoice(row) ? row.generation_eligibility?.invoice_number : null,
        repeatedPartyIds.has(row.party_id) ? row.metering_point_labels.join(' ') : null,
        row.missing_meter_details?.length
            ? row.missing_meter_details.map(item => item.meter_id).join(' ')
            : row.missing_meter_ids.join(' '),
    ))
}
