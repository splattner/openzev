import { act, createElement, useLayoutEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Route, Routes, useNavigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Charge, Invoice, InvoicePeriodParticipantRow, Payment, User } from '../src/types/api'
import { setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'
import { queryKeys } from '../src/lib/api/queryKeys'
import { AuthProvider, useAuth } from '../src/lib/auth'
import { cacheUpdatedInvoice } from '../src/features/invoices/refreshInvoiceViews'

const api = vi.hoisted(() => ({
    overview: vi.fn(), detail: vi.fn(), approve: vi.fn(), charges: vi.fn(), pushToast: vi.fn(), fetchMe: vi.fn(),
    createCharge: vi.fn(), recordPayment: vi.fn(), markPaid: vi.fn(), deletePayment: vi.fn(),
}))
const selection = vi.hoisted(() => ({ zevId: '42' }))

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        // Keep the params in the text so interpolation stays assertable.
        t: (key: string, params?: Record<string, unknown>) => (params ? `${key}(${JSON.stringify(params)})` : key),
        i18n: { language: 'en' },
    }),
}))
vi.mock('../src/lib/api/auth', async importOriginal => ({
    ...await importOriginal(), fetchMe: api.fetchMe, login: vi.fn(async () => ({ mfaRequired: false })), logout: vi.fn(async () => {}),
}))
vi.mock('../src/lib/api/charges', async importOriginal => ({ ...await importOriginal(), fetchCharges: api.charges, createCharge: api.createCharge }))
vi.mock('../src/lib/api/zev', async importOriginal => ({ ...await importOriginal(), fetchParticipants: async () => [] }))
vi.mock('../src/lib/managedZev', () => {
    const useManagedZev = () => ({
        selectedZevId: selection.zevId, relation: 'manager', isLoading: false, isError: false, isFetching: false,
        refetch: vi.fn(),
        selectedZev: { id: selection.zevId, name: 'Review ZEV', billing_interval: 'monthly', start_date: '2026-01-01' },
    })
    return { useManagedZev, useOptionalManagedZev: useManagedZev }
})
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: api.pushToast }) }))
vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }),
    formatShortDate: (value: string) => value,
    formatDateTime: (value: string) => value,
    toDayJsDateFormat: () => 'DD.MM.YYYY',
}))
vi.mock('../src/lib/api/invoices', async importOriginal => ({
    ...await importOriginal(),
    fetchInvoicePeriodOverview: api.overview,
    fetchInvoice: api.detail,
    approveInvoice: api.approve,
    recordPayment: api.recordPayment,
    markInvoicePaid: api.markPaid,
    deletePayment: api.deletePayment,
    openInvoicePdf: vi.fn(),
}))

import { InvoicesContent } from '../src/pages/InvoicesPage'
import { InvoiceDetailPage } from '../src/pages/InvoiceDetailPage'

const manager: User = {
    id: 1, role: 'admin', memberships: [], username: 'manager', first_name: 'Billing', last_name: 'Manager',
    email: 'manager@example.test', preferred_zev: '42', must_change_password: false,
}

const deposit: Payment = {
    id: 'pay1', invoice: 'i1', amount_chf: '25.00', paid_on: '2026-02-01', note: 'Deposit',
    source: 'manual', created_by_name: 'Manager', created_at: '2026-02-01T10:00:00Z',
}
const invoice: Invoice = {
    id: 'i1', invoice_number: 'INV-9', zev: '42', zev_name: 'Review ZEV', participant: 'p1', participant_name: 'Anna',
    period_start: '2026-01-01', period_end: '2026-01-31', status: 'sent', total_chf: '100.00',
    paid_chf: '25.00', outstanding_chf: '75.00', amount_due_chf: '100.00', pdf_url: null, email_logs: [],
    payments: [deposit],
    updated_at: '2026-02-01T11:00:00.000000+01:00',
    allowed_actions: ['send_email', 'mark_paid', 'record_payment', 'correct', 'adjust'],
}
const settledInvoice: Invoice = {
    ...invoice, status: 'paid', paid_chf: '100.00', outstanding_chf: '0.00', allowed_actions: ['correct', 'adjust'],
    updated_at: '2026-02-02T11:00:00.123789+01:00',
    payments: [deposit, { ...deposit, id: 'pay2', amount_chf: '75.00', note: 'Balance' }],
}
const detailKey = queryKeys.invoices.detail(invoice.id)
const rows: InvoicePeriodParticipantRow[] = [{
    participant_id: 'p1', participant_name: 'Anna', metering_data_complete: true, metering_points_total: 1,
    participant_kind: 'person', participant_name_addition: '', participant_valid_from: '2026-01-01',
    participant_valid_to: null, party_id: 'party-1', metering_point_labels: [],
    metering_points_with_data: 1, missing_meter_ids: [], generation_eligibility: null, invoice: { ...invoice },
}]
const settledRows: InvoicePeriodParticipantRow[] = [{
    ...rows[0], invoice: { ...settledInvoice },
}]
const twoRows: InvoicePeriodParticipantRow[] = [rows[0], {
    ...rows[0], participant_id: 'p2', participant_name: 'Ben',
    invoice: { ...invoice, id: 'i2', invoice_number: 'INV-10', participant: 'p2' },
}]

