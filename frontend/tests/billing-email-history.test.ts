import { waitForCondition } from './helpers/waitForCondition'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const state = vi.hoisted(() => ({ zevId: '42', userId: 1, toast: vi.fn() }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { id: state.userId, role: 'admin' } }) }))
vi.mock('../src/lib/managedZev', () => {
    const context = { useManagedZev: () => ({
        selectedZevId: state.zevId, selectedZev: { id: state.zevId }, isLoading: false, isError: false,
    }) }
    return { ...context, useOptionalManagedZev: context.useManagedZev }
})
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: state.toast }) }))
vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }), formatShortDate: (value: string) => value,
    formatDateTime: (value: string) => value,
}))
vi.mock('react-i18next', () => ({ useTranslation: () => ({
    t: (key: string, options?: { number?: string }) => options?.number ? `${key}:${options.number}` : key,
}) }))
vi.mock('../src/lib/api/invoices', () => ({
    fetchInvoices: vi.fn(), fetchInvoice: vi.fn(), retryFailedEmail: vi.fn(),
}))

import { BillingEmailsPage } from '../src/pages/BillingEmailsPage'
import { fetchInvoice, fetchInvoices, retryFailedEmail } from '../src/lib/api/invoices'
import type { EmailLog, Invoice } from '../src/types/api'

const failedLog = {
    id: 'log', invoice: '1', recipient: 'anna@example.test', subject: 'Invoice', status: 'failed',
    created_at: '2026-09-30T12:00:00Z', error_message: 'SMTP failure',
} satisfies EmailLog
const failed = {
    id: '1', invoice_number: 'Linked', status: 'paid', last_email_status: 'failed', last_email_log_id: 'log',
} as Invoice

function retryButton() {
    return container.querySelector<HTMLButtonElement>('.email-log button')
}

async function openFailedHistory() {
    vi.mocked(fetchInvoices).mockResolvedValue([failed])
    vi.mocked(fetchInvoice).mockResolvedValue({ ...failed, email_logs: [failedLog] })
    await render('/billing/emails?invoice_id=1')
    act(() => historyButtons()[0].click())
    await waitForCondition(() => !!retryButton(), 'latest attempt')
}

let root: ReturnType<typeof createRoot>
let client: QueryClient
let container: HTMLDivElement

async function render(url = '/billing/emails') {
    await act(async () => root.render(createElement(MemoryRouter, { initialEntries: [url], key: url },
        createElement(QueryClientProvider, { client },
            createElement(MantineProvider, null, createElement(BillingEmailsPage))),
    )))
    await waitForCondition(() => !!container.querySelector('.billing-workflow-table, .empty-state'), 'invoice results')
}

function historyButtons() {
    return Array.from(container.querySelectorAll<HTMLButtonElement>('.billing-workflow-table tbody button'))
}

function modalTitle() {
    return container.querySelector('[role="dialog"] h2')?.textContent
}

beforeEach(async () => {
    state.zevId = '42'
    state.userId = 1
    vi.clearAllMocks()
    vi.mocked(fetchInvoice).mockResolvedValue({ ...failed, email_logs: [] })
    vi.mocked(fetchInvoices).mockResolvedValue(['A', 'B'].map((name, index) => ({
        id: String(index + 1), zev: '42', invoice_number: name, participant_name: name,
        period_start: '2026-09-01', period_end: '2026-09-30', status: 'sent',
    })) as Invoice[])
    container = document.createElement('div')
    document.body.append(container)
    root = createRoot(container)
    client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    await render()
})

afterEach(() => {
    act(() => root.unmount())
    vi.useRealTimers()
    client.clear()
    container.remove()
})

