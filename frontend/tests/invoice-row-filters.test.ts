import { describe, expect, it } from 'vitest'
import type { Invoice, InvoicePeriodParticipantRow } from '../src/types/api'
import { createSearch } from '../src/lib/search'
import { filterInvoiceRows, invoiceRowCounts, searchInvoiceRows } from '../src/features/invoices/invoiceRowFilters'
import { invoiceRowIssues, invoiceRowProgress } from '../src/features/invoices/invoiceRowState'
import { repeatedParties } from '../src/lib/participantFormat'

const invoice: Invoice = {
    id: 'i1', invoice_number: 'INV-1', zev: 'z1', zev_name: 'Community A', participant: 'p1', participant_name: 'Anna',
    period_start: '2026-02-01', period_end: '2026-02-28', status: 'sent', total_chf: '12.30', pdf_url: '/stored.pdf',
}
const eligible = { state: 'eligible', invoice_id: null, invoice_number: null } as const
const base: InvoicePeriodParticipantRow = {
    participant_id: 'p1', participant_name: 'Anna', participant_email: 'anna@example.test', metering_data_complete: true,
    participant_kind: 'person', participant_name_addition: '', participant_valid_from: '2026-01-01',
    participant_valid_to: null, party_id: 'party-1', metering_point_labels: [],
    metering_points_total: 1, metering_points_with_data: 1, missing_meter_ids: [], generation_eligibility: null,
    invoice: { ...invoice },
}

const rows: InvoicePeriodParticipantRow[] = [
    // Sent invoice with a stored document.
    base,
    // Draft without a document yet.
    { ...base, generation_eligibility: eligible, participant_id: 'p2', invoice: { ...invoice, id: 'i2', status: 'draft', pdf_url: null } },
    // Approved, document pending, last email failed: an issue.
    { ...base, participant_id: 'p3', invoice: { ...invoice, id: 'i3', status: 'approved', pdf_url: null, pdf_status: 'pending', last_email_status: 'failed' } },
    // No invoice at all: a candidate with missing data (an issue) and a covered period.
    { ...base, participant_id: 'p4', invoice: null, generation_eligibility: { state: 'eligible', invoice_id: null, invoice_number: null }, metering_data_complete: false },
    { ...base, participant_id: 'p5', invoice: null, generation_eligibility: { state: 'covered', invoice_id: 'old', invoice_number: 'OLD' } },
]

const ids = (list: InvoicePeriodParticipantRow[]) => list.map((row) => row.participant_id)
const states = (row: InvoicePeriodParticipantRow) =>
    Object.fromEntries((invoiceRowProgress(row) ?? []).map(({ step, state }) => [step, state]))

const search = (period: InvoicePeriodParticipantRow[], term: string) =>
    searchInvoiceRows(period, createSearch(term), repeatedParties(period.map(row => row.party_id)))