const cleanups: Array<() => void> = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))
beforeEach(() => {
    selection.zevId = '42'
    vi.clearAllMocks()
    api.fetchMe.mockResolvedValue(manager)
    api.overview.mockResolvedValue({ rows })
    api.charges.mockResolvedValue([])
    api.detail.mockResolvedValue(invoice)
    api.recordPayment.mockImplementation(async () => {
        api.overview.mockResolvedValue({ rows: settledRows })
        return { ...settledInvoice }
    })
})

async function render(expectedRows = rows.length, initialEntry = '/billing/invoices') {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    client.setQueryDefaults(queryKeys.invoices.periodOverviewRoot, { staleTime: Infinity })
    let auth: ReturnType<typeof useAuth>
    let navigate: ReturnType<typeof useNavigate>
    function BillingRoutes() {
        const session = useAuth()
        const go = useNavigate()
        useLayoutEffect(() => { auth = session; navigate = go }, [session, go])
        return session.isAuthenticated ? createElement(Routes, null,
            createElement(Route, { path: '/billing/invoices', element: createElement(InvoicesContent) }),
            createElement(Route, { path: '/billing/invoices/:invoiceId', element: createElement(InvoiceDetailPage) }),
        ) : null
    }
    async function signInAgain(user: User) {
        await act(async () => { auth.logout() })
        api.fetchMe.mockResolvedValue(user)
        await act(async () => { await auth.login(user.email, 'test') })
    }
    cleanups.push(() => { act(() => root.unmount()); client.clear(); container.remove() })
    const rerender = () => act(async () => root.render(
        createElement(MemoryRouter, { initialEntries: [initialEntry] },
            createElement(QueryClientProvider, { client },
                createElement(MantineProvider, null, createElement(AuthProvider, null, createElement(BillingRoutes))),
            ),
        ),
    ))
    await rerender()
    await waitForCondition(() => container.querySelectorAll('.invoice-rows tbody tr').length === expectedRows, 'the period rows')
    return { container, client, rerender, signInAgain, navigate: (url: string) => act(async () => { await navigate(url) }) }
}

async function paymentMenuItem(container: HTMLElement, rowIndex = 0) {
    await waitForCondition(() => document.querySelectorAll('[role="menuitem"]').length === 0, 'the previous menu to close')
    const trigger = container.querySelectorAll<HTMLButtonElement>('tbody tr button[aria-haspopup="menu"]')[rowIndex]
    await act(async () => { trigger.click() })
    let item: HTMLButtonElement | undefined
    await waitForCondition(() => {
        item = [...document.querySelectorAll<HTMLButtonElement>('[role="menuitem"]')]
            .find(node => node.textContent === 'pages.invoiceDetail.payments.record')
        return item !== undefined
    }, 'the record-payment menu item')
    return item!
}

function followInvoiceLink(container: HTMLElement) {
    return act(async () => { container.querySelector<HTMLAnchorElement>('a[href="/billing/invoices/i1"]')!.click() })
}

async function openDetail(container: HTMLElement) {
    await followInvoiceLink(container)
    await waitForCondition(() => !!container.querySelector('#invoice-payments-title'), 'the detail payments card')
    return container.querySelector<HTMLElement>('[aria-labelledby="invoice-payments-title"]')!
}

function submitForm() {
    return act(async () => { document.querySelector<HTMLButtonElement>('.form-modal button[type="submit"]')!.click() })
}

function setPaymentAmount(amount: string) {
    return act(async () => {
        setInputValue(document.querySelector<HTMLInputElement>('.form-modal input[inputmode="decimal"]')!, amount)
    })
}

function returnToPeriod(container: HTMLElement) {
    const back = [...container.querySelectorAll('a')].find(link => link.textContent === 'pages.invoiceDetail.backToInvoices')!
    return act(async () => { back.click() })
}