describe('billing email invoice deep links', () => {
    it.each([
        { status: 'cancelled' },
        { status: 'draft' },
        { status: 'paid', participant_anonymized_at: '2026-10-01T00:00:00Z' },
    ])('keeps an ineligible invoice read-only (%o)', async fields => {
        const invoice = { ...failed, ...fields } as Invoice
        const log: EmailLog = fields.status === 'cancelled' ? { ...failedLog, error_code: 'cancelled' } : failedLog
        vi.mocked(fetchInvoices).mockResolvedValue([invoice])
        vi.mocked(fetchInvoice).mockResolvedValue({ ...invoice, email_logs: [log] })
        await render('/billing/emails?invoice_id=1')
        expect(fetchInvoices).toHaveBeenLastCalledWith('42', { invoice_id: '1' })
        expect(historyButtons()).toHaveLength(1)
        act(() => historyButtons()[0].click())
        await waitForCondition(() => !!container.querySelector('.email-log'), 'history')
        expect(modalTitle()).toBe('pages.invoices.emailLogs.title:Linked')
        if (fields.status === 'cancelled') expect(container.textContent).toContain('pages.invoices.emailLogs.errorCodes.cancelled')
        expect(retryButton()).toBeNull()
    })

    it.each([
        ['retention cleared the recipient', { ...failedLog, recipient: '' }],
        ['history has a newer failure than the list', { ...failedLog, id: 'newer' }],
    ] as const)('hides retry when %s', async (_reason, log) => {
        vi.mocked(fetchInvoices).mockResolvedValue([failed])
        vi.mocked(fetchInvoice).mockResolvedValue({ ...failed, last_email_log_id: log.id, email_logs: [log] })
        await render('/billing/emails?invoice_id=1')
        expect(historyButtons()).toHaveLength(1)
        act(() => historyButtons()[0].click())
        await waitForCondition(() => !!container.querySelector('.email-log'), 'history')
        expect(retryButton()).toBeNull()
    })

    it('can clear an unavailable invoice without displaying other rows first', async () => {
        vi.mocked(fetchInvoices).mockResolvedValueOnce([])
        await render('/billing/emails?invoice_id=00000000-0000-0000-0000-000000000000')
        expect(container.querySelector('.empty-state')?.textContent).toContain('pages.billingEmails.invoiceUnavailable')
        expect(container.querySelector('table')).toBeNull()
        await act(async () => container.querySelector('button')!.click())
        await waitForCondition(() => historyButtons().length === 2, 'all delivery invoices')
        expect(fetchInvoices).toHaveBeenLastCalledWith('42', { status: 'approved,sent,paid' })
    })
})

describe('billing email history request ownership', () => {
    it('shows a translated payment error in the delivery history', async () => {
        vi.mocked(fetchInvoice).mockResolvedValueOnce({ ...failed, email_logs: [
            { ...failedLog, payment_error: { code: 'invalid_payment_reference' } },
        ] })
        act(() => historyButtons()[0].click())
        await waitForCondition(() => !!container.querySelector('.email-log-error'), 'payment error')
        expect(container.querySelector('.email-log-error')?.textContent).toBe('pages.invoices.paymentError.reference')
    })

    it('labels history, moves focus inside, and restores its opener after Escape', async () => {
        const opener = historyButtons()[0]
        opener.focus()
        act(() => opener.click())
        await waitForCondition(() => container.querySelector('[role="dialog"]') !== null, 'email history')
        const dialog = container.querySelector<HTMLElement>('[role="dialog"]')!
        expect(dialog.getAttribute('aria-modal')).toBe('true')
        expect(document.getElementById(dialog.getAttribute('aria-labelledby')!)?.textContent)
            .toBe('pages.invoices.emailLogs.title:A')
        expect(document.activeElement).toBe(dialog)
        act(() => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true })))
        expect(container.querySelector('[role="dialog"]')).toBeNull()
        expect(document.activeElement).toBe(opener)
    })

    it('ignores a late response after closing and selecting another invoice', async () => {
        const old = Promise.withResolvers<Invoice>()
        vi.mocked(fetchInvoice).mockReturnValueOnce(old.promise)
        act(() => historyButtons()[0].click())
        expect(container.querySelector('[role="dialog"]')?.textContent).toContain('common.loading')
        act(() => container.querySelector<HTMLButtonElement>('.email-logs-footer button')!.click())
        act(() => historyButtons()[1].click())
        await waitForCondition(() => !!container.querySelector('.email-logs-empty'), 'second history')
        await act(async () => old.resolve({ ...failed, email_logs: [failedLog] }))
        expect(modalTitle()).toBe('pages.invoices.emailLogs.title:B')
        expect(container.querySelector('.email-log')).toBeNull()
    })

    it('lets the user retry a failed read without submitting a delivery', async () => {
        vi.mocked(fetchInvoice).mockRejectedValueOnce(new Error('Offline'))
        act(() => historyButtons()[0].click())
        await waitForCondition(() => !!container.querySelector('[role="dialog"] .error-banner button'), 'history error')
        act(() => container.querySelector<HTMLButtonElement>('[role="dialog"] .error-banner button')!.click())
        await waitForCondition(() => !!container.querySelector('.email-logs-empty'), 'history loaded')
        expect(retryFailedEmail).not.toHaveBeenCalled()
    })

    it('closes history permanently when the invoice leaves the list', async () => {
        await openFailedHistory()
        vi.mocked(fetchInvoices).mockResolvedValueOnce([])
        await act(async () => { await client.invalidateQueries({ queryKey: ['invoices', 'list'] }) })
        await waitForCondition(() => !modalTitle(), 'history closed')
        await act(async () => { await client.invalidateQueries({ queryKey: ['invoices', 'list'] }) })
        await waitForCondition(() => !!historyButtons().length, 'invoice returns')
        expect(modalTitle()).toBeUndefined()
    })

    it.each(['community', 'account'])('ignores a late failure after a %s change', async change => {
        const pending = Promise.withResolvers<Invoice>()
        vi.mocked(fetchInvoice).mockReturnValueOnce(pending.promise)
        act(() => historyButtons()[0].click())
        if (change === 'community') state.zevId = '43'
        else state.userId = 2
        await render()
        await act(async () => pending.reject(new Error('Late failure')))
        expect(modalTitle()).toBeUndefined()
        expect(state.toast).not.toHaveBeenCalled()
    })
})

