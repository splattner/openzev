import { act, createElement, StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider, skipToken, useQuery } from '@tanstack/react-query'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { InvoiceWorkflowAction } from '../src/features/invoices/InvoiceWorkflowAction'
import { queryKeys } from '../src/lib/api/queryKeys'
import type { EmailLog, Invoice, InvoiceAction } from '../src/types/api'

const api = vi.hoisted(() => ({ approve: vi.fn(), send: vi.fn(), markSent: vi.fn(), toast: vi.fn() }))
vi.mock('../src/lib/api/invoices', () => ({ approveInvoice: api.approve, sendInvoiceEmail: api.send, markInvoiceSent: api.markSent, openInvoicePdf: vi.fn() }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { id: 1 }, isCurrentSession: () => true }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: api.toast }) }))
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
const base: Invoice = {
    id: 'invoice-1', invoice_number: 'INV-1', zev: 'invoice-community', zev_name: 'Community', participant: 'participant-1', participant_name: 'Anna',
    period_start: '2026-07-01', period_end: '2026-09-30', status: 'draft', total_chf: '100.00', email_logs: [],
    allowed_actions: ['approve', 'delete'],
}
// What the server answers for a manager in each status.
const ALLOWED: Record<string, InvoiceAction[]> = {
    approved: ['mark_sent', 'send_email'], sent: ['send_email', 'mark_paid', 'record_payment'], paid: ['correct', 'adjust'], cancelled: [],
}
const inStatus = (status: string): Invoice => ({ ...base, status, allowed_actions: ALLOWED[status] })
function emailLog(id: string, status: EmailLog['status']): EmailLog {
    return { id, invoice: base.id, recipient: 'anna@example.com', subject: 'Invoice', status, created_at: '2026-11-05T12:00:00Z' }
}
const cleanups: Array<() => void> = []
beforeEach(() => { vi.resetAllMocks(); vi.useFakeTimers() })
afterEach(() => { cleanups.splice(0).forEach(cleanup => cleanup()); vi.restoreAllMocks(); vi.useRealTimers() })
async function flush() { await act(async () => { await vi.advanceTimersByTimeAsync(10) }) }
async function mount(invoice = base, canManage = true) {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } })
    const key = queryKeys.invoices.detail(invoice.id)
    function Detail({ writable }: { writable: boolean }) {
        const { data } = useQuery<Invoice>({ queryKey: key, queryFn: skipToken })
        return createElement(InvoiceWorkflowAction, { invoice: data!, canManage: writable })
    }
    async function show(next: Invoice, writable = true) {
        await act(async () => {
            client.setQueryData(key, next)
            root.render(createElement(StrictMode, null,
                createElement(QueryClientProvider, { client }, createElement(Detail, { writable }))))
        })
        await flush()
    }
    await show(invoice, canManage)
    cleanups.push(() => { act(() => root.unmount()); client.clear(); container.remove() })
    return { container, client, cached: () => client.getQueryData<Invoice>(key), show }
}
async function click(container: ParentNode) { await act(async () => container.querySelector('button')!.click()); await flush() }

