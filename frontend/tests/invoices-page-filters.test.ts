import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Invoice, InvoicePeriodParticipantRow } from '../src/types/api'
import { setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

const api = vi.hoisted(() => ({ overview: vi.fn(), generateAll: vi.fn() }))
const session = vi.hoisted(() => ({ userId: 1, zevId: '42', relation: 'manager' }))

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        // Keep the params in the text so counts stay assertable.
        t: (key: string, params?: Record<string, unknown>) => (params ? `${key}(${JSON.stringify(params)})` : key),
        i18n: { language: 'en' },
    }),
}))
vi.mock('../src/lib/auth', () => ({
    useAuth: () => ({ user: { id: session.userId, role: 'user', memberships: [] }, isAuthenticated: true, isLoading: false }),
}))
vi.mock('../src/lib/managedZev', () => {
    const useScope = () => ({
        selectedZevId: session.zevId, relation: session.relation, isLoading: false, isError: false, isFetching: false,
        refetch: vi.fn(),
        selectedZev: { id: session.zevId, name: 'Review ZEV', billing_interval: 'monthly', start_date: '2026-01-01' },
    })
    return { useManagedZev: useScope, useOptionalManagedZev: useScope }
})
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }),
    formatShortDate: (value: string) => value,
    formatDateTime: (value: string) => value,
}))
vi.mock('../src/lib/api/invoices', async importOriginal => ({
    ...await importOriginal(),
    fetchInvoicePeriodOverview: api.overview,
    generateInvoicesForZev: api.generateAll,
    openInvoicePdf: vi.fn(),
}))

import { InvoicesContent } from '../src/pages/InvoicesPage'

const invoice: Invoice = {
    id: 'i1', invoice_number: 'INV-1', zev: '42', zev_name: 'Review ZEV', participant: 'p1', participant_name: 'Anna',
    period_start: '2026-01-01', period_end: '2026-01-31', status: 'sent', total_chf: '10.00', pdf_url: '/stored.pdf',
    allowed_actions: ['send_email', 'mark_paid', 'record_payment'],
}
const rows: InvoicePeriodParticipantRow[] = [
    // Sent invoice with a stored PDF.
    {
        participant_id: 'p1', participant_name: 'Anna', metering_data_complete: true, metering_points_total: 1,
        participant_kind: 'person', participant_name_addition: '', participant_valid_from: '2026-01-01',
        participant_valid_to: null, party_id: 'party-1', metering_point_labels: [],
        metering_points_with_data: 1, missing_meter_ids: [], generation_eligibility: null, invoice: { ...invoice },
    },
    // Draft without a document.
    {
        participant_id: 'p2', participant_name: 'Beat', metering_data_complete: true, metering_points_total: 1,
        participant_kind: 'person', participant_name_addition: '', participant_valid_from: '2026-01-01',
        participant_valid_to: null, party_id: 'party-1', metering_point_labels: [],
        metering_points_with_data: 1, missing_meter_ids: [], generation_eligibility: { state: 'eligible', invoice_id: null, invoice_number: null },
        invoice: {
            ...invoice, id: 'i2', invoice_number: 'INV-2', participant: 'p2', participant_name: 'Beat', status: 'draft', pdf_url: null,
            allowed_actions: ['approve', 'delete'],
        },
    },
    // Nothing generated yet, but eligible: the recommended batch action's target.
    {
        participant_id: 'p3', participant_name: 'Carla', metering_data_complete: true, metering_points_total: 1,
        participant_kind: 'person', participant_name_addition: '', participant_valid_from: '2026-01-01',
        participant_valid_to: null, party_id: 'party-1', metering_point_labels: [],
        metering_points_with_data: 1, missing_meter_ids: [], generation_eligibility: { state: 'eligible', invoice_id: null, invoice_number: null }, invoice: null,
    },
]

const cleanups: Array<() => void> = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))
beforeEach(() => {
    vi.clearAllMocks()
    Object.assign(session, { userId: 1, zevId: '42', relation: 'manager' })
    api.overview.mockResolvedValue({ rows })
})