describe('single invoice approval', () => {
    const keys = queryKeys.invoices
    const draft: Invoice = {
        ...invoice, status: 'draft', payments: [], paid_chf: '0.00', outstanding_chf: '100.00',
        allowed_actions: ['approve', 'delete'],
    }
    const approved: Invoice = {
        ...draft, status: 'approved', allowed_actions: ['mark_sent', 'send_email'],
        approved_at: '2026-02-02T10:00:00Z', updated_at: '2026-02-02T10:00:00.123456Z',
    }
    const overview = (invoice: Invoice) => ({ rows: [{
        ...rows[0], invoice,
        generation_eligibility: invoice.status === 'draft' ? { state: 'eligible', invoice_id: null, invoice_number: null } : null,
    }] })
    const action = (container: HTMLElement, name: string) =>
        [...container.querySelectorAll('button')].find(button => button.textContent === `pages.invoices.${name}`)

    async function startApproval(entry: 'period' | 'detail') {
        const request = Promise.withResolvers<Invoice>()
        api.approve.mockReturnValueOnce(request.promise)
        api.detail.mockResolvedValue(draft)
        api.overview.mockResolvedValue(overview(draft))
        const page = await render(1, `/billing/invoices?period_start=${draft.period_start}&period_end=${draft.period_end}`)
        const { container } = page
        const periodKey = keys.periodOverview(draft.zev, draft.period_start, draft.period_end)
        if (entry === 'detail') await followInvoiceLink(container)
        await waitForCondition(() => !!action(container, 'approve'), 'the draft approval action')
        const button = action(container, 'approve')!
        await act(async () => { button.click(); button.click() })
        await waitForCondition(() => button.disabled, 'the pending approval')
        expect(api.approve).toHaveBeenCalledExactlyOnceWith(draft.id)
        return { ...page, request, periodKey }
    }

    it('updates the open detail from a row approval even when its first draft read finishes later', async () => {
        const { client, container, request, periodKey } = await startApproval('period')
        const read = Promise.withResolvers<Invoice>()
        api.detail.mockReturnValueOnce(read.promise)
        await followInvoiceLink(container)
        expect(api.detail).toHaveBeenCalledWith(draft.id)
        await act(async () => { request.resolve(approved) })
        await waitForCondition(() => !!action(container, 'sendEmail'), 'the approved detail')
        await act(async () => { read.resolve(draft) })
        expect(client.getQueryData(detailKey)).toEqual(approved)
        expect(client.getQueryState(periodKey)?.isInvalidated).toBe(true)
        expect(api.pushToast).not.toHaveBeenCalled()
    })

    it('restarts a first period read after leaving detail and ignores the pre-approval result', async () => {
        const { container, client, request, periodKey } = await startApproval('detail')
        const read = Promise.withResolvers<ReturnType<typeof overview>>()
        client.removeQueries({ queryKey: periodKey })
        api.overview.mockReturnValueOnce(read.promise).mockResolvedValue(overview(approved))
        await returnToPeriod(container)
        await waitForCondition(() => client.getQueryState(periodKey)?.fetchStatus === 'fetching', 'the draft period request')
        await act(async () => { request.resolve(approved) })
        await waitForCondition(() => !!action(container, 'sendEmail'), 'the approved row')
        await act(async () => { read.resolve(overview(draft)) })
        expect(client.getQueryData(periodKey)).toEqual(overview(approved))
        expect(client.getQueryData(detailKey)).toEqual(approved)
        expect(api.pushToast).not.toHaveBeenCalled()
    })

    it('locks charges and blocks generation in an open containing period', async () => {
        const { container, request, navigate } = await startApproval('period')
        const charge: Charge = {
            id: 'postage', description: 'Postage', zev: draft.zev, amount_chf: '10.00', charge_date: '2026-01-12',
            participants: [], allocation: 'all_participants', split_key: 'equal', vat_treatment: 'taxable',
            is_locked: false, created_at: '', updated_at: '',
        }
        const year = (blocker?: Invoice) => ({ rows: [{
            ...rows[0], invoice: null, generation_eligibility: {
                state: blocker ? 'blocked' : 'eligible', invoice_id: blocker?.id ?? null, invoice_number: blocker?.invoice_number ?? null,
            },
        }] })
        api.overview.mockResolvedValue(year())
        api.charges.mockResolvedValue([charge])
        await navigate('/billing/invoices?period_start=2026-01-01&period_end=2026-12-31')
        const chargeMenu = () => container.querySelector('.period-charges tbody button[aria-haspopup="menu"]')
        await waitForCondition(() => !!chargeMenu(), 'an editable charge')

        api.overview.mockResolvedValue(year(approved))
        api.charges.mockResolvedValue([{ ...charge, is_locked: true }])
        await act(async () => { request.resolve(approved) })
        await waitForCondition(() => !!action(container, 'reviewConflict') && !chargeMenu(), 'the blocked period and locked charge')
        expect(container.querySelector('.period-charges')?.textContent).toContain('Postage')
        expect(api.pushToast).not.toHaveBeenCalled()
    })

    it('refreshes only the submitting community and shows the approval on return', async () => {
        const { container, client, request, periodKey, rerender } = await startApproval('period')
        const related = (zev: string) => [
            keys.periodOverview(zev, '2026-01-01', '2026-12-31'), keys.list(zev, 'approved,sent,paid'),
            keys.readiness(zev), keys.readinessList(zev), keys.annualReport(zev, 2026),
            queryKeys.charges.list(zev, '2026-01-01', '2026-12-31'), queryKeys.charges.preview({ zev, charge_date: '2026-01-12' }),
        ]
        const affected = [...related('42'), keys.list(), keys.dashboard()]
        const unaffected = [...related('43'), keys.mine(), keys.credits(), keys.attention('42')]
        for (const key of [...affected, ...unaffected]) client.setQueryData(key, 'cached')
        selection.zevId = '43'
        api.overview.mockResolvedValue({ rows: [] })
        await rerender()
        await waitForCondition(() => api.overview.mock.calls.some(([params]) => params.zev_id === '43'), 'the new community')
        api.overview.mockClear()
        await act(async () => { request.resolve(approved) })
        for (const key of [periodKey, ...affected]) expect(client.getQueryState(key)?.isInvalidated, JSON.stringify(key)).toBe(true)
        for (const key of unaffected) expect(client.getQueryState(key)?.isInvalidated, JSON.stringify(key)).toBe(false)
        expect(client.getQueryData(detailKey)).toEqual(approved)
        expect(api.overview).not.toHaveBeenCalled()
        selection.zevId = '42'
        api.overview.mockResolvedValue(overview(approved))
        await rerender()
        await waitForCondition(() => !!action(container, 'sendEmail'), 'the approved row on return')
        expect(api.pushToast).not.toHaveBeenCalled()
    })

    it('suppresses feedback when the user leaves and returns before approval finishes', async () => {
        const { container, request } = await startApproval('period')
        await followInvoiceLink(container)
        await waitForCondition(() => !!action(container, 'approve'), 'the draft detail')
        await returnToPeriod(container)
        await waitForCondition(() => !!action(container, 'approve'), 'the original billing period')
        api.overview.mockResolvedValue(overview(approved))
        await act(async () => { request.resolve(approved) })
        await waitForCondition(() => !!action(container, 'sendEmail'), 'the approved row')
        expect(api.pushToast).not.toHaveBeenCalled()
    })

    it.each(['period', 'detail'] as const)('preserves newer detail when an older %s response arrives', async entry => {
        const { client, request } = await startApproval(entry)
        api.overview.mockResolvedValue(overview(settledInvoice))
        await act(async () => { client.setQueryData(detailKey, settledInvoice) })
        await act(async () => { request.resolve(approved) })
        expect(client.getQueryData(detailKey)).toEqual(settledInvoice)
        expect(api.pushToast).toHaveBeenCalledExactlyOnceWith('pages.invoices.messages.approved', 'success')
    })

    it.each(['period', 'detail'] as const)('ignores a %s approval after the same user signs in again', async entry => {
        const { client, request, signInAgain } = await startApproval(entry)
        await signInAgain(manager)
        const invalidate = vi.spyOn(client, 'invalidateQueries')
        const cancel = vi.spyOn(client, 'cancelQueries')
        await act(async () => { request.resolve(approved) })
        expect(client.getQueryData(detailKey)).toEqual(entry === 'detail' ? draft : undefined)
        expect(invalidate).not.toHaveBeenCalled()
        expect(cancel).not.toHaveBeenCalled()
        expect(api.pushToast).not.toHaveBeenCalled()
    })

    it.each(['period', 'detail'] as const)('suppresses delayed %s errors after navigation', async entry => {
        const { container, client, request } = await startApproval(entry)
        if (entry === 'detail') await returnToPeriod(container)
        else await act(async () => { container.querySelector<HTMLButtonElement>('button[aria-label="pages.invoices.nextPeriod"]')!.click() })
        await act(async () => { request.reject(new Error('Offline')) })
        expect(api.pushToast).not.toHaveBeenCalled()
        expect(client.getQueryData(detailKey)).toEqual(entry === 'detail' ? draft : undefined)
    })

    it('translates payment errors and keeps approval retryable on the submitting row', async () => {
        const { container, request } = await startApproval('period')
        const data = { code: 'invalid_payment_reference' }
        await act(async () => { request.reject({ isAxiosError: true, response: { data } }) })
        await waitForCondition(() => action(container, 'approve')?.disabled === false, 'the approval retry')
        expect(api.pushToast).toHaveBeenCalledExactlyOnceWith('pages.invoices.paymentError.reference', 'error')
    })
})