describe('billing email retries', () => {
    it('stops polling after 90 seconds and checks status without resending', async () => {
        await openFailedHistory()
        vi.useFakeTimers()
        vi.mocked(retryFailedEmail).mockResolvedValue({ detail: 'Queued' })
        await act(async () => retryButton()!.click())
        await act(async () => { await vi.advanceTimersByTimeAsync(90_000) })
        expect(retryButton()).toBeNull()
        expect(container.querySelector('tbody')?.textContent).toContain('pages.billingEmails.awaitingUpdate')
        const check = container.querySelector<HTMLButtonElement>('[role="dialog"] .warning-banner button')!
        expect(check.textContent).toBe('pages.billingEmails.checkStatus')
        const calls = vi.mocked(fetchInvoices).mock.calls.length
        await act(async () => { await vi.advanceTimersByTimeAsync(6000) })
        expect(fetchInvoices).toHaveBeenCalledTimes(calls)
        await act(async () => check.click())
        expect(fetchInvoices).toHaveBeenCalledTimes(calls + 1)
        expect(retryFailedEmail).toHaveBeenCalledOnce()
    })

    for (const change of ['community', 'account']) {
        it.each(['success', 'failure'])('ignores a retry %s after changing ' + change, async outcome => {
            await openFailedHistory()
            const pending = Promise.withResolvers<{ detail: string }>()
            vi.mocked(retryFailedEmail).mockReturnValueOnce(pending.promise)
            await act(async () => retryButton()!.click())
            expect(retryFailedEmail).toHaveBeenCalledWith('1', 'log')
            const mutation = client.getMutationCache().getAll().at(-1)!
            if (change === 'community') state.zevId = '43'
            else state.userId = 2
            await render()
            const invalidate = vi.spyOn(client, 'invalidateQueries')
            await act(async () => {
                if (outcome === 'success') pending.resolve({ detail: 'Queued' })
                else pending.reject(new Error('Old retry failed'))
                await pending.promise.catch(() => {})
            })
            await waitForCondition(() => !['idle', 'pending'].includes(mutation.state.status), 'obsolete retry completion')
            expect(state.toast).not.toHaveBeenCalled()
            expect(invalidate).not.toHaveBeenCalled()
            expect(modalTitle()).toBeUndefined()
        })
    }
})

