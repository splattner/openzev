import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, useNavigate, useLocation } from 'react-router-dom'
import { queryKeys } from '../src/lib/api/queryKeys'

const scope = vi.hoisted(() => ({ id: 'z1', relation: 'manager' }))
const api = vi.hoisted(() => ({
    list: vi.fn(),
    retry: vi.fn(),
    overview: vi.fn(),
    readiness: vi.fn(),
    summary: vi.fn(),
    attention: vi.fn(),
    history: vi.fn(),
}))
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key, i18n: { language: 'en' } }) }))
vi.mock('../src/lib/managedZev', () => {
    const context = { useManagedZev: () => ({
        selectedZevId: scope.id, selectedZev: { id: scope.id, name: 'ZEV', start_date: '2025-01-01', billing_interval: 'monthly' },
        relation: scope.relation,
    }) }
    return { ...context, useOptionalManagedZev: context.useManagedZev }
})
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { role: 'user' } }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }),
    formatShortDate: (d: string) => d,
    formatDateTime: (d: string) => d,
}))
vi.mock('../src/lib/api/invoices', () => ({
    fetchInvoices: api.list,
    retryFailedEmail: api.retry,
    fetchInvoicePeriodOverview: api.overview,
    fetchInvoice: api.history,
}))
vi.mock('../src/lib/api/readiness', () => ({
    fetchReadinessList: api.readiness, fetchReadiness: api.summary, fetchAttention: api.attention,
}))
vi.mock('../src/components/PageSkeleton', () => ({ PageSkeleton: () => null }))
vi.mock('../src/features/invoices/useInvoiceActions', () => ({ useInvoiceActions: () => ({ rowCounts: { all: 0, invoices: 0, drafts: 0, approved: 0, sent: 0, issues: 0, pdfs: 0 }, getRowWork: () => ({}), deleteMutation: {}, paymentPending: false, batchMenuItems: [], recommendedBatchAction: null }) }))
vi.mock('../src/features/invoices/InvoiceDeleteModal', () => ({ InvoiceDeleteModal: () => null }))
vi.mock('../src/features/invoices/InvoicesEmptyState', () => ({ InvoicesEmptyState: () => null }))
vi.mock('../src/components/PeriodSelector', () => ({ PeriodSelector: (props: { from: string; to: string; minFrom: string }) =>
    createElement('output', { 'data-floor': props.minFrom }, `${props.from}/${props.to}`),
}))

import { BillingEmailsPage } from '../src/pages/BillingEmailsPage'
import { BillingPeriodsPage } from '../src/pages/BillingPeriodsPage'
import { InvoicesPage } from '../src/pages/InvoicesPage'
import { OverviewPage } from '../src/pages/OverviewPage'
import { waitForCondition } from './helpers/waitForCondition'

function delivery(id: string, status: string) {
    const first = {
        id: 'log-1', invoice: 'failed', recipient: 'anna@example.com', subject: 'Invoice',
        status: 'failed', error_message: 'bounced', created_at: '2026-02-01T12:00:00Z',
    }
    return {
        id: 'failed', invoice_number: 'FAILED', status: 'approved', last_email_status: status, last_email_log_id: id,
        email_logs: id === first.id ? [first] : [{ ...first, id, status, error_message: '' }, first],
    }
}

const cleanups: (() => void)[] = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))
beforeEach(() => {
    vi.clearAllMocks()
    scope.id = 'z1'
    scope.relation = 'manager'
    api.readiness.mockResolvedValue([])
    api.attention.mockResolvedValue([])
    api.overview.mockResolvedValue({ rows: [] })
    api.history.mockResolvedValue(delivery('log-1', 'failed'))
    api.list.mockResolvedValue([
        { id: 'failed', invoice_number: 'FAILED', status: 'approved', last_email_status: 'failed', last_email_log_id: 'log-1' },
        { id: 'sent', invoice_number: 'SENT', status: 'sent', last_email_status: 'sent', last_email_log_id: 'log-2' },
        { id: 'paid', invoice_number: 'PAID', status: 'paid', last_email_status: 'sent', last_email_log_id: 'log-3' },
    ])
})