describe.each(['payment', 'charge'])('billing rollover during %s entry', kind => {
    beforeEach(() => {
        vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-02-28T22:59:59Z') })
        if (kind === 'charge') api.overview.mockResolvedValue({ rows: [{ ...rows[0], invoice: null }] })
    })
    afterEach(() => { vi.useRealTimers() })

    const amountInput = () => document.querySelector<HTMLInputElement>(kind === 'payment'
        ? '.form-modal input[inputmode="decimal"]' : '.form-modal input[type="number"]')

    async function edit() {
        const { container, rerender } = await render()
        const open = kind === 'payment'
            ? await paymentMenuItem(container)
            : container.querySelector<HTMLButtonElement>('.period-charges-header button')!
        await act(async () => { open.click() })
        amountInput()!.dispatchEvent(new Event('beforeinput', { bubbles: true }))
        act(() => setInputValue(amountInput()!, '17'))
        return rerender
    }

    function rollover() {
        vi.setSystemTime(new Date('2026-02-28T23:00:00Z'))
        act(() => { window.dispatchEvent(new Event('pageshow')) })
    }

    it('holds the implicit month until the form closes', async () => {
        await edit()
        rollover()
        expect(amountInput()?.value).toBe('17')
        expect(api.overview.mock.calls.at(-1)?.[0].period_start).toBe('2026-01-01')
        await act(async () => { document.querySelector<HTMLButtonElement>('.form-modal-close')!.click() })
        const discard = [...document.querySelectorAll('button')].find(button => button.textContent === 'common.unsavedChanges.discard')
        await act(async () => { discard!.click() })
        expect(api.overview.mock.calls.at(-1)?.[0].period_start).toBe('2026-02-01')
    })

    it('saves against the original invoice or charge date', async () => {
        await edit()
        rollover()
        if (kind === 'charge') {
            act(() => setInputValue(document.querySelector<HTMLInputElement>('.form-modal input[type="text"]')!, 'Postage'))
        }
        await submitForm()
        if (kind === 'charge') {
            expect(api.createCharge).toHaveBeenCalledWith(expect.objectContaining({ zev: '42', charge_date: '2026-01-31', amount_chf: '17.00' }))
        } else {
            expect(api.recordPayment).toHaveBeenCalledWith('i1', expect.objectContaining({ amount_chf: '17.00' }))
        }
    })

    it('releases the draft on community change before rollover', async () => {
        const rerender = await edit()
        selection.zevId = '43'
        await rerender()
        rollover()
        expect(amountInput()).toBeNull()
        expect(api.overview.mock.calls.at(-1)?.[0]).toMatchObject({ zev_id: '43', period_start: '2026-02-01' })
    })
})

