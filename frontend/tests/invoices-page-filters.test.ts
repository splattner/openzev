import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { InvoicePeriodOverview } from '../src/types/api'
import { invoice, line, overview, rows } from './fixtures/invoice-period'
import { PDF_POLL_MS, PDF_WATCH_MS } from '../src/features/invoices/pdfWatch'
import { downloadBlob } from '../src/lib/downloadBlob'
import { queryKeys } from '../src/lib/api/queryKeys'
import { setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

const api = vi.hoisted(() => ({ overview: vi.fn(), ancillary: vi.fn(), generateAll: vi.fn(), generate: vi.fn() }))
const session = vi.hoisted(() => ({ userId: 1, zevId: '42', relation: 'manager' }))

vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: vi.fn() }))
vi.mock('../src/features/charges/PeriodCharges', () => ({ PeriodCharges: () => null }))
vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        // Keep the params in the text so counts stay assertable.
        t: (key: string, params?: Record<string, unknown>) => (params ? `${key}(${JSON.stringify(params)})` : key),
        i18n: { language: 'en' },
    }),
}))
vi.mock('../src/lib/auth', () => ({
    useAuth: () => ({ user: { id: session.userId, role: 'user', memberships: [] }, isAuthenticated: true, isLoading: false, isCurrentSession: () => true }),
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
    downloadAncillaryCosts: api.ancillary,
    generateInvoicesForZev: api.generateAll,
    generateInvoice: api.generate,
    openInvoicePdf: vi.fn(),
}))