describe('invoice detail workflow action', () => {
    it('approves the invoice and replaces the one button with Send email', async () => {
        api.approve.mockResolvedValue(inStatus('approved'))
        const { container, cached } = await mount()
        expect(container.querySelectorAll('button')).toHaveLength(1)
        expect(container.textContent).toContain('pages.invoices.approve')
        await click(container)
        expect(api.approve).toHaveBeenCalledExactlyOnceWith(base.id)
        expect(cached()).toEqual(inStatus('approved'))
        expect(api.toast).toHaveBeenCalledExactlyOnceWith('pages.invoices.messages.approved', 'success')
        expect(container.querySelectorAll('button')).toHaveLength(1)
        expect(container.textContent).toContain('pages.invoices.sendEmail')
    })

    it('polls the actual detail after queuing email and allows retry after failed delivery', async () => {
        api.send.mockResolvedValue({ queued: true })
        const approved = inStatus('approved')
        const { container, client, cached, show } = await mount(approved)
        const invalidate = vi.spyOn(client, 'invalidateQueries')
        await click(container)
        expect(api.send).toHaveBeenCalledExactlyOnceWith(base.id)
        expect(cached()).toEqual(approved)
        expect(invalidate).toHaveBeenCalledWith({ queryKey: ['invoices', 'list'] })
        expect(invalidate).toHaveBeenCalledWith({ queryKey: ['invoices', 'period-overview'] })
        expect(invalidate).toHaveBeenCalledWith({ queryKey: ['invoices', 'mine'] })
        expect(container.querySelector('button')?.disabled).toBe(true)
        expect(container.textContent).toContain('pages.invoices.sending')
        invalidate.mockClear()
        act(() => { vi.advanceTimersByTime(2_500) })
        expect(invalidate).toHaveBeenCalledWith({ queryKey: ['invoices', 'detail', base.id], exact: true })
        await show({ ...approved, last_email_status: 'failed', email_logs: [emailLog('new-log', 'failed')] })
        expect(container.textContent).toContain('pages.invoices.issues.delivery')
        expect(container.querySelector('button')?.disabled).toBe(false)
        expect(container.textContent).toContain('pages.invoices.sendEmail')
    })

    it('observes an email already pending when detail opens and unlocks after its failure', async () => {
        const pending: Invoice = { ...inStatus('approved'), last_email_status: 'pending', email_logs: [emailLog('pending-log', 'pending')] }
        const { container, show } = await mount(pending)
        expect(container.querySelector('button')?.disabled).toBe(true)
        await show({ ...pending, last_email_status: 'failed', email_logs: [{ ...pending.email_logs![0], status: 'failed' }] })
        expect(container.querySelector('button')?.disabled).toBe(false)
        expect(api.send).not.toHaveBeenCalled()
    })

    describe('when an interrupted email may have arrived', () => {
        const undecided: Invoice = { ...inStatus('approved'), last_email_status: 'unknown', email_logs: [emailLog('lost-log', 'unknown')] }
        const button = (container: ParentNode, key: string) =>
            Array.from(container.querySelectorAll('button')).find(item => item.textContent === key)!

        it('explains the choice and marks the invoice as sent without sending anything', async () => {
            api.markSent.mockResolvedValue(inStatus('sent'))
            const { container } = await mount(undecided)
            expect(container.querySelector('[role="status"]')?.textContent).toContain('pages.invoices.deliveryUnknown')
            // Invoice pages show notices without a box, so the issue text is what marks this as a problem.
            expect(container.querySelector('[role="status"] .issue-text--warning')?.textContent).toBe('pages.invoices.issues.deliveryUnknown')
            expect(container.textContent).not.toContain('pages.invoices.sendEmail')
            await act(async () => button(container, 'pages.invoices.markSent').click())
            await flush()
            expect(api.markSent).toHaveBeenCalledExactlyOnceWith(base.id)
            expect(api.send).not.toHaveBeenCalled()
            expect(api.toast).toHaveBeenCalledExactlyOnceWith('pages.invoices.markedSent', 'success')
        })

        it.each([false, true])('sends again only on request and waits for the new attempt (flagged=%s)', async flagged => {
            api.send.mockResolvedValue({ queued: true })
            const invoice = { ...undecided, needs_data_review: flagged }
            const { container, show } = await mount(invoice)
            expect(api.send).not.toHaveBeenCalled()
            await act(async () => button(container, 'pages.invoices.resendEmail').click())
            await flush()
            expect(api.send).toHaveBeenCalledExactlyOnceWith(base.id)
            expect(container.textContent).toContain('pages.invoices.sending')
            expect(container.querySelector('button')?.disabled).toBe(true)
            await show({ ...invoice, last_email_status: 'pending', email_logs: [emailLog('new-log', 'pending')] })
            expect(container.textContent).toContain('pages.invoices.sending')
            await show({ ...invoice, email_logs: [emailLog('new-log', 'unknown')] })
            expect(container.textContent).toContain('pages.invoices.deliveryUnknown')
        })

        it('shows nothing to somebody who may not decide', async () => {
            const { container } = await mount(undecided, false)
            expect(container.textContent).toBe('')
        })

        it('keeps the failure visible without promoting an ordinary send over corrections', async () => {
            const { container } = await mount({
                ...undecided, needs_data_review: true, last_email_status: 'failed', email_logs: [emailLog('retry', 'failed')],
            })
            expect(container.textContent).toContain('pages.invoices.issues.delivery')
            expect(container.querySelector('button')).toBeNull()
        })
    })

    it('offers a read-only status refresh after the delivery deadline without resending', async () => {
        const pending: Invoice = { ...inStatus('approved'), last_email_status: 'pending', email_logs: [emailLog('pending-log', 'pending')] }
        const { container, client, show } = await mount(pending)
        act(() => { vi.advanceTimersByTime(180_000) })
        expect(container.textContent).toContain('pages.invoices.sending')
        act(() => { vi.advanceTimersByTime(120_000) })
        expect(container.textContent).toContain('pages.invoices.messages.emailPollingTimeout')
        expect(api.toast).not.toHaveBeenCalled()
        expect(container.textContent).not.toContain('pages.invoices.sending')
        const invalidate = vi.spyOn(client, 'invalidateQueries')
        await click(container.querySelector('[role="status"]')!)
        expect(invalidate).toHaveBeenCalledWith({ queryKey: ['invoices', 'detail', base.id], exact: true })
        expect(api.send).not.toHaveBeenCalled()
        await show({ ...pending, last_email_status: 'failed', email_logs: [emailLog('pending-log', 'failed')] })
        expect(container.querySelector('button')?.disabled).toBe(false)
    })

    it.each([
        ['read-only', base, false], ['correction review', { ...base, needs_data_review: true }, true],
        ['approved with corrections', { ...inStatus('approved'), needs_data_review: true }, true],
        ['sent', inStatus('sent'), true], ['paid', inStatus('paid'), true], ['cancelled', inStatus('cancelled'), true],
        // The server allows nothing here (a viewer, or a disabled community): no button, whatever the status.
        ['a draft the server does not let approve', { ...base, allowed_actions: [] }, true],
    ] as const)('omits an ordinary action for %s', async (_state, invoice, allowed) => {
        const { container } = await mount(invoice, allowed)
        expect(container.querySelector('button')).toBeNull()
        expect(api.approve).not.toHaveBeenCalled()
        expect(api.send).not.toHaveBeenCalled()
    })

    it('keeps approval recoverable after a request error', async () => {
        api.approve.mockRejectedValue(new Error('Offline'))
        const { container, cached } = await mount()
        await click(container)
        expect(cached()).toEqual(base)
        expect(container.querySelector('button')?.disabled).toBe(false)
        expect(api.toast).toHaveBeenCalledWith(expect.any(String), 'error')
    })

    it('does not apply late feedback after invoice write permission is lost', async () => {
        let resolve!: (invoice: Invoice) => void
        api.approve.mockReturnValue(new Promise(done => { resolve = done }))
        const { container, cached, show } = await mount()
        await click(container)
        await show(base, false)
        await act(async () => resolve(inStatus('approved')))
        await flush()
        expect(cached()).toEqual(inStatus('approved'))
        expect(api.toast).not.toHaveBeenCalled()
    })
})