describe('recording a payment from the period row menu', () => {
    it.each(['record', 'markPaid'] as const)('submits %s only once when clicked twice before the next render', async action => {
        const booking = Promise.withResolvers<Invoice>()
        const apiCall = action === 'record' ? api.recordPayment : api.markPaid
        apiCall.mockReturnValueOnce(booking.promise)
        const { container } = await render()
        let button: HTMLButtonElement
        if (action === 'record') {
            const record = await paymentMenuItem(container)
            await act(async () => { record.click() })
            await setPaymentAmount('10')
            button = document.querySelector<HTMLButtonElement>('.form-modal button[type="submit"]')!
        } else {
            button = [...container.querySelectorAll<HTMLButtonElement>('tbody tr button')].find(node => node.textContent === 'pages.invoices.markRestPaid')!
        }
        await act(async () => { button.click(); button.click() })
        expect(apiCall).toHaveBeenCalledOnce()
        await act(async () => { booking.resolve(settledInvoice) })
    })

    it('books the outstanding amount, updates cached detail and closes the dialog', async () => {
        const { container, client } = await render()
        client.setQueryData(detailKey, invoice)

        // The row's More menu offers the payment action for a partly paid invoice.
        const menuItem = await paymentMenuItem(container)
        await act(async () => { menuItem.click() })

        // The dialog names the invoice it was opened for and defaults to the outstanding amount.
        const dialog = document.querySelector('.form-modal')!
        expect(dialog.textContent).toContain('pages.invoiceDetail.payments.recordTitle')
        expect(dialog.textContent).toContain('pages.invoiceDetail.payments.invoiceContext({"number":"INV-9"})')
        expect(dialog.textContent).toContain('pages.invoiceDetail.payments.outstandingHint')
        expect(dialog.querySelector<HTMLInputElement>('input[inputmode="decimal"]')!.value).toBe('75.00')

        await submitForm()
        await waitForCondition(() => api.recordPayment.mock.calls.length === 1, 'the recorded payment')
        expect(api.recordPayment).toHaveBeenCalledWith('i1', expect.objectContaining({ amount_chf: '75.00', note: '' }))
        expect(api.pushToast).toHaveBeenCalledWith('pages.invoiceDetail.payments.recorded', 'success')
        expect(client.getQueryData(detailKey)).toEqual(settledInvoice)
        expect(api.detail).not.toHaveBeenCalled()

        // The dialog closes and the period reloads with the settled balance.
        await waitForCondition(() => document.querySelector('.form-modal') === null, 'the closed dialog')
        await waitForCondition(() => api.overview.mock.calls.length > 1, 'the refreshed period')
        await waitForCondition(
            () => container.textContent?.includes('100.00') && !container.textContent?.includes('75.00'),
            'the settled balance',
        )
        const actions = container.querySelector('tbody tr .invoice-row-actions')!
        expect(actions.querySelector('button[aria-haspopup="menu"]')).toBeNull()
        expect([...actions.querySelectorAll('button')].map((button) => button.textContent))
            .toEqual(['pages.invoices.generatePdf'])
    })

    it('locks other invoice menus while a dismissed payment is still pending', async () => {
        let resolve!: (value: Invoice) => void
        api.recordPayment.mockReturnValue(new Promise<Invoice>(done => { resolve = done }))
        api.overview.mockResolvedValue({ rows: twoRows })
        const { container } = await render(2)
        const item = await paymentMenuItem(container)
        await act(async () => { item.click() })
        const dialog = document.querySelector('.form-modal')!
        await submitForm()
        await waitForCondition(() => api.recordPayment.mock.calls.length === 1, 'the pending payment')
        await waitForCondition(() => dialog.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled, 'the disabled payment form')
        const markPaidButtons = [...container.querySelectorAll<HTMLButtonElement>('tbody tr button')]
            .filter(button => button.textContent === 'pages.invoices.markRestPaid')
        expect(markPaidButtons).toHaveLength(2)
        for (const button of markPaidButtons) {
            expect(button.disabled).toBe(true)
            await act(async () => { button.click() })
        }
        expect(api.markPaid).not.toHaveBeenCalled()
        // Even a retained form cannot resubmit while the request is open.
        await act(async () => { dialog.querySelector('form')!.requestSubmit() })
        await act(async () => { dialog.querySelector<HTMLButtonElement>('.form-modal-close')!.click() })
        const otherItem = await paymentMenuItem(container, 1)
        expect(otherItem.disabled).toBe(true)
        await act(async () => { otherItem.click() })
        expect(document.querySelector('.form-modal')).toBeNull()
        expect(api.recordPayment).toHaveBeenCalledTimes(1)
        await act(async () => { resolve(settledInvoice) })
        await waitForCondition(() => !otherItem.disabled, 'payment actions to unlock')
    })

    it('locks both actions across rows and an open dialog while mark-paid is pending', async () => {
        let resolve!: (value: Invoice) => void
        api.markPaid.mockReturnValue(new Promise<Invoice>(done => { resolve = done }))
        api.overview.mockResolvedValue({ rows: twoRows })
        const { container } = await render(2)
        const item = await paymentMenuItem(container)
        await act(async () => { item.click() })
        const dialog = document.querySelector('.form-modal')!
        const markPaidButtons = [...container.querySelectorAll<HTMLButtonElement>('tbody tr button')]
            .filter(button => button.textContent === 'pages.invoices.markRestPaid')
        await act(async () => { markPaidButtons[0].click() })
        await waitForCondition(() => dialog.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled, 'the locked payment dialog')
        expect(api.markPaid).toHaveBeenCalledWith('i1')
        for (const button of markPaidButtons) {
            expect(button.disabled).toBe(true)
            await act(async () => { button.click() })
        }
        await act(async () => { dialog.querySelector('form')!.requestSubmit() })
        expect(api.markPaid).toHaveBeenCalledTimes(1)
        expect(api.recordPayment).not.toHaveBeenCalled()
        await act(async () => { dialog.querySelector<HTMLButtonElement>('.form-modal-close')!.click() })
        const otherItem = await paymentMenuItem(container, 1)
        expect(otherItem.disabled).toBe(true)
        await act(async () => { resolve(settledInvoice) })
        await waitForCondition(() => !otherItem.disabled && markPaidButtons.every(button => !button.disabled), 'both payment actions to unlock')
    })

    it.each([['success', 'period'], ['error', 'period'], ['success', 'community']])('suppresses %s feedback after changing %s and refreshes the original view on success', async (outcome, change) => {
        let resolve!: (value: Invoice) => void
        let reject!: (error: Error) => void
        api.recordPayment.mockReturnValue(new Promise<Invoice>((done, fail) => { resolve = done; reject = fail }))
        const { container, client, rerender } = await render()
        const invalidate = vi.spyOn(client, 'invalidateQueries')
        const item = await paymentMenuItem(container)
        await act(async () => { item.click() })
        await submitForm()
        await waitForCondition(() => api.recordPayment.mock.calls.length === 1, 'the pending payment')
        const submitted = api.overview.mock.calls[0][0]
        await act(async () => { document.querySelector<HTMLButtonElement>('.form-modal-close')!.click() })
        if (change === 'period') {
            await act(async () => { container.querySelector<HTMLButtonElement>('button[aria-label="pages.invoices.prevPeriod"]')!.click() })
        } else {
            selection.zevId = '43'
            api.overview.mockResolvedValue({ rows: [] })
            await rerender()
        }
        await waitForCondition(() => api.overview.mock.calls.some(([params]) =>
            params.period_start !== submitted.period_start || params.zev_id !== submitted.zev_id), 'the new billing scope')
        invalidate.mockClear()
        api.pushToast.mockClear()
        await act(async () => {
            if (outcome === 'success') resolve(settledInvoice)
            else reject(new Error('network down'))
        })
        if (outcome === 'success') {
            expect(invalidate.mock.calls.map(([filters]) => filters?.queryKey)).toEqual(expect.arrayContaining([
                ['invoices', 'period-overview', '42', submitted.period_start, submitted.period_end],
                ['invoices', 'list'],
                ['invoices', 'mine'],
                ['invoices', 'readiness', '42'],
                ['invoices', 'readiness-list', '42'],
                ['invoices', 'attention', '42'],
            ]))
            expect(invalidate.mock.calls.filter(([filters]) => filters?.queryKey?.[1] === 'period-overview')).toHaveLength(1)
            expect(invalidate.mock.calls.some(([filters]) => filters?.queryKey?.includes('43'))).toBe(false)
        }
        expect(api.pushToast).not.toHaveBeenCalled()
    })

    it('blocks a second booking after a lost response even when the refreshed balance is unchanged', async () => {
        const { container } = await render()
        const item = await paymentMenuItem(container)
        await act(async () => { item.click() })
        await setPaymentAmount('10')
        const updated = { ...invoice, updated_at: '2026-02-01T11:00:00.000001+01:00' }
        api.overview.mockResolvedValue({ rows: [{ ...rows[0], invoice: updated }] })
        api.recordPayment.mockRejectedValueOnce(new Error('lost response'))
        await submitForm()
        const dialog = document.querySelector('.form-modal')!
        await waitForCondition(() => !!dialog.querySelector('[role="alert"]'), 'the changed payment notice')
        expect(dialog.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled).toBe(true)
        await submitForm()
        expect(api.recordPayment).toHaveBeenCalledOnce()
    })

    it('keeps the balance and dialog available to retry a failed payment', async () => {
        api.recordPayment.mockRejectedValueOnce(new Error('network down'))
        const { container, client } = await render()
        client.setQueryData(detailKey, invoice)
        const item = await paymentMenuItem(container)
        await act(async () => { item.click() })
        await submitForm()
        expect(api.pushToast).toHaveBeenCalledWith('pages.invoiceDetail.payments.recordUnconfirmed', 'error')
        expect(client.getQueryData(detailKey)).toEqual(invoice)
        expect(document.querySelector('.form-modal')).not.toBeNull()
    })
})