async function render(url = '/billing/invoices') {
    const container = document.createElement('main')
    container.id = 'main-content'
    container.tabIndex = -1
    document.body.append(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const rerender = () => act(async () => root.render(
        createElement(MemoryRouter, { initialEntries: [url] },
            createElement(QueryClientProvider, { client },
                createElement(MantineProvider, null, createElement(InvoicesContent)),
            ),
        ),
    ))
    cleanups.push(() => { act(() => root.unmount()); client.clear(); container.remove() })
    await rerender()
    await waitForCondition(() => container.querySelectorAll('tbody tr').length === rows.length, 'the period rows')
    return { container, client, rerender }
}

const segment = (container: HTMLElement, label: string) =>
    [...container.querySelectorAll<HTMLButtonElement>('.filter-tab')]
        .find((element) => element.textContent?.includes(label))!
const names = (container: HTMLElement) => [...container.querySelectorAll('tbody tr')]
    .map((row) => row.querySelector('td strong')?.textContent)
const batchButton = (container: HTMLElement) => container.querySelector<HTMLButtonElement>('.invoice-batch-actions .button-primary')
const searchInput = (container: HTMLElement) => container.querySelector<HTMLInputElement>('input[aria-label="pages.invoices.filters.search"]')!
const filterAction = (container: HTMLElement, key: string) => [...container.querySelectorAll('button')]
    .find(button => button.textContent === `pages.invoices.filters.${key}`)

describe('invoices page filters', () => {
    it('reveals matches hidden by status without losing the search', async () => {
        const { container } = await render()
        const search = searchInput(container)
        const status = container.querySelector('.page-toolbar [role="status"]')!
        act(() => setInputValue(search, '   '))
        expect(status.textContent).toBe('')
        act(() => setInputValue(search, 'inv-2'))
        expect(names(container)).toEqual(['Beat'])
        expect(segment(container, 'pages.invoices.filters.all').textContent).toContain('3')
        expect(status.textContent).toBe('pages.invoices.filters.showing({"shown":1,"total":3})')
        expect(container.querySelector('.list-filter-summary')?.textContent).toContain('pages.invoices.filters.batchScope')
        act(() => segment(container, 'pages.invoices.filters.sent').click())
        expect(names(container)).toEqual([])
        expect(status.textContent).toContain('pages.invoices.filters.showing({"shown":0,"total":3})')
        expect(container.textContent).toContain('pages.invoices.filters.batchScope')
        act(() => filterAction(container, 'showMatches')!.click())
        expect(search.value).toBe('inv-2')
        expect(document.activeElement).toBe(search)
        expect(names(container)).toEqual(['Beat'])
    })

    it('offers only the full reset when the search has no matches anywhere', async () => {
        const { container } = await render()
        const search = searchInput(container)
        act(() => segment(container, 'pages.invoices.filters.sent').click())
        act(() => setInputValue(search, 'unknown'))
        expect(filterAction(container, 'showMatches')).toBeUndefined()
        act(() => filterAction(container, 'clear')!.click())
        expect(search.value).toBe('')
        expect(document.activeElement).toBe(search)
        expect(names(container)).toEqual(['Anna', 'Beat', 'Carla'])
        expect(container.querySelector('.empty-state')).toBeNull()
    })

    it('narrows the table to the rows a segment counts and restores them on a second press', async () => {
        const { container } = await render()
        expect(names(container)).toEqual(['Anna', 'Beat', 'Carla'])
        expect(segment(container, 'pages.invoices.filters.all').textContent).toContain('3')
        expect(segment(container, 'pages.invoices.filters.drafts').textContent).toContain('1')

        act(() => segment(container, 'pages.invoices.filters.drafts').click())
        await waitForCondition(() => names(container).length === 1, 'the filtered rows')
        expect(names(container)).toEqual(['Beat'])
        expect(segment(container, 'pages.invoices.filters.drafts').getAttribute('aria-pressed')).toBe('true')
        expect(container.querySelector('.list-filter-summary [role="status"]')?.textContent)
            .toContain('pages.invoices.filters.showing({"shown":1,"total":3})')

        // The pressed segment clears the filter.
        act(() => segment(container, 'pages.invoices.filters.drafts').click())
        await waitForCondition(() => names(container).length === 3, 'the cleared rows')
        expect(container.querySelector('.list-filter-summary')).toBeNull()
    })

    it('generates for the full period when search hides both eligible rows', async () => {
        const { container } = await render('/billing/invoices?period_start=2026-01-01&period_end=2026-01-31')
        act(() => setInputValue(searchInput(container), 'Anna'))
        expect(names(container)).toEqual(['Anna'])
        expect(batchButton(container)?.textContent).toContain('pages.invoices.batch.generateAndReplace')
        await act(async () => batchButton(container)!.click())
        expect(api.generateAll).toHaveBeenCalledWith({ zev_id: '42', period_start: '2026-01-01', period_end: '2026-01-31' })
    })

    it('omits the batch reminder for a viewer without downloadable PDFs', async () => {
        session.relation = 'viewer'
        api.overview.mockResolvedValue({ rows: [{ ...rows[0], invoice: { ...invoice, pdf_url: null } }, ...rows.slice(1)] })
        const { container } = await render()
        for (const term of ['Anna', 'unknown']) {
            act(() => setInputValue(searchInput(container), term))
            expect(container.querySelector('.invoice-batch-actions')).toBeNull()
            expect(container.textContent).not.toContain('pages.invoices.filters.batchScope')
        }
    })

    it.each([0, 1])('moves focus to main when clearing search after a refresh leaves %i rows', async count => {
        const { container, client } = await render()
        const search = searchInput(container)
        act(() => setInputValue(search, 'unknown'))
        api.overview.mockResolvedValue({ rows: rows.slice(0, count) })
        await act(async () => { await client.invalidateQueries() })
        await waitForCondition(() => container.textContent?.includes(`"total":${count}`) === true, 'updated count')
        expect(searchInput(container)).toBe(search)
        search.focus()
        act(() => setInputValue(search, ''))
        expect(searchInput(container)).toBeNull()
        expect(document.activeElement).toBe(container)
    })

    it('hides the emptied tab and keeps the list filtered until the user clears it', async () => {
        const { container, client } = await render()
        // Nothing is approved: the segment has nothing to show and is left out.
        expect(segment(container, 'pages.invoices.filters.approved')).toBeUndefined()
        expect(segment(container, 'pages.invoices.filters.all')).toBeDefined()

        // The draft is approved while its segment is pressed.
        act(() => segment(container, 'pages.invoices.filters.drafts').click())
        await waitForCondition(() => names(container).length === 1, 'the filtered rows')
        api.overview.mockResolvedValue({ rows: rows.map((row) => row.participant_id === 'p2'
            ? { ...row, generation_eligibility: null, invoice: { ...row.invoice!, status: 'approved', allowed_actions: ['mark_sent', 'send_email'] } } : row) })
        await act(async () => { await client.invalidateQueries() })
        await waitForCondition(() => container.textContent?.includes('pages.invoices.filters.noMatches') === true, 'filtered empty state')
        expect(names(container)).toHaveLength(0)
        expect(segment(container, 'pages.invoices.filters.drafts')).toBeUndefined()
        expect(segment(container, 'pages.invoices.filters.all').getAttribute('aria-pressed')).toBe('false')
        expect(container.querySelector('.page-toolbar [role="status"]')?.textContent)
            .toContain('pages.invoices.filters.showing({"shown":0,"total":3})')
        act(() => filterAction(container, 'clear')!.click())
        await waitForCondition(() => names(container).length === 3, 'the cleared rows')
    })

    it.each(['period', 'community', 'account'])('clears search and status on a %s change', async change => {
        const { container, rerender } = await render()
        act(() => setInputValue(searchInput(container), 'Anna'))
        act(() => segment(container, 'pages.invoices.filters.sent').click())
        await waitForCondition(() => names(container).length === 1, 'the filtered rows')

        if (change === 'period') {
            act(() => container.querySelector<HTMLButtonElement>('button[aria-label="pages.invoices.prevPeriod"]')!.click())
        } else {
            if (change === 'community') session.zevId = '43'
            else session.userId = 2
            await rerender()
        }
        await waitForCondition(() => names(container).length === 3, 'the unfiltered rows')
        expect(searchInput(container).value).toBe('')
        expect(segment(container, 'pages.invoices.filters.sent').getAttribute('aria-pressed')).toBe('false')
        expect(segment(container, 'pages.invoices.filters.all').getAttribute('aria-pressed')).toBe('true')
    })

    it('shows a linked range that is no billing period, but creates no invoice for it', async () => {
        const { container } = await render('/billing/invoices?period_start=2026-02-03&period_end=2026-02-20')
        expect(container.textContent).toContain('pages.invoices.unalignedPeriod.notice')
        expect(container.querySelector('.period-selector .issue-text--warning')?.textContent).toContain('common.periodSelector.notBillingPeriod')
        // Nothing generates here: not the batch, not the row.
        expect(batchButton(container)?.textContent).toContain('pages.invoices.batch.approveAllCount')
        expect(container.textContent).not.toContain('pages.invoices.batch.generateAllCount')
        expect(container.textContent).not.toContain('pages.invoices.generateInvoice')
        // The whole period around it is one click away.
        const show = [...container.querySelectorAll('button')]
            .find((button) => button.textContent?.startsWith('pages.invoices.unalignedPeriod.show'))!
        expect(show.textContent).toContain('February 2026')
        await act(async () => show.click())
        await waitForCondition(() => api.overview.mock.calls.some(([params]) => params.period_start === '2026-02-01'), 'the whole period')
        expect(api.overview).toHaveBeenLastCalledWith(expect.objectContaining({ period_start: '2026-02-01', period_end: '2026-02-28' }))
        await waitForCondition(() => batchButton(container) !== null, 'generation offered again')
        expect(container.textContent).not.toContain('pages.invoices.unalignedPeriod.notice')
    })
})