describe('invoice row filters', () => {
    it('matches visible names and invoice references in any order, ignoring case and accents', () => {
        const period = [
            { ...base, participant_name: 'Léa Müller', participant_name_addition: 'Joël',
                invoice: { ...invoice, replaces: [{ id: 'replaced', invoice_number: 'R-922' }] } },
            rows[4],
        ]
        expect(search(period, '  ')).toBe(period)
        expect(ids(search(period, 'joel   INV-1 muller'))).toEqual(['p1'])
        expect(ids(search(period, 'r-922 lea'))).toEqual(['p1'])
        expect(ids(search(period, 'old'))).toEqual(['p5'])
        expect(search(period, 'anna@example.test')).toEqual([])
    })

    it('distinguishes multiple participations by their meter labels and missing meter IDs', () => {
        const period = [
            { ...base, metering_point_labels: ['Wohnung 4'] },
            { ...rows[3], metering_point_labels: ['Tiefgarage'], missing_meter_ids: ['CH-456'] },
        ]
        expect(ids(search(period, 'wohnung'))).toEqual(['p1'])
        expect(ids(search(period, 'anna garage ch-45'))).toEqual(['p4'])
    })

    it('only indexes the references and meter information displayed on the row', () => {
        const row: InvoicePeriodParticipantRow = {
            ...base,
            invoice: { ...invoice, replaces: [
                { id: 'r1', invoice_number: 'FIRST' }, { id: 'r2', invoice_number: 'SECOND' },
            ] },
            generation_eligibility: { state: 'blocked', invoice_id: 'other', invoice_number: 'BLOCKER' },
            metering_point_labels: ['Garage'],
            missing_meter_details: [{ meter_id: 'CH-123', missing_days: 1, partial_days: 0 }],
            missing_meter_ids: ['CH-456'],
        }
        expect(search([row], 'FIRST CH-123')).toEqual([row])
        for (const hidden of ['SECOND', 'BLOCKER', 'Garage', 'CH-456']) {
            expect(search([row], hidden), hidden).toEqual([])
        }
        expect(search([{ ...row, invoice: null }], 'BLOCKER')).toHaveLength(1)
    })

    it('keeps reading corrections in Issues even after payment', () => {
        const corrected = { ...base, invoice: { ...invoice, status: 'paid', needs_data_review: true } }
        expect(invoiceRowCounts([corrected]).issues).toBe(1)
        expect(filterInvoiceRows([corrected], 'issues')).toEqual([corrected])
        expect(invoiceRowProgress(corrected)?.[0]).toEqual({ step: 'metering', state: 'issue', reason: 'correction' })
        expect(states(corrected).paid).toBe('done')
        expect(states({ ...corrected, invoice: { ...corrected.invoice, needs_data_review: false } }).metering).toBe('done')
    })

    it('counts exactly the rows each segment and batch action names', () => {
        expect(invoiceRowCounts(rows)).toEqual({ all: 5, invoices: 3, drafts: 1, approved: 1, sent: 1, issues: 2, pdfs: 1 })
    })

    it('filters to the counted rows for every segment', () => {
        expect(ids(filterInvoiceRows(rows, 'drafts'))).toEqual(['p2'])
        expect(ids(filterInvoiceRows(rows, 'approved'))).toEqual(['p3'])
        expect(ids(filterInvoiceRows(rows, 'sent'))).toEqual(['p1'])
        expect(ids(filterInvoiceRows(rows, 'issues'))).toEqual(['p3', 'p4'])
    })

    it('removes a retried PDF failure from both Issues membership and its count', () => {
        const failed = { ...base, generation_eligibility: eligible, invoice: { ...invoice, status: 'draft', pdf_url: null, pdf_status: 'failed' as const } }
        const work = () => ({ pdfPending: true })
        expect(invoiceRowCounts([failed]).issues).toBe(1)
        expect(invoiceRowCounts([failed], work).issues).toBe(0)
        expect(filterInvoiceRows([failed], 'issues', work)).toEqual([])
        expect(invoiceRowIssues(failed, work())).toEqual([])
    })

    it('keeps the unfiltered period intact and returns the same rows unfiltered', () => {
        expect(filterInvoiceRows(rows, null)).toBe(rows)
        // A covered or un-invoiced row is only hidden by the filter that excludes it.
        expect(filterInvoiceRows(rows, 'drafts')).not.toContain(rows[3])
    })
})