describe('payment completion after navigation', () => {
    it('locks removal while a booking saves and reopens the balance when that payment is removed', async () => {
        const booking = Promise.withResolvers<Invoice>()
        api.recordPayment.mockReturnValueOnce(booking.promise)
        const { container, client } = await render()
        const card = await openDetail(container)
        const record = [...card.querySelectorAll('button')].find(button => button.textContent === 'pages.invoiceDetail.payments.record')!
        await act(async () => { record.click() })
        await submitForm()
        await act(async () => { document.querySelector<HTMLButtonElement>('.form-modal-close')!.click() })
        const removeButtons = () => card.querySelectorAll<HTMLButtonElement>('[aria-label="pages.invoiceDetail.payments.remove"]')
        expect(removeButtons()[0].disabled).toBe(true)
        await act(async () => { booking.resolve(settledInvoice) })
        await waitForCondition(() => removeButtons().length === 2 && !removeButtons()[1].disabled, 'the saved payment')

        const reopened = { ...invoice, updated_at: '2026-02-02T11:01:00+01:00' }
        api.deletePayment.mockResolvedValueOnce(reopened)
        const balanceRow = [...card.querySelectorAll('tbody tr')].find(row => row.textContent?.includes('Balance'))!
        await act(async () => { balanceRow.querySelector<HTMLButtonElement>('button')!.click() })
        await act(async () => { document.querySelector<HTMLButtonElement>('.confirm-dialog .button-danger')!.click() })
        await waitForCondition(() => card.textContent?.includes('"outstanding":"CHF 75.00"') === true, 'the reopened balance')
        expect(client.getQueryData(detailKey)).toEqual(reopened)
        expect(api.pushToast).toHaveBeenCalledWith('pages.invoiceDetail.payments.removed', 'success')
    })

    it('keeps the paid balance when the earlier row payment arrives after settlement on detail', async () => {
        const booking = Promise.withResolvers<Invoice>()
        const ten = { ...deposit, id: 'pay-ten', amount_chf: '10.00', note: 'Instalment' }
        const partial = {
            ...invoice, paid_chf: '35.00', outstanding_chf: '65.00', payments: [deposit, ten],
            updated_at: '2026-02-02T10:00:00.123456Z',
        }
        const settled = { ...settledInvoice, payments: [deposit, ten, { ...deposit, id: 'pay-rest', amount_chf: '65.00', note: 'Final payment' }] }
        api.recordPayment.mockReturnValueOnce(booking.promise)
        api.markPaid.mockResolvedValueOnce(settled)
        const { container, client } = await render()
        const record = await paymentMenuItem(container)
        await act(async () => { record.click() })
        await setPaymentAmount('10')
        await submitForm()
        expect(api.recordPayment).toHaveBeenCalledWith(invoice.id, expect.objectContaining({ amount_chf: '10.00' }))
        await act(async () => { document.querySelector<HTMLButtonElement>('.form-modal-close')!.click() })
        // The server committed the instalment. Its POST response is still in transit.
        api.detail.mockResolvedValueOnce(partial)
        const card = await openDetail(container)
        const settle = [...card.querySelectorAll('button')].find(button => button.textContent === 'pages.invoices.markRestPaid')!
        await act(async () => { settle.click() })
        await waitForCondition(() => card.textContent?.includes('Final payment') === true, 'the final settlement')
        await act(async () => { booking.resolve(partial) })
        expect(card.textContent).toContain('"outstanding":"CHF 0.00"')
        expect(client.getQueryData(detailKey)).toEqual(settled)
        expect(api.pushToast).toHaveBeenCalledOnce()
    })

    it('keeps the paid balance when an older detail read is already resolving', async () => {
        const client = new QueryClient()
        const read = Promise.withResolvers<Invoice>()
        client.setQueryData(detailKey, invoice)
        const pendingRead = client.fetchQuery({ queryKey: detailKey, queryFn: () => read.promise })
        read.resolve(invoice)
        // The request has resolved, while QueryClient still has to apply the read.
        await Promise.resolve()
        await cacheUpdatedInvoice(client, settledInvoice, () => true)
        await pendingRead
        expect(client.getQueryData(detailKey)).toEqual(settledInvoice)
        client.clear()
    })

    it('discards the payment if the session ends while cancelling a detail read', async () => {
        const { container, client, signInAgain } = await render()
        const cancellation = Promise.withResolvers<void>()
        const cancel = vi.spyOn(client, 'cancelQueries').mockReturnValueOnce(cancellation.promise)
        const record = await paymentMenuItem(container)
        await act(async () => { record.click() })
        await submitForm()
        await waitForCondition(() => cancel.mock.calls.length > 0, 'the pending detail cancellation')
        await signInAgain({ ...manager, id: 2 })
        await act(async () => { cancellation.resolve() })
        expect(client.getQueryData(detailKey)).toBeUndefined()
        expect(api.pushToast).not.toHaveBeenCalled()
    })

    it('shows a payment recorded on detail immediately and refreshes the billing period', async () => {
        const { container, client } = await render()
        const originalPeriod = api.overview.mock.calls[0][0]
        const card = await openDetail(container)
        expect(card.textContent).toContain('"outstanding":"CHF 75.00"')
        const record = [...card.querySelectorAll('button')].find(button => button.textContent === 'pages.invoiceDetail.payments.record')!
        await act(async () => { record.click() })
        await submitForm()
        await waitForCondition(() => card.textContent?.includes('"outstanding":"CHF 0.00"') === true, 'the settled balance')
        expect(card.textContent).toContain('Balance')
        expect(client.getQueryData(detailKey)).toEqual(settledInvoice)
        api.overview.mockClear()
        await returnToPeriod(container)
        await waitForCondition(() => api.overview.mock.calls.length > 0, 'the refreshed original period')
        expect(api.overview).toHaveBeenCalledWith(originalPeriod)
        await waitForCondition(() => !!container.querySelector('tbody tr') && !container.textContent?.includes('75.00'), 'the settled row')
    })

    it('shows a late row settlement in the open detail before its pending read finishes', async () => {
        const booking = Promise.withResolvers<Invoice>()
        const oldRead = Promise.withResolvers<Invoice>()
        api.markPaid.mockReturnValueOnce(booking.promise)
        api.detail.mockReturnValueOnce(oldRead.promise)
        const { container, client } = await render()
        client.setQueryData(detailKey, invoice)
        const settle = [...container.querySelectorAll('tbody tr button')].find(button => button.textContent === 'pages.invoices.markRestPaid')!
        await act(async () => { settle.click() })
        const card = await openDetail(container)
        expect(api.detail).toHaveBeenCalledWith(invoice.id)
        await act(async () => { booking.resolve(settledInvoice) })
        await waitForCondition(() => container.textContent?.includes('Balance') === true, 'the newly booked payment')
        expect(card.textContent).toContain('"outstanding":"CHF 0.00"')
        expect(client.getQueryData(detailKey)).toEqual(settledInvoice)
        expect(api.pushToast).not.toHaveBeenCalled()
        await act(async () => { oldRead.resolve(invoice) })
        expect(client.getQueryData(detailKey)).toEqual(settledInvoice)
    })

    it.each(['period', 'detail', 'remove'])('discards a late %s payment response after signing in again', async entry => {
        const booking = Promise.withResolvers<Invoice>()
        const { container, client, signInAgain } = await render()
        if (entry === 'remove') {
            api.deletePayment.mockReturnValueOnce(booking.promise)
            const card = await openDetail(container)
            await act(async () => { card.querySelector<HTMLButtonElement>('[aria-label="pages.invoiceDetail.payments.remove"]')!.click() })
            await act(async () => { document.querySelector<HTMLButtonElement>('.confirm-dialog .button-danger')!.click() })
            expect(api.deletePayment).toHaveBeenCalledWith(invoice.id, deposit.id)
            const controls = card.querySelectorAll<HTMLButtonElement>('.card-header button, button[aria-label="pages.invoiceDetail.payments.remove"]')
            expect(controls).toHaveLength(3)
            expect([...controls].every(button => button.disabled)).toBe(true)
        } else {
            api.recordPayment.mockReturnValueOnce(booking.promise)
            const record = entry === 'period' ? await paymentMenuItem(container) :
                [...(await openDetail(container)).querySelectorAll('button')].find(button => button.textContent === 'pages.invoiceDetail.payments.record')!
            await act(async () => { record.click() })
            await submitForm()
            expect(api.recordPayment).toHaveBeenCalledOnce()
        }
        const incoming = { ...invoice, allowed_actions: [], payments: null }
        api.detail.mockResolvedValue(incoming)
        // Even a new session for the very same account must ignore the old booking.
        await signInAgain(entry === 'detail' ? manager : { ...manager, id: 2 })
        if (entry !== 'period') await waitForCondition(() => client.getQueryData<Invoice>(detailKey)?.payments === null, 'the incoming invoice')
        await act(async () => { booking.resolve(settledInvoice) })
        expect(client.getQueryData(detailKey)).toEqual(entry === 'period' ? undefined : incoming)
        expect(api.pushToast).not.toHaveBeenCalled()
    })
})