describe('billing email with unknown delivery', () => {
    const button = (label: string) => Array.from(container.querySelectorAll('button')).find(item => item.textContent === label)

    async function showInvoices(...changes: Partial<Invoice>[]) {
        const invoices = await (vi.mocked(fetchInvoices).mock.results[0].value as Promise<Invoice[]>)
        vi.mocked(fetchInvoices).mockResolvedValue(invoices.map((invoice, index) => ({ ...invoice, ...changes[index] })))
        await act(async () => { await client.invalidateQueries() })
    }

    it('leads to the invoice while nobody has decided, and offers no retry', async () => {
        await showInvoices(
            { status: 'approved', last_email_status: 'unknown', last_email_log_id: 'log1' },
            // Marked as sent in the meantime: history only.
            { status: 'sent', last_email_status: 'unknown', last_email_log_id: 'log2' },
        )
        await waitForCondition(() => container.querySelector('.warning-banner') !== null, 'the unknown delivery notice')
        const links = Array.from(container.querySelectorAll<HTMLAnchorElement>('.billing-workflow-table a'))
        expect(links.map(link => link.getAttribute('href'))).toEqual(['/billing/invoices/1'])
        expect(container.querySelectorAll('.issue-text--warning')).toHaveLength(1)
        expect(container.textContent).toContain('pages.invoices.emailLogs.status.unknown')
        expect(button('pages.billingEmails.retry')).toBeUndefined()
    })

    it('explains interrupted attempts and offers a retry on the newest attempt only', async () => {
        const log = (id: string, hour: number, extra: Partial<EmailLog>): EmailLog => ({
            id, invoice: '1', recipient: 'a@example.com', subject: 'A', status: 'failed', created_at: `2026-10-01T1${hour}:00:00Z`, ...extra,
        })
        const invoice = { ...failed, last_email_log_id: 'newest' }
        vi.mocked(fetchInvoices).mockResolvedValue([invoice])
        vi.mocked(fetchInvoice).mockResolvedValueOnce({ ...invoice, email_logs: [
            log('newest', 5, { error_code: 'interrupted' }),
            log('lost', 4, { status: 'unknown', error_code: 'unexpected_result' }),
            log('zero', 3, { error_code: 'not_sent', error_message: 'backend diagnostic' }),
            log('invalid', 2, { error_code: 'invalid_subject', error_message: 'invalid header' }),
            log('old', 1, { error_message: 'smtp down' }),
        ] })
        await render('/billing/emails?invoice_id=1')
        act(() => historyButtons()[0].click())
        await waitForCondition(() => container.querySelectorAll('.email-log').length === 5, 'email history')
        const [newest, lost, zero, invalid, old] = Array.from(container.querySelectorAll('.email-log'))
        expect(newest.textContent).toContain('pages.invoices.emailLogs.errorCodes.interrupted')
        expect(newest.querySelector('button')).not.toBeNull()
        expect(lost.textContent).toContain('pages.invoices.emailLogs.unknownHint')
        expect(lost.textContent).toContain('pages.invoices.emailLogs.errorCodes.unexpected_result')
        expect(zero.textContent).toContain('pages.invoices.emailLogs.errorCodes.not_sent')
        expect(zero.textContent).not.toContain('backend diagnostic')
        expect(invalid.textContent).toContain('pages.invoices.emailLogs.errorCodes.invalid_subject')
        expect(invalid.textContent).not.toContain('invalid header')
        expect(old.textContent).toContain('smtp down')
        expect(container.querySelectorAll('.email-log button')).toHaveLength(1)
    })
})

describe('billing email states', () => {
    it('shows an empty state without the filter when nothing was emailed yet', async () => {
        vi.mocked(fetchInvoices).mockResolvedValue([])
        await act(async () => { await client.invalidateQueries() })
        await waitForCondition(() => container.querySelector('.empty-state') !== null, 'the empty state')

        expect(container.querySelector('.empty-state')!.textContent).toContain('pages.billingEmails.emptyTitle')
        expect(container.querySelector('select')).toBeNull()
        expect(container.querySelector('.billing-workflow-table')).toBeNull()
    })

    it('says no email has the chosen status and offers to show all', async () => {
        const select = container.querySelector('select')!
        await act(async () => {
            Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')!.set!.call(select, 'failed')
            select.dispatchEvent(new Event('change', { bubbles: true }))
        })
        const empty = container.querySelector('.empty-state')!
        expect(empty.textContent).toContain('pages.billingEmails.noMatchesTitle')
        expect(container.querySelector<HTMLElement>('.table-card')!.hidden).toBe(true)

        await act(async () => Array.from(empty.querySelectorAll('button')).find(button => button.textContent === 'pages.billingEmails.showAll')!.click())
        expect(container.querySelector('.empty-state')).toBeNull()
        expect(container.querySelectorAll('.billing-workflow-table tbody tr')).toHaveLength(2)
    })
})