async function mount(component: typeof BillingEmailsPage | typeof InvoicesPage | typeof BillingPeriodsPage, path = '/billing/emails') {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    let navigate: ReturnType<typeof useNavigate>
    function Host() {
        navigate = useNavigate()
        const location = useLocation()
        return createElement('div', { 'data-location': location.search }, createElement(component))
    }
    await act(async () => {
        root.render(createElement(QueryClientProvider, { client },
            createElement(MemoryRouter, { initialEntries: [path] }, createElement(Host))))
    })
    cleanups.push(() => { act(() => root.unmount()); client.clear(); container.remove() })
    if (component === BillingEmailsPage) await waitForCondition(() => !!container.querySelector('tbody tr'), 'email rows')
    if (component === BillingPeriodsPage) await waitForCondition(() => !!container.textContent, 'period list')
    return { container, client, navigate: async (to: string) => { await act(async () => navigate(to)) } }
}

describe('Billing hub interactions', () => {
    it('resets open details when switching to a cached community with the same billing period', async () => {
        const history = (id: string) => [{
            period: { start: '2026-06-01', end: '2026-06-30', ended: true },
            next_action: 'generate', steps: [{ key: 'generated', status: 'todo', count: 0, total: 1,
                detail_data: { missing_participants: [id === 'z1' ? 'Anna Keller' : 'Alex Rossi'] } }],
        }]
        api.readiness.mockImplementation(async (id: string) => history(id))
        const { container, client, navigate } = await mount(BillingPeriodsPage, '/')
        const first = container.querySelector('details')!
        act(() => first.querySelector('summary')!.click())
        expect(first.open).toBe(true)
        expect(first.textContent).toContain('Anna Keller')
        client.setQueryData(queryKeys.invoices.readinessList('z2'), history('z2'))
        scope.id = 'z2'
        await navigate('/?community=z2')
        expect(container.textContent).not.toContain('Anna Keller')
        expect(container.querySelector('details')?.textContent).toContain('Alex Rossi')
        expect(container.querySelector('details')?.open).toBe(false)
    })

    it('keeps historical payment links and unbilled charges visible alongside setup', async () => {
        api.summary.mockResolvedValueOnce({ period: null, setup: { reason: 'no_master_data', participants: 1, metering_points: 0 } })
        const link = '/billing/invoices?period_start=2026-09-01&period_end=2026-09-30'
        api.readiness.mockResolvedValueOnce([
            {
                period: { start: '2026-09-01', end: '2026-09-30', source: 'invoice', ended: true },
                next_action: 'track_payments', steps: [{ key: 'paid', status: 'todo', count: 1, total: 1, detail_data: { unpaid: 1 }, link }],
            },
            {
                period: { start: '2026-01-01', end: '2026-03-31', source: 'calendar', ended: true },
                next_action: 'generate', steps: [{ key: 'charges', status: 'warn', count: 1, detail_data: { unbilled_charges: ['Postage'] } }],
            },
        ])
        const { container } = await mount(OverviewPage, '/overview')
        await waitForCondition(() => !!container.querySelector('.setup-guidance-list')
            && container.querySelectorAll('.overview-period-card').length === 2, 'setup and both billing periods')
        expect(container.querySelector(`a[href="${link}"]`)?.textContent).toContain('track_payments')
        expect(container.textContent).toContain('stepDetails.chargesWarn')
    })

    it('links to meter setup alongside open invoice work', async () => {
        api.summary.mockResolvedValueOnce({
            period: { start: '2026-06-01', end: '2026-06-30' },
            setup: { reason: 'no_master_data', metering_points: 0, assignment_link: '/metering/points' },
        })
        const { container } = await mount(OverviewPage, '/overview')
        await waitForCondition(() => !!container.querySelector('a[href="/metering/points"]'), 'meter setup')
    })

    it('loads the period list and offers a retry if the initial summary fails', async () => {
        api.summary.mockRejectedValueOnce(new Error('Summary unavailable'))
        const { container } = await mount(OverviewPage, '/overview')
        await waitForCondition(() => !!container.querySelector('.error-banner button'), 'summary retry')
        expect(api.readiness).toHaveBeenCalledWith('z1')
        expect(api.attention).toHaveBeenCalledWith('z1')
    })

    it('says what is wrong as text and links to the blocking workflow, without a status pill', async () => {
        const destination = '/metering/quality?period_start=2025-02-01&period_end=2025-02-28'
        api.readiness.mockResolvedValue([{
            period: { start: '2025-02-01', end: '2025-02-28' }, next_action: 'fix_metering',
            steps: [{ key: 'metering', status: 'warn', link: destination }],
        }])
        const { container } = await mount(BillingPeriodsPage, '/billing/periods')
        expect(api.readiness).toHaveBeenCalledWith('z1')
        expect(container.querySelector('.overview-period-card .badge')).toBeNull()
        expect(container.querySelector('a')?.getAttribute('href')).toBe(destination)
        expect(container.querySelector('a')?.textContent).toBe('pages.dashboard.cockpit.nextActionLabels.fix_metering')
    })

    it('keeps invoice alerts visible when period readiness fails', async () => {
        api.readiness.mockRejectedValue(new Error('Unavailable'))
        const { container } = await mount(() => createElement(BillingPeriodsPage, {
            attentionQuery: { refetch: vi.fn(), isLoading: false, isError: false, data: [{
                id: 'overdue:1', type: 'invoice_overdue', label: 'API fallback',
                invoice_id: '1', invoice_number: 'INV-1',
                period: { start: '2026-06-01', end: '2026-06-30' },
                link: '/billing/invoices?period_start=2026-06-01&period_end=2026-06-30',
            }] },
        }))
        await waitForCondition(() => !!container.querySelector('.error-banner'), 'period error')
        expect(container.textContent).toContain('pages.billingPeriods.failed')
        expect(container.querySelector('.error-banner')?.getAttribute('role')).toBe('alert')
        expect(container.querySelectorAll('.overview-period-card')).toHaveLength(1)
        expect(container.querySelector('.overview-period-card > a')?.getAttribute('href'))
            .toBe('/billing/invoices?period_start=2026-06-01&period_end=2026-06-30')
        expect(container.textContent).not.toContain('pages.overview.cards.upToDate')
        api.readiness.mockResolvedValue([])
        await act(async () => container.querySelector<HTMLButtonElement>('.error-banner button')!.click())
        await waitForCondition(() => !container.querySelector('.error-banner'), 'successful retry')
        expect(api.readiness).toHaveBeenCalledTimes(2)
        expect(container.querySelector('.error-banner')).toBeNull()
    })

    it('colours community notices by severity', async () => {
        api.readiness.mockResolvedValue([])
        const { container } = await mount(() => createElement(BillingPeriodsPage, {
            attentionQuery: { refetch: vi.fn(), isLoading: false, isError: false, data: [
                {
                    id: 'email_failed:1', type: 'email_failed', label: 'API fallback',
                    invoice_id: '1', invoice_number: 'INV-1', recipient: 'anna@example.com',
                    link: '/billing/invoices/1',
                },
                {
                    id: 'participant_validity:1', type: 'participant_validity', label: 'API fallback',
                    participant_id: '1', participant_name: 'Anna', valid_to: '2026-12-31',
                    link: '/participants?focus=1&field=valid_to',
                },
            ] },
        }))
        const notices = container.querySelector('.overview-community-notices')!
        expect(notices.querySelectorAll('li')).toHaveLength(2)
        expect(notices.querySelector('a[href="/billing/invoices/1"]')?.closest('li')?.classList.contains('overview-period-issue')).toBe(true)
        expect(notices.querySelector('a[href="/participants?focus=1&field=valid_to"]')?.closest('li')?.classList.contains('overview-period-caution')).toBe(true)
    })

    it('does not declare periods completed when the alert query failed', async () => {
        const refetch = vi.fn()
        api.readiness.mockResolvedValue([{
            period: { start: '2026-06-01', end: '2026-06-30', ended: true },
            steps: [], next_action: 'none',
        }])
        const { container } = await mount(() => createElement(BillingPeriodsPage, {
            attentionQuery: { refetch, isLoading: false, isError: true },
        }))
        expect(container.textContent).toContain('pages.dashboard.attention.failed')
        expect(container.querySelector('.error-banner')?.getAttribute('role')).toBe('alert')
        act(() => container.querySelector<HTMLButtonElement>('.error-banner button')!.click())
        expect(refetch).toHaveBeenCalledOnce()
        expect(container.querySelector('.overview-period-history')).toBeNull()
        expect(container.querySelector('.overview-caught-up')).toBeNull()
    })

    it('shows a quiet caught-up state and collapsed history once both queries succeed', async () => {
        api.readiness.mockResolvedValue([{
            period: { start: '2026-06-01', end: '2026-06-30', ended: true },
            steps: [], next_action: 'none',
        }])
        const { container } = await mount(() => createElement(BillingPeriodsPage, {
            attentionQuery: { refetch: vi.fn(), isLoading: false, isError: false, data: [] },
        }))
        await waitForCondition(() => !!container.querySelector('.overview-caught-up'), 'completed periods')
        expect(container.querySelector('details')?.open).toBe(false)
        const history = container.querySelector('.overview-period-history')!
        expect(history.querySelector('a')?.getAttribute('aria-describedby')).toBe(history.querySelector('.overview-history-range')?.id)
    })

    it('renders one status filter and narrows the email rows', async () => {
        const { container } = await mount(BillingEmailsPage)
        expect(api.list).toHaveBeenCalledWith('z1', { status: 'approved,sent,paid' })
        expect(container.querySelectorAll('select')).toHaveLength(1)
        const select = container.querySelector('select')!
        await act(async () => { select.value = 'failed'; select.dispatchEvent(new Event('change', { bubbles: true })) })
        expect(container.querySelector('tbody')?.textContent).toContain('FAILED')
        expect(container.querySelector('tbody')?.textContent).not.toContain('SENT')
        await act(async () => { select.value = 'sent'; select.dispatchEvent(new Event('change', { bubbles: true })) })
        expect(container.textContent).toContain('pages.billingEmails.failedBanner')
        const reveal = container.querySelector<HTMLButtonElement>('.error-banner button')!
        expect(reveal.textContent).toBe('pages.billingEmails.showFailed')
        const onFocus = vi.fn(() => select.value)
        select.addEventListener('focus', onFocus)
        await act(async () => reveal.click())
        expect(document.activeElement).toBe(select)
        expect(onFocus).toHaveReturnedWith('failed')
        expect(select.value).toBe('failed')
        expect(container.querySelector('tbody')?.textContent).toContain('FAILED')
        expect(container.querySelector('.error-banner button')).toBeNull()
    })

    it('lets a viewer reveal unconfirmed deliveries without suggesting a resend', async () => {
        scope.relation = 'viewer'
        api.list.mockResolvedValue([
            { id: '1', invoice_number: 'UNKNOWN', status: 'approved', last_email_status: 'unknown' },
            { id: '2', invoice_number: 'SENT', status: 'sent', last_email_status: 'sent' },
        ])
        const { container } = await mount(BillingEmailsPage)
        const select = container.querySelector('select')!
        await act(async () => { select.value = 'sent'; select.dispatchEvent(new Event('change', { bubbles: true })) })
        expect(container.textContent).toContain('pages.billingEmails.unknownBanner')
        expect(container.textContent).not.toContain('checkBeforeResending')
        const reveal = container.querySelector<HTMLButtonElement>('.warning-banner button')!
        expect(reveal.textContent).toBe('pages.billingEmails.showUnknown')
        const onFocus = vi.fn(() => select.value)
        select.addEventListener('focus', onFocus)
        await act(async () => reveal.click())
        expect(onFocus).toHaveReturnedWith('unknown')
        expect(document.activeElement).toBe(select)
        expect(container.querySelector('tbody')?.textContent).toContain('UNKNOWN')
        expect(container.querySelector('tbody')?.textContent).not.toContain('SENT')
        expect(container.querySelector('.warning-banner button')).toBeNull()
    })

    it('opens the delivery history on the email page, including paid invoices', async () => {
        const { container } = await mount(BillingEmailsPage)
        expect(container.querySelector('tbody')?.textContent).toContain('PAID')
        const historyButton = [...container.querySelectorAll('button')].find((button) =>
            button.textContent?.includes('pages.billingEmails.viewHistory'),
        )
        expect(historyButton).toBeDefined()
        await act(async () => historyButton?.click())
        await waitForCondition(() => !!container.textContent?.includes('anna@example.com'), 'delivery history')
        expect(api.history).toHaveBeenCalledWith('failed')
        expect(container.textContent).toContain('pages.invoices.emailLogs.title')
        expect(container.textContent).toContain('anna@example.com')
    })

    it.each(['sent', 'failed'])('offers retry only for the latest failure after a retry ends as %s', async status => {
        const pending = Promise.withResolvers<void>()
        api.retry.mockReturnValueOnce(pending.promise)
        const { container, client } = await mount(BillingEmailsPage)
        const retry = () => container.querySelector<HTMLButtonElement>('.email-log button')
        act(() => container.querySelector<HTMLButtonElement>('tbody button')!.click())
        await waitForCondition(() => !!retry(), 'delivery history')
        act(() => retry()!.click())
        await waitForCondition(() => !!retry()?.disabled, 'retry in progress')
        expect(api.retry).toHaveBeenCalledWith('failed', 'log-1')
        await act(async () => pending.resolve())
        await waitForCondition(() => !!container.querySelector('tbody')?.textContent?.includes('status.pending'), 'queued')
        expect(retry()).toBeNull()

        for (const state of ['pending', status]) {
            const invoice = delivery('log-2', state)
            api.list.mockResolvedValue([invoice])
            api.history.mockResolvedValue(invoice)
            await act(async () => { await client.invalidateQueries({ queryKey: ['invoices', 'list'] }) })
            await waitForCondition(() => !!container.querySelector('.email-log')?.textContent?.includes('status.' + state), state)
            expect(container.querySelectorAll('.email-log')).toHaveLength(2)
            expect(container.querySelector('.email-log:last-child button')).toBeNull()
            expect(!!retry()).toBe(state === 'failed')
        }
        expect(api.retry).toHaveBeenCalledOnce()
    })

    it('updates the invoice period when a deep link changes without remounting', async () => {
        const page = await mount(InvoicesPage, '/billing/invoices?period_start=2025-02-01&period_end=2025-02-28')
        expect(page.container.querySelector('output')?.textContent).toBe('2025-02-01/2025-02-28')
        await page.navigate('/billing/invoices?period_start=2025-03-01&period_end=2025-03-31')
        expect(page.container.querySelector('output')?.textContent).toBe('2025-03-01/2025-03-31')
        expect(page.container.querySelector('output')?.getAttribute('data-floor')).toBe('2025-01-01')
        expect(api.overview).toHaveBeenLastCalledWith({ zev_id: 'z1', period_start: '2025-03-01', period_end: '2025-03-31' })
    })

    it('keeps two periods sharing a start as separate cards with exact-date links', async () => {
        api.readiness.mockResolvedValue([
            {
                period: { start: '2026-01-01', end: '2026-01-31', interval: 'monthly', source: 'invoice' },
                next_action: 'approve', steps: [{ key: 'approved', status: 'todo' }],
            },
            {
                period: { start: '2026-01-01', end: '2026-03-31', interval: 'quarterly', source: 'calendar' },
                next_action: 'review_generation_conflicts',
                steps: [{ key: 'generation_conflicts', status: 'warn' }],
            },
        ])
        const { container } = await mount(BillingPeriodsPage, '/billing/periods')
        const rows = container.querySelectorAll('.overview-period-card')
        expect(rows).toHaveLength(2)
        for (const row of rows) {
            const heading = row.querySelector('h3')!
            const range = row.querySelector('.overview-period-range')!
            expect(document.getElementById(row.getAttribute('aria-labelledby')!)).toBe(heading)
            expect(document.getElementById(row.querySelector(':scope > a.button')!.getAttribute('aria-describedby')!)).toBe(range)
        }
        const hrefs = [...container.querySelectorAll('.overview-period-card a')]
            .map((link) => link.getAttribute('href'))
        expect(hrefs).toContain('/billing/invoices?period_start=2026-01-01&period_end=2026-01-31')
        expect(hrefs).toContain('/billing/invoices?period_start=2026-01-01&period_end=2026-03-31')
        expect(container.textContent).toContain('pages.dashboard.cockpit.stepDetails.conflictsWarn')
    })

    it('describes the running period in words, never as needing attention', async () => {
        api.readiness.mockResolvedValue([{
            period: { start: '2026-09-01', end: '2026-09-30', interval: 'monthly', source: 'calendar', ended: false },
            next_action: 'fix_metering',
            steps: [{ key: 'metering', status: 'warn', count: 1 }],
        }])
        const { container } = await mount(BillingPeriodsPage, '/billing/periods')
        const current = container.querySelector('.billing-current-period')
        expect(current?.textContent).toContain('pages.billingPeriods.collectingDescription')
        expect(current?.querySelector('.badge')).toBeNull()
        expect(container.querySelector('tbody')).toBeNull()
    })
})
