import { act, createElement, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { MantineProvider } from '@mantine/core'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Invoice, InvoicePeriodParticipantRow } from '../src/types/api'

const api = vi.hoisted(() => ({ list: vi.fn(), open: vi.fn(), remove: vi.fn() }))
vi.mock('react-i18next', () => ({ useTranslation: () => ({
    t: (key: string, values?: { name?: string, number?: string, participant?: string }) => {
        if (key === 'common.deleteNamed') return key + ': ' + values?.name
        if (key === 'adminInvoices.confirmDeleteMessage') return values?.number + ' / ' + values?.participant
        return key
    },
}) }))
vi.mock('../src/lib/api/invoices', () => ({ fetchInvoices: api.list, openInvoicePdf: api.open, deleteInvoice: api.remove }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { role: 'user', memberships: [{ participants: [{ id: 'p1' }] }, { participants: [] }] } }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/appSettings', () => ({ useAppSettings: () => ({ settings: {} }), formatShortDate: (date: string) => date }))

import { InvoiceAmount, InvoicePdfCell, InvoiceStatusBadge } from '../src/components/InvoicePresentation'
import { InvoicePeriodRowsTable } from '../src/features/invoices/InvoicePeriodRowsTable'
import { AdminInvoicesContent } from '../src/pages/AdminInvoicesPage'

const invoice: Invoice = {
    id: 'i1', invoice_number: 'INV-1', zev: 'z1', zev_name: 'Community A', participant: 'p1', participant_name: 'Anna',
    period_start: '2026-02-01', period_end: '2026-02-28', status: 'sent', total_chf: '-12.30', pdf_url: '/stored.pdf', pdf_status: 'ready',
    allowed_actions: ['send_email', 'mark_paid', 'delete'],
}
const cleanups: Array<() => void> = []
afterEach(() => cleanups.splice(0).forEach(cleanup => cleanup()))
beforeEach(() => { vi.clearAllMocks(); api.list.mockResolvedValue([invoice]) })

async function mount(body: ReactNode) {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    function Location() {
        const location = useLocation()
        return createElement('output', null, JSON.stringify(location.state))
    }
    await act(async () => root.render(createElement(MemoryRouter, null,
        createElement(QueryClientProvider, { client }, createElement(MantineProvider, null, body)),
        createElement(Location),
    )))
    await act(async () => { await new Promise(resolve => setTimeout(resolve, 20)) })
    cleanups.push(() => { act(() => root.unmount()); client.clear(); container.remove() })
    return { container, client }
}

describe('shared invoice presentation', () => {
    it.each([null, undefined, '  ', 'invalid'])('omits the currency for a missing total (%s)', async value => {
        const { container } = await mount(createElement('div', { id: 'amount' }, createElement(InvoiceAmount, { value })))
        expect(container.querySelector('#amount')?.textContent).toBe('—')
        expect(container.querySelector('.invoice-currency-prefix')).toBeNull()
    })

    it('distinguishes paid, cancelled and the icon-free review flag in the admin list', async () => {
        api.list.mockResolvedValue([
            { ...invoice, status: 'cancelled', needs_data_review: true, open_data_impact_count: 1 },
            { ...invoice, id: 'i2', invoice_number: 'INV-2', status: 'paid' },
        ])
        const { container } = await mount(createElement(AdminInvoicesContent))
        const row = [...container.querySelectorAll('tbody tr')].find(row => row.querySelector('a')?.textContent === 'INV-1')!
        expect(row.querySelector('.badge-danger')?.textContent).toBe('invoice.status.cancelled')
        const review = row.querySelector('.badge-warning')!
        expect(review.textContent).toBe('pages.invoices.dataReview.badge')
        expect(review.querySelector('svg')).toBeNull()
        expect(container.querySelector('.badge-success')?.textContent).toBe('invoice.status.paid')
    })

    it.each([
        ['paid', '12.30', 'invoice.status.paid', 'badge badge-success'],
        ['cancelled', '0.00', 'invoice.status.cancelled', 'badge badge-danger'],
        ['sent', '1.00', 'invoice.status.partlyPaid', 'badge badge-tag'],
        ['draft', '0.00', 'invoice.status.draft', 'badge badge-tag'],
    ] as const)('renders the %s badge with paid amount %s', async (status, paidChf, label, className) => {
        const { container } = await mount(createElement(InvoiceStatusBadge, { status, paidChf }))
        expect(container.querySelector('span')?.textContent).toBe(label)
        expect(container.querySelector('span')?.className).toBe(className)
    })

    it.each([
        ['draft', '0.00', 'invoice.status.draft'],
        ['approved', '0.00', 'invoice.status.approved'],
        ['sent', '0.00', 'invoice.status.sent'],
        ['sent', '1.00', 'invoice.status.partlyPaid'],
        ['paid', '12.30', 'invoice.status.paid'],
        ['cancelled', '0.00', 'invoice.status.cancelled'],
        ['future-status', '0.00', 'invoice.status.future-status'],
    ] as const)('preserves %s wording in the plain status label with paid amount %s', async (status, paidChf, label) => {
        const { container } = await mount(createElement(InvoiceStatusBadge, { status, paidChf, variant: 'plain' }))
        expect(container.textContent).toContain(label)
        const className = status === 'cancelled' ? 'error-text' : label === 'invoice.status.partlyPaid' ? 'invoice-status-partly-paid'
            : ['draft', 'approved', 'sent', 'paid'].includes(status) ? `invoice-status-${status}` : 'muted'
        expect(container.querySelector('span')?.className).toBe(className)
    })

    it.each([
        ['pending', null, 'pages.invoices.pdfGenerating'],
        ['failed', null, 'pages.invoices.pdfFailed'],
        ['none', null, 'pages.invoices.pdfMissing'],
        ['ready', '/stored.pdf', 'common.openPdf'],
        ['failed', '/stored.pdf', 'common.openPdf'],
    ] as const)('preserves PDF state %s with stored file %s', async (status, url, label) => {
        const { container } = await mount(createElement(InvoicePdfCell, { invoice: { ...invoice, pdf_status: status, pdf_url: url } }))
        expect(container.textContent).toContain(label)
        const button = container.querySelector('button')
        expect(!!button).toBe(!!url)
        if (button) {
            await act(async () => button.click())
            expect(api.open).toHaveBeenCalledWith('i1')
        }
    })

    it('honours local rendering state even when a stored document exists', async () => {
        const { container } = await mount(createElement(InvoicePdfCell, { invoice, pending: true }))
        expect(container.querySelector('[role="status"]')?.textContent).toContain('pages.invoices.pdfGenerating')
        expect(container.querySelector('button')).toBeNull()
    })

    it('keeps participant rows without invoices and their metering/eligibility states', async () => {
        const base: InvoicePeriodParticipantRow = {
            participant_id: 'p1', participant_name: 'Anna', metering_data_complete: false,
            participant_kind: 'person', participant_name_addition: '', participant_valid_from: '2026-01-01',
            participant_valid_to: null, party_id: 'party-1', metering_point_labels: [],
            metering_points_total: 2, metering_points_with_data: 1, missing_meter_ids: ['CH-1'],
            missing_meter_details: [{ meter_id: 'CH-1', missing_days: 2, partial_days: 0 }],
            generation_eligibility: null, invoice: { ...invoice, last_email_status: 'failed', email_logs: [{ status: 'sent' } as never] },
        }
        const { container } = await mount(createElement(InvoicePeriodRowsTable, {
            rows: [base, { ...base, participant_id: 'p2', invoice: null },
                { ...base, participant_id: 'p3', invoice: null, generation_eligibility: { state: 'covered', invoice_id: 'old', invoice_number: 'OLD' } }],
            period: { period_start: invoice.period_start, period_end: invoice.period_end },
            getPrimaryRowAction: () => null, getRowMenuItems: () => [], getRowWork: () => ({}),
            repeatedPartyIds: new Set<string>(),
        }))
        expect(container.querySelectorAll('tbody tr')).toHaveLength(3)
        expect(container.textContent).toContain('pages.invoices.issues.metering')
        expect(container.textContent).toContain('meteringDataQuality.missingDays')
        expect(container.textContent).toContain('pages.invoices.notCreated')
        expect(container.textContent).toContain('pages.invoices.covered.label')
        // The delivery annotation wins over an older log entry.
        expect(container.querySelector('tbody tr .invoice-row-issues')?.textContent).toContain('pages.invoices.issues.delivery')
        expect(container.querySelector<HTMLElement>('tbody tr [data-step="sent"]')?.dataset.state).toBe('issue')
        expect(container.textContent).toContain('CHF −12.30')
        const link = container.querySelector('tbody a') as HTMLAnchorElement
        await act(async () => link.click())
        expect(JSON.parse(container.querySelector('output')!.textContent!)).toEqual({
            from: '/billing/invoices', period_start: '2026-02-01', period_end: '2026-02-28',
        })
    })

    it('offers Delete in the admin list only where the server allows it', async () => {
        api.list.mockResolvedValue([
            invoice,
            { ...invoice, id: 'i3', invoice_number: 'INV-3', zev_name: '' },
            // Paid: payments block deletion, for an admin too.
            { ...invoice, id: 'i2', invoice_number: 'INV-2', status: 'paid', allowed_actions: ['correct', 'adjust'] },
        ])
        const { container } = await mount(createElement(AdminInvoicesContent))
        const deleteButton = (number: string) => [...container.querySelectorAll('tbody tr')]
            .find(row => row.querySelector('a')?.textContent === number)!
            .querySelector('button.button-danger')
        expect(deleteButton('INV-1')?.getAttribute('aria-label')).toBe('common.deleteNamed: INV-1 · Community A')
        expect(deleteButton('INV-1')?.textContent).toBe('')
        expect(deleteButton('INV-2')).toBeNull()
        expect(deleteButton('INV-3')?.getAttribute('aria-label')).toBe('common.deleteNamed: INV-3')
    })

    it('refreshes the billing views and drops the cached detail after an admin deletes an invoice', async () => {
        api.remove.mockResolvedValue(undefined)
        const { container, client } = await mount(createElement(AdminInvoicesContent))
        client.setQueryData(['invoices', 'detail', 'i1'], invoice)
        client.setQueryData(['invoices', 'detail', 'i1', 'calculation-preview'], {})
        const invalidate = vi.spyOn(client, 'invalidateQueries')
        const row = [...container.querySelectorAll('tbody tr')].find(row => row.querySelector('a')?.textContent === 'INV-1')!
        await act(async () => row.querySelector<HTMLButtonElement>('button.button-danger')!.click())
        const dialog = [...document.querySelectorAll<HTMLElement>('[role="dialog"]')]
            .find(dialog => dialog.textContent?.includes('adminInvoices.confirmDeleteTitle'))!
        expect(dialog.textContent).toContain('INV-1 · Community A / Anna')
        await act(async () => dialog.querySelector<HTMLButtonElement>('button.button-danger')!.click())
        const keys = () => invalidate.mock.calls.map(([filters]) => JSON.stringify(filters?.queryKey))
        await vi.waitFor(() => {
            for (const key of ['list', 'period-overview', 'readiness', 'readiness-list', 'attention']) {
                expect(keys(), key).toContain(JSON.stringify(['invoices', key]))
            }
        })
        expect(api.remove).toHaveBeenCalledWith('i1')
        expect(client.getQueryData(['invoices', 'detail', 'i1'])).toBeUndefined()
        expect(client.getQueryData(['invoices', 'detail', 'i1', 'calculation-preview'])).toBeUndefined()
    })

    it('shows only the load error for an initial admin invoice failure', async () => {
        api.list.mockRejectedValue(new Error('Offline'))
        const { container } = await mount(createElement(AdminInvoicesContent))
        expect(container.textContent).toContain('adminInvoices.loadError')
        expect(container.textContent).not.toContain('adminInvoices.empty')
    })

    it('retains one pagination layer over the complete admin dataset and stable sorting/filtering', async () => {
        api.list.mockResolvedValue(Array.from({ length: 130 }, (_, i) => ({ ...invoice, id: `i${i}`, invoice_number: `INV-${i}`, total_chf: i.toFixed(2) })))
        const { container } = await mount(createElement(AdminInvoicesContent))
        expect(api.list).toHaveBeenCalledWith()
        expect(container.querySelectorAll('tbody tr')).toHaveLength(100)
        expect(container.querySelectorAll('.data-table')).toHaveLength(1)
        expect(container.querySelector('.data-table-footer')?.textContent).toContain('common.pagination.range')
        // One fixed page size: the footer offers no rows-per-page choice.
        expect(container.querySelector('.data-table-footer select')).toBeNull()
        const sort = [...container.querySelectorAll<HTMLButtonElement>('.data-table-sort')]
            .find(button => button.textContent?.includes('adminInvoices.total'))!
        await act(async () => sort.click())
        const firstRow = () => container.querySelector('tbody tr')!
        expect(firstRow().querySelector('code')?.textContent).toBe('INV-129')
        // The header names the currency; the cell carries only the amount.
        expect(firstRow().querySelector('td.numeric')?.textContent).toBe('129.00')
        await act(async () => container.querySelector<HTMLButtonElement>('[aria-label="common.pagination.next"]')!.click())
        expect(container.querySelectorAll('tbody tr')).toHaveLength(30)
        expect(firstRow().querySelector('code')?.textContent).toBe('INV-29')
        const input = container.querySelector('input[type="search"]') as HTMLInputElement
        await act(async () => {
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(input, 'INV-29')
            input.dispatchEvent(new Event('input', { bubbles: true }))
        })
        expect(container.querySelectorAll('tbody tr')).toHaveLength(1)
        expect(firstRow().querySelector('code')?.textContent).toBe('INV-29')
        expect(container.querySelector('.data-table-footer')).toBeNull()
    })
})