describe('invoice row state', () => {
    it('walks a row through the workflow steps in order', () => {
        const draft = { ...base, generation_eligibility: eligible, invoice: { ...invoice, status: 'draft' } }
        expect(invoiceRowProgress(draft)?.map(({ step }) => step)).toEqual(['metering', 'invoice', 'approved', 'sent', 'paid'])
        expect(states(draft)).toEqual({ metering: 'done', invoice: 'done', approved: 'open', sent: 'open', paid: 'open' })
        expect(states({ ...base, invoice: { ...invoice, status: 'paid' } }))
            .toEqual({ metering: 'done', invoice: 'done', approved: 'done', sent: 'done', paid: 'done' })
        // Marked as sent without an email still counts as sent.
        expect(states(base).sent).toBe('done')
    })

    it('shows delivery under way and failed, and only while delivery is the operator\'s concern', () => {
        const approved = { ...base, invoice: { ...invoice, status: 'approved' } }
        expect(states({ ...approved, invoice: { ...approved.invoice, last_email_status: 'pending' } }).sent).toBe('active')
        expect(states({ ...approved, invoice: { ...approved.invoice, last_email_status: 'failed' } }).sent).toBe('issue')
        // Delivery unknown asks for a decision until the invoice is marked as sent or sent again.
        const undecided = { ...approved, invoice: { ...approved.invoice, last_email_status: 'unknown' as const } }
        expect(states(undecided).sent).toBe('issue')
        expect(invoiceRowIssues(undecided)).toContain('deliveryUnknown')
        expect(invoiceRowIssues(undecided, { sending: true })).not.toContain('deliveryUnknown')
        expect(invoiceRowIssues({ ...undecided, invoice: { ...undecided.invoice, status: 'sent' } })).toEqual([])
        // The annotation wins over older logs; logs answer when it is missing.
        expect(states({ ...base, invoice: { ...invoice, last_email_status: 'failed', email_logs: [{ status: 'sent' } as never] } }).sent).toBe('issue')
        expect(states({ ...base, invoice: { ...invoice, email_logs: [
            { id: 'old', status: 'failed', created_at: '2026-01-01T10:00:00Z' } as never,
            { id: 'new', status: 'sent', created_at: '2026-01-01T11:00:00Z' } as never,
        ] } }).sent).toBe('done')
        // A paid invoice is settled: a later failed resend is not a problem.
        const paid = { ...base, invoice: { ...invoice, status: 'paid', last_email_status: 'failed' as const } }
        expect(states(paid).sent).toBe('done')
        expect(invoiceRowIssues(paid)).toEqual([])
    })

    it('shows zero assigned meters without flagging a data gap at any invoice stage', () => {
        const unassigned = { ...base, metering_points_total: 0, metering_points_with_data: 0, metering_data_complete: false }
        for (const status of [null, 'draft', 'approved', 'sent', 'paid']) {
            const generation_eligibility = !status || status === 'draft' ? eligible : null
            const row = { ...unassigned, generation_eligibility, invoice: status ? { ...invoice, status } : null }
            expect(invoiceRowIssues(row)).toEqual([])
            expect(invoiceRowCounts([row]).issues).toBe(0)
            expect(invoiceRowProgress(row)![0]).toEqual({ step: 'metering', state: 'done', reason: 'noMeters' })
        }
    })

    it('flags drafts outside membership for review before approval', () => {
        const historical = { ...base, participant_valid_from: '2026-03-01', invoice: { ...invoice, status: 'draft' } }
        expect(invoiceRowIssues(historical)).toEqual(['outsideMembership'])
        expect(states(historical).approved).toBe('issue')
    })

    it('flags an approved invoice nobody can be emailed', () => {
        const row = { ...base, participant_email: '', invoice: { ...invoice, status: 'approved' } }
        expect(invoiceRowIssues(row)).toEqual(['noEmail'])
        expect(invoiceRowProgress(row)!.find(step => step.step === 'sent')).toMatchObject({ state: 'issue', reason: 'noEmail' })
        expect(invoiceRowIssues({ ...row, invoice: { ...invoice, status: 'sent' } })).toEqual([])
    })

    it('shows local sending and hides an old delivery failure while it is retried', () => {
        const failed = { ...base, participant_email: 'a@example.test',
            invoice: { ...invoice, status: 'approved', last_email_status: 'failed' as const } }
        expect(invoiceRowIssues(failed)).toEqual(['delivery'])
        expect(invoiceRowIssues(failed, { sending: true })).toEqual([])
        expect(invoiceRowProgress(failed, { sending: true })!.find(step => step.step === 'sent'))
            .toMatchObject({ state: 'active', reason: 'sending' })
    })

    it('reports every problem a row has, once', () => {
        expect(invoiceRowIssues(base)).toEqual([])
        expect(invoiceRowIssues({
            ...base, metering_data_complete: false,
            invoice: { ...invoice, status: 'approved', pdf_url: null, pdf_status: 'failed', last_email_status: 'failed' },
        })).toEqual(['metering', 'pdf', 'delivery'])
        // A stored older document outlives a failed re-render.
        expect(invoiceRowIssues({ ...base, invoice: { ...invoice, pdf_status: 'failed' } })).toEqual([])
    })

    it('treats a blocked row without an invoice as locked, a covered one as having no workflow', () => {
        const blocked = { ...base, invoice: null, generation_eligibility: { state: 'blocked' as const, invoice_id: 'x', invoice_number: 'X' } }
        expect(states(blocked).invoice).toBe('issue')
        expect(invoiceRowIssues(blocked)).toEqual(['conflict'])
        // A draft whose regeneration is blocked still bills the period.
        expect(invoiceRowIssues({ ...blocked, invoice: { ...invoice, status: 'draft' } })).toEqual([])

        const covered = { ...base, invoice: null, generation_eligibility: { state: 'covered' as const, invoice_id: 'x', invoice_number: 'X' } }
        expect(invoiceRowProgress(covered)).toBeNull()
        // A cancelled invoice no longer bills the period.
        expect(invoiceRowProgress({ ...covered, invoice: { ...invoice, status: 'cancelled' } })).toBeNull()
        expect(states({ ...base, invoice: { ...invoice, status: 'cancelled' }, generation_eligibility: { state: 'eligible', invoice_id: null, invoice_number: null } }))
            .toEqual({ metering: 'done', invoice: 'open', approved: 'open', sent: 'open', paid: 'open' })
    })
})