import { InvoicesContent } from '../src/pages/InvoicesPage'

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

    it('downloads the selected period for viewers independently of available CSV lines', async () => {
        session.relation = 'viewer'
        const blob = new Blob(['workbook'])
        api.ancillary.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(blob)
        const { container } = await render('/billing/invoices?period_start=2026-01-01&period_end=2026-01-31')
        const button = [...container.querySelectorAll('button')].find(b => b.textContent === 'pages.reports.ancillary.download')
        await act(async () => button!.click())
        expect(container.querySelector('[role="alert"]')?.textContent).toBe('pages.reports.ancillary.error')
        expect(downloadBlob).not.toHaveBeenCalled()

        await act(async () => button!.click())
        expect(container.querySelector('[role="alert"]')).toBeNull()
        expect(api.ancillary).toHaveBeenCalledWith({
            zev_id: '42', period_start: '2026-01-01', period_end: '2026-01-31',
        }, expect.any(AbortSignal))
        expect(downloadBlob).toHaveBeenCalledWith(blob, 'ancillary-costs-2026-01-01-2026-01-31-42.xlsx')
    })

    it('shows a workbook download started from the menu until it ends', async () => {
        let finish!: (blob: Blob) => void
        api.ancillary.mockReturnValueOnce(new Promise<Blob>(resolve => { finish = resolve }))
        const { container } = await render('/billing/invoices?period_start=2026-01-01&period_end=2026-01-31')
        const status = container.querySelector('.invoice-batch-actions [role="status"]')!
        expect(status.textContent).toBe('')
        await act(async () => container.querySelector<HTMLButtonElement>('.invoice-batch-actions [aria-haspopup]')!.click())
        const item = () => [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')]
            .find(element => element.textContent === 'pages.reports.ancillary.download')
        await waitForCondition(() => !!item(), 'the open menu')
        await act(async () => item()!.click())
        expect(status.textContent).toBe('pages.reports.ancillary.download · pages.reports.downloading')
        expect(status.classList).not.toContain('visually-hidden')

        await act(async () => finish(new Blob(['workbook'])))
        expect(status.textContent).toBe('')
        expect(downloadBlob).toHaveBeenCalledOnce()
    })

    it('omits the batch reminder for a viewer without PDFs or invoice lines', async () => {
        session.relation = 'viewer'
        api.overview.mockResolvedValue({ rows: [{ ...rows[0], invoice: { ...invoice, pdf_url: null } }, ...rows.slice(1)] })
        const { container } = await render()
        for (const term of ['Anna', 'unknown']) {
            act(() => setInputValue(searchInput(container), term))
            expect(container.querySelector('.invoice-batch-actions')?.textContent).toBe('pages.reports.ancillary.download')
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

describe('period invoice lines CSV', () => {
    const january = '/billing/invoices?period_start=2026-01-01&period_end=2026-01-31'
    const csvButton = (container: HTMLElement) => [...container.querySelectorAll('button')]
        .find(button => button.textContent === 'pages.invoices.batch.downloadLines')

    beforeEach(() => { api.overview.mockResolvedValue(overview) })

    it('downloads every current line for a viewer without PDFs, even with search and status filters', async () => {
        session.relation = 'viewer'
        const [sent, draft, missing] = overview.rows
        api.overview.mockResolvedValue({ ...overview, rows: [
            { ...sent, invoice: { ...sent.invoice, credits: [{ credit_number: 'CN-1', amount_chf: '1.00' }] } },
            draft, missing,
        ] })
        const { container } = await render(january)
        act(() => setInputValue(searchInput(container), 'Beat'))
        act(() => segment(container, 'pages.invoices.filters.drafts').click())
        expect(names(container)).toEqual(['Beat'])
        expect(container.textContent).toContain('pages.invoices.filters.batchScope')
        expect(container.querySelectorAll('.invoice-batch-actions button')).toHaveLength(2)
        const button = csvButton(container)!
        expect(document.getElementById(button.getAttribute('aria-describedby')!)?.textContent).toBe('pages.invoices.batch.linesScope')
        button.click()
        expect(api.overview).toHaveBeenCalledOnce()
        const [file] = vi.mocked(downloadBlob).mock.lastCall!
        expect(await file.text()).toContain('INV-1')
        expect(await file.text()).toContain('INV-2')
        expect(await file.text()).not.toContain('CN-1')
    })

    it('offers a retry for incomplete data, but stays quiet when no lines exist', async () => {
        api.overview.mockResolvedValueOnce({ ...overview, rows: [rows[0], ...overview.rows.slice(1)] })
        const { container, client } = await render(january)
        expect(csvButton(container)).toBeUndefined()
        expect(container.textContent).toContain('pages.invoices.batch.linesIncomplete')
        await act(async () => container.querySelector<HTMLButtonElement>('.notice--retry button')!.click())
        await waitForCondition(() => !!csvButton(container), 'recovered lines')
        api.overview.mockResolvedValue({ ...overview, rows: rows.map(row => ({ ...row, invoice: null })) })
        await act(async () => { await client.invalidateQueries() })
        await waitForCondition(() => !csvButton(container), 'an empty period')
        expect(container.textContent).not.toContain('pages.invoices.batch.linesIncomplete')
    })

    it('never offers a participant the period export', async () => {
        session.relation = 'participant'
        const { container } = await render(january)
        expect(csvButton(container)).toBeUndefined()
    })

    it('blocks cached rows during a refresh and after it fails', async () => {
        const { container, client } = await render(january)
        expect(csvButton(container)?.disabled).toBe(false)
        const refresh = Promise.withResolvers<InvoicePeriodOverview>()
        api.overview.mockReturnValueOnce(refresh.promise)
        act(() => { void client.invalidateQueries({ queryKey: queryKeys.invoices.periodOverviewRoot }) })
        await waitForCondition(() => !!csvButton(container)?.disabled, 'a disabled download')
        csvButton(container)!.click()
        expect(downloadBlob).not.toHaveBeenCalled()
        await act(async () => refresh.reject(new Error('offline')))
        await waitForCondition(() => !csvButton(container), 'the failed refresh')
        expect(names(container)).toEqual(['Anna', 'Beat', 'Carla'])
        await act(async () => { await client.invalidateQueries() })
        await waitForCondition(() => csvButton(container)?.disabled === false, 'the recovered export')
    })

    const generated = { ...overview, rows: [
        overview.rows[0],
        { ...rows[1], invoice: { ...overview.rows[1].invoice!, id: 'replacement' } },
        { ...rows[2], invoice: { ...invoice, participant: 'p3', id: 'new', items: [line] } },
    ] }

    afterEach(() => { vi.useRealTimers() })

    async function expireBatchGeneration() {
        const { container } = await render(january)
        vi.useFakeTimers()
        api.generateAll.mockResolvedValue({ queued: 2 })
        await act(async () => batchButton(container)!.click())
        await act(async () => { await vi.advanceTimersByTimeAsync(10) })
        expect(csvButton(container)?.disabled).toBe(true)
        await act(async () => { await vi.advanceTimersByTimeAsync(PDF_WATCH_MS) })
        expect(container.textContent).toContain('pages.invoices.batch.linesRefresh')
        expect(container.querySelector('.invoice-row-pending')).toBeNull()
        return container
    }

    it('allows the current snapshot after a successful retry even when generation produced no new IDs', async () => {
        const container = await expireBatchGeneration()
        csvButton(container)!.click()
        expect(downloadBlob).not.toHaveBeenCalled()
        api.overview.mockRejectedValueOnce(new Error('offline'))
        await act(async () => container.querySelector<HTMLButtonElement>('.notice--retry button')!.click())
        await act(async () => { await vi.advanceTimersByTimeAsync(10) })
        expect(csvButton(container)).toBeUndefined()
        await act(async () => container.querySelector<HTMLButtonElement>('.notice--retry button')!.click())
        await act(async () => { await vi.advanceTimersByTimeAsync(10) })
        expect(container.textContent).not.toContain('pages.invoices.batch.linesRefresh')
        expect(csvButton(container)?.disabled).toBe(false)
    })

    it('does not reactivate a timed-out draft replacement when generating another participant', async () => {
        const container = await expireBatchGeneration()
        const draft = {
            ...rows[1].invoice!, id: 'i3', invoice_number: 'INV-3', participant: 'p3', participant_name: 'Carla',
            items: [{ ...line, id: 'l4' }],
        }
        api.generate.mockResolvedValue(draft)
        api.overview.mockResolvedValue({ ...overview, rows: [
            overview.rows[0], overview.rows[1], { ...rows[2], invoice: draft },
        ] })
        const generate = [...container.querySelectorAll<HTMLButtonElement>('.invoice-row-actions button')]
            .find(button => button.textContent === 'pages.invoices.generateInvoice')!
        await act(async () => generate.click())
        await act(async () => { await vi.advanceTimersByTimeAsync(10) })
        expect(api.generate.mock.lastCall?.[0]).toMatchObject({ participant_id: 'p3' })
        expect(container.querySelector('.invoice-row-pending')).toBeNull()
        expect(batchButton(container)?.textContent).toContain('pages.invoices.batch.approveAllCount')
        expect(batchButton(container)?.disabled).toBe(false)
        expect(csvButton(container)?.disabled).toBe(false)
    })

    it('keeps the CSV available when only PDF rendering times out', async () => {
        const { container } = await render(january)
        vi.useFakeTimers()
        api.generateAll.mockResolvedValue({ queued: 2 })
        api.overview.mockResolvedValue(generated)
        await act(async () => batchButton(container)!.click())
        await act(async () => { await vi.advanceTimersByTimeAsync(10) })
        await act(async () => { await vi.advanceTimersByTimeAsync(PDF_WATCH_MS) })
        expect(container.textContent).toContain('pages.invoices.workUnresolved')
        expect(csvButton(container)?.disabled).toBe(false)
    })

    it('allows PDF polls but blocks invalidated refreshes during the same watch', async () => {
        const { container, client } = await render(january)
        vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
        api.generateAll.mockResolvedValue({ queued: 2 })
        api.overview.mockResolvedValue(generated)
        await act(async () => batchButton(container)!.click())
        await waitForCondition(() => csvButton(container)?.disabled === false
            && container.textContent!.includes('pages.invoices.workPending'), 'only PDF work left')
        const poll = Promise.withResolvers<InvoicePeriodOverview>()
        api.overview.mockReturnValueOnce(poll.promise)
        await act(async () => { await vi.advanceTimersByTimeAsync(PDF_POLL_MS) })
        expect(api.overview).toHaveBeenCalledTimes(3)
        expect(csvButton(container)?.disabled).toBe(false)
        await act(async () => poll.resolve(generated))
        const refresh = Promise.withResolvers<InvoicePeriodOverview>()
        api.overview.mockReturnValueOnce(refresh.promise)
        act(() => { void client.invalidateQueries({ queryKey: queryKeys.invoices.periodOverviewRoot }) })
        await waitForCondition(() => !!csvButton(container)?.disabled, 'an invalidated overview')
        await act(async () => refresh.resolve(generated))
    })

    it('uses only the newly selected period for both the file and its name', async () => {
        const { container } = await render(january)
        expect(csvButton(container)?.disabled).toBe(false)
        const next = Promise.withResolvers<InvoicePeriodOverview>()
        api.overview.mockReturnValueOnce(next.promise)
        await act(async () => container.querySelector<HTMLButtonElement>('button[aria-label="pages.invoices.nextPeriod"]')!.click())
        await waitForCondition(() => api.overview.mock.calls.length === 2, 'loading February')
        expect(csvButton(container)).toBeUndefined()
        const period = { period_start: '2026-02-01', period_end: '2026-02-28' }
        await act(async () => next.resolve({ ...overview, ...period, rows: [
            { ...rows[0], invoice: { ...invoice, ...period, id: 'i3', invoice_number: 'INV-3', status: 'paid', items: [line] } },
        ] }))
        await waitForCondition(() => !!csvButton(container), 'February export')
        csvButton(container)!.click()
        const [blob, filename] = vi.mocked(downloadBlob).mock.lastCall!
        expect(filename).toBe('invoice-lines-2026-02-01-2026-02-28-42.csv')
        expect(await blob.text()).toContain('42,2026-02-01,2026-02-28,i3,INV-3,paid,')
        expect(await blob.text()).not.toContain('2026-01')
    })
})