describe('invoice step reasons', () => {
    const reasons = (row: InvoicePeriodParticipantRow, work = {}) =>
        Object.fromEntries((invoiceRowProgress(row, work) ?? []).filter(({ reason }) => reason).map(({ step, reason }) => [step, reason]))

    it('names the problem behind every step in trouble', () => {
        expect(reasons({
            ...base, metering_data_complete: false,
            invoice: { ...invoice, status: 'approved', pdf_url: null, pdf_status: 'failed', last_email_status: 'failed' },
        })).toEqual({ metering: 'metering', invoice: 'pdf', sent: 'delivery' })
        expect(reasons({ ...base, invoice: null, generation_eligibility: { state: 'blocked', invoice_id: 'x', invoice_number: 'X' } }))
            .toEqual({ invoice: 'conflict' })
    })

    it('names the work under way, which outranks an older failure', () => {
        const noInvoice = { ...base, invoice: null, generation_eligibility: { state: 'eligible' as const, invoice_id: null, invoice_number: null } }
        expect(invoiceRowProgress(noInvoice, { generating: true })?.[1]).toEqual({ step: 'invoice', state: 'active', reason: 'generating' })
        const failed = { ...base, generation_eligibility: eligible, invoice: { ...invoice, status: 'draft', pdf_url: null, pdf_status: 'failed' as const } }
        expect(reasons(failed, { pdfPending: true })).toEqual({ invoice: 'pdfPending' })
        expect(invoiceRowIssues(failed, { pdfPending: true })).toEqual([])
        expect(reasons({ ...base, invoice: { ...invoice, status: 'approved', last_email_status: 'pending' } })).toEqual({ sent: 'sending' })
    })
})

describe('repeated parties', () => {
    it('finds the parties holding more than one row', () => {
        expect([...repeatedParties(['x', 'y', 'x', 'z', undefined, undefined])]).toEqual(['x'])
    })
})
