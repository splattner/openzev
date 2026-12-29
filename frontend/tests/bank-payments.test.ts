import { MantineProvider } from '@mantine/core'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import type { BankImportResult, BankTransaction } from '../src/types/api'

const api = vi.hoisted(() => ({
    imports: vi.fn(), transactions: vi.fn(), upload: vi.fn(), assign: vi.fn(), dismiss: vi.fn(), invoices: vi.fn(),
}))
const access = vi.hoisted(() => ({ canWriteSelectedCommunity: true }))
const pushToast = vi.hoisted(() => vi.fn())
vi.mock('../src/lib/api/bankPayments', () => ({
    BANK_PAGE_SIZE: 50,
    fetchBankImports: api.imports,
    fetchBankTransactions: api.transactions,
    importBankFile: api.upload,
    assignBankTransaction: api.assign,
    dismissBankTransaction: api.dismiss,
}))
vi.mock('../src/lib/api/invoices', () => ({ fetchInvoices: api.invoices }))
vi.mock('../src/lib/managedZev', () => ({ useManagedZev: () => ({ selectedZevId: 'z1', selectedZev: { id: 'z1' } }) }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { id: 1 } }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast }) }))
vi.mock('../src/lib/communityAccess', () => ({ useCommunityAccess: () => ({ ...access, isZevScope: true }) }))
vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }), formatShortDate: (day: string) => day, formatDateTime: (day: string) => day,
}))

import i18n, { i18nReady } from '../src/i18n'
import { assignmentChoices, canAssign, defaultAmount, formatBankAmount, summarizeImports, type BankInvoiceChoice } from '../src/features/bankPayments/bankPayments'
import { BillingPaymentsPage } from '../src/pages/BillingPaymentsPage'
import { waitForCondition } from './helpers/waitForCondition'

const page = <T>(results: T[], count = results.length) => ({ count, results, next: null, previous: null })
const choice = (id: string, outstanding = '100.00', status = 'sent'): BankInvoiceChoice => ({
    id, invoice_number: `INV-${id}`, participant_name: 'Anna Muster', status, outstanding_chf: outstanding,
})
const payment = (overrides: Partial<BankTransaction> = {}): BankTransaction => ({
    id: 't1', zev: 'z1', booked_on: '2026-03-02', amount: '100.00', currency: 'CHF', is_reversal: false,
    remaining: '100.00', reference: '', debtor_name: 'Anna Muster', remittance: 'Strom', status: 'open', reason: 'no_reference',
    note: '', payments: [], invoice_number: null, resolved_by_name: null,
    created_at: '2026-03-03T08:00:00Z', ...overrides,
})
const imported = (overrides: Partial<BankImportResult> = {}): BankImportResult => ({
    id: 'i1', zev: 'z1', file_name: 'camt.xml', booked_count: 2, review_count: 1,
    reversed_count: 0, duplicate_count: 0, skipped_count: 0, created_by_name: 'Vera', created_at: '2026-03-03T08:00:00Z',
    other_zevs: [], ...overrides,
})

it('shows the bank currency and reversal sign only with an amount', () => {
    expect(formatBankAmount(' ', 'CHF', true)).toBe('—')
    expect(formatBankAmount('invalid', 'EUR')).toBe('—')
    expect(formatBankAmount('0', 'CHF', true)).toBe('CHF 0.00')
    expect(formatBankAmount('7.5', 'EUR', true)).toBe('EUR −7.50')
})

describe('assigning a payment', () => {
    it('waits for the Swiss booking day even without a reference', () => {
        vi.useFakeTimers()
        try {
            const tomorrow = payment({ booked_on: '2026-03-03' })
            vi.setSystemTime(new Date('2026-03-02T22:59:59Z'))
            expect(canAssign(tomorrow)).toBe(false)
            vi.setSystemTime(new Date('2026-03-02T23:00:00Z'))
            expect(canAssign(tomorrow)).toBe(true)
        } finally {
            vi.useRealTimers()
        }
    })

    it('offers only open CHF credits for assignment', () => {
        expect(canAssign(payment())).toBe(true)
        expect(canAssign(payment({ currency: 'EUR' }))).toBe(false)
        expect(canAssign(payment({ is_reversal: true }))).toBe(false)
        expect(canAssign(payment({ status: 'booked' }))).toBe(false)
        expect(canAssign(payment({ remaining: '0.00', reason: 'used_elsewhere' }))).toBe(false)
    })

    it('ranks the named invoice, a whole invoice number, then exact balances with the payer first', () => {
        const sent = [
            choice('a'), choice('b', '30.00'), choice('c', '40.00'), choice('d', '0.00'),
            { ...choice('e'), participant_name: 'Mr. Chris Meier' }, choice('f', '5.00', 'paid'),
        ]
        const { matching, other } = assignmentChoices(
            payment({ invoice_number: 'INV-c', remittance: 'Invoice INV-b', debtor_name: 'Meier Chris' }), sent,
        )
        expect(matching.map((row) => row.id)).toEqual(['c', 'b', 'e', 'a'])
        expect(other.map((row) => row.id)).toEqual([])
    })

    it('ignores a number inside a longer identifier and caps suggestions at three', () => {
        const sent = [choice('1', '10.00'), choice('2'), choice('3'), choice('4'), choice('5')]
        const { matching, other } = assignmentChoices(payment({ remittance: 'INV-10 INV-1A XINV-1' }), sent)
        expect(matching.map((row) => row.id)).toEqual(['2', '3', '4'])
        expect(other.map((row) => row.id)).toEqual(['1', '5'])
    })

    it('books at most what the invoice needs and what is left of the payment', () => {
        expect(defaultAmount(payment({ remaining: '80.00' }), choice('a'))).toBe('80.00')
        expect(defaultAmount(payment(), choice('a', '30.50'))).toBe('30.50')
    })
})

it('adds up several files and merges the payments of other communities', () => {
    const summary = summarizeImports([
        imported({ other_zevs: [{ id: 'z2', name: 'Nord', count: 1 }] }),
        imported({ booked_count: 1, other_zevs: [{ id: 'z2', name: 'Nord', count: 2 }] }),
    ])
    expect(summary).toMatchObject({ booked_count: 3, otherZevs: [{ id: 'z2', name: 'Nord', count: 3 }] })
})

describe('payments page', () => {
    const cleanups: Array<() => void> = []
    beforeAll(async () => { await i18nReady; await i18n.changeLanguage('en') })
    afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))
    beforeEach(() => {
        vi.clearAllMocks()
        access.canWriteSelectedCommunity = true
        api.imports.mockResolvedValue(page([imported()]))
        api.transactions.mockResolvedValue(page([payment()]))
        api.invoices.mockResolvedValue([choice('a'), choice('b', '40.00')])
    })

    let rerender: () => Promise<void>
    async function mount() {
        const container = document.createElement('div')
        document.body.append(container)
        const root = createRoot(container)
        const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
        rerender = async () => {
            await act(async () => root.render(createElement(QueryClientProvider, { client },
                createElement(MantineProvider, null, createElement(MemoryRouter, null, createElement(BillingPaymentsPage))))))
        }
        await rerender()
        cleanups.push(() => { act(() => root.unmount()); client.clear(); container.remove() })
        return container
    }
    const button = (label: string) => [...document.querySelectorAll('button')].find((el) => el.textContent?.trim() === label)
    const click = async (label: string) => { await act(async () => button(label)!.click()) }

    it('explains what to do before the first import', async () => {
        api.imports.mockResolvedValue(page([]))
        api.transactions.mockResolvedValue(page([]))
        const container = await mount()
        await waitForCondition(() => !!container.textContent?.includes('No bank file imported yet'), 'empty state')
        expect(button('Import bank file')).toBeTruthy()
    })

    it('lets viewers find transferred payments when no imports or open payments remain', async () => {
        access.canWriteSelectedCommunity = false
        api.imports.mockResolvedValue(page([]))
        api.transactions.mockResolvedValueOnce(page([])).mockResolvedValue(page([payment({ status: 'booked', remaining: '0.00' })]))
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('select'), 'status filter')
        const filter = container.querySelector('select')!
        await act(async () => {
            filter.value = 'booked'
            filter.dispatchEvent(new Event('change', { bubbles: true }))
        })
        await waitForCondition(() => !!container.textContent?.includes('Anna Muster'), 'transferred payment')
        expect(api.transactions).toHaveBeenLastCalledWith('z1', 'booked', 1, undefined)
        expect(button('Import bank file')).toBeUndefined()
    })

    it('pages the queue and sorts across pages from the first result', async () => {
        api.transactions.mockResolvedValue(page([payment()], 51))
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'payment row')
        await act(async () => container.querySelector<HTMLButtonElement>('button[aria-label="Next page"]')!.click())
        await waitForCondition(() => api.transactions.mock.calls.length === 2, 'page 2')
        expect(api.transactions).toHaveBeenLastCalledWith('z1', 'open', 2, undefined)
        await waitForCondition(() => !!button('Amount'), 'amount heading')
        await click('Amount')
        await waitForCondition(() => api.transactions.mock.calls.length === 3, 'sorted list')
        expect(api.transactions).toHaveBeenLastCalledWith('z1', 'open', 1, 'amount')
    })

    it('orders cards on the server from a one-row last page and restores the default order', async () => {
        vi.stubGlobal('ResizeObserver', undefined)
        cleanups.push(() => vi.unstubAllGlobals())
        const style = document.createElement('style')
        style.textContent = '.responsive-table-head { --table-card-layout: 1; }'
        document.head.append(style)
        cleanups.push(() => style.remove())
        api.transactions.mockResolvedValue(page([payment()], 51))
        const container = await mount()
        const sort = () => container.querySelector<HTMLSelectElement>('.invoice-rows select')
        await waitForCondition(() => !!sort(), 'card ordering')
        expect([...sort()!.options].map(option => option.text)).toEqual([
            'Default order', 'Payer (ascending)', 'Payer (descending)', 'Amount (ascending)', 'Amount (descending)',
        ])
        await act(async () => container.querySelector<HTMLButtonElement>('button[aria-label="Next page"]')!.click())
        await waitForCondition(() => api.transactions.mock.calls.length === 2 && !!container.querySelector('tbody tr'), 'last page')
        expect(api.transactions).toHaveBeenLastCalledWith('z1', 'open', 2, undefined)

        const choose = async (order: string) => {
            const select = sort()!
            select.focus()
            await act(async () => {
                select.value = order
                select.dispatchEvent(new Event('change', { bubbles: true }))
            })
            expect(api.transactions).toHaveBeenLastCalledWith('z1', 'open', 1, order || undefined)
            expect(document.activeElement).toBe(select)
            expect(sort()?.value).toBe(order)
        }
        const payer = Promise.withResolvers<unknown>()
        const amount = Promise.withResolvers<unknown>()
        api.transactions.mockReturnValueOnce(payer.promise).mockReturnValueOnce(amount.promise)
        await choose('payer')
        expect(container.querySelector('.invoice-rows tbody tr, .invoice-rows button')).toBeNull()
        await choose('-amount')
        await act(async () => payer.resolve(page([payment({ debtor_name: 'Superseded' })], 51)))
        expect(container.textContent).not.toContain('Superseded')

        const calls = api.transactions.mock.calls.length
        const head = container.querySelector<HTMLElement>('.invoice-rows thead')!
        head.style.setProperty('--table-card-layout', '0')
        await act(async () => window.dispatchEvent(new Event('resize')))
        expect(sort()).toBeNull()
        const active = head.querySelector('th[aria-sort="descending"] button')
        expect(active?.textContent).toContain('Amount')
        expect(document.activeElement).toBe(active)
        await act(async () => amount.resolve(page([payment({ debtor_name: 'Latest' })], 51)))
        await waitForCondition(() => !!container.textContent?.includes('Latest'), 'latest order')
        expect(document.activeElement).toBe(active)
        head.style.setProperty('--table-card-layout', '1')
        await act(async () => window.dispatchEvent(new Event('resize')))
        expect(document.activeElement).toBe(sort())
        expect(sort()?.value).toBe('-amount')
        expect(api.transactions).toHaveBeenCalledTimes(calls)

        await choose('')
    })

    it('opens the next page of history independently of the queue', async () => {
        api.imports.mockResolvedValue(page([imported()], 51))
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('details'), 'history')
        const disclosure = container.querySelector('details')!
        act(() => {
            disclosure.open = true
            disclosure.dispatchEvent(new Event('toggle'))
        })
        await waitForCondition(() => !!disclosure.querySelector('tbody tr'), 'import row')
        api.imports.mockResolvedValue(page([imported({ file_name: 'older.xml' })], 51))
        await act(async () => disclosure.querySelector<HTMLButtonElement>('button[aria-label="Next page"]')!.click())
        await waitForCondition(() => !!disclosure.textContent?.includes('older.xml'), 'older import')
        expect(api.imports).toHaveBeenLastCalledWith('z1', 2)
        expect(api.transactions).toHaveBeenCalledTimes(1)
    })

    it('outlines Assign first and keeps dismissal labelled even when it stands alone', async () => {
        api.transactions.mockResolvedValue(page([
            payment(),
            payment({ id: 'reversal', is_reversal: true, reason: 'reversal_unmatched', remaining: '0.00' }),
        ]))
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'payment rows')
        const [credit, reversal] = container.querySelectorAll('tbody .invoice-actions-cell')
        const [assign, dismiss] = credit.querySelectorAll('button')
        expect(assign.textContent).toBe('Assign')
        expect(assign.matches('.button-outline.button-compact')).toBe(true)
        expect(reversal.querySelectorAll('button')).toHaveLength(1)
        for (const action of [dismiss, reversal.querySelector('button')!]) {
            expect(action.textContent).toBe('Close without an invoice')
            expect(action.matches('.button-secondary.button-destructive.button-compact')).toBe(true)
        }
    })

    it.each(['Escape', 'Cancel'])('returns focus to each payment action on %s without recording a decision', async (exit) => {
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'payment row')
        for (const label of ['Assign', 'Close without an invoice']) {
            const opener = button(label)!
            await act(async () => opener.click())
            const focused = document.activeElement!
            expect(focused.closest('[role="dialog"]')).not.toBeNull()
            if (exit === 'Escape') {
                act(() => {
                    focused.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }))
                })
            } else {
                await click('Cancel')
            }
            expect(document.activeElement).toBe(opener)
        }
        expect(api.assign).not.toHaveBeenCalled()
        expect(api.dismiss).not.toHaveBeenCalled()
    })

    it('shows why a payment waits and books it on the suggested invoice', async () => {
        api.assign.mockResolvedValue(payment({ status: 'booked', remaining: '0.00' }))
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'payment row')
        expect(container.textContent).toContain('No payment reference.')
        expect(api.invoices).not.toHaveBeenCalled()

        await click('Assign')
        await waitForCondition(() => document.querySelectorAll('optgroup').length === 2, 'invoice choices')
        expect(document.querySelector('select[required]')).toHaveProperty('value', 'a')
        expect(document.querySelector('option:checked[value="a"]')?.textContent).toContain('Anna Muster')
        expect(document.getElementById('assign-outstanding')?.textContent).toMatch(/100\.00 outstanding/)
        await click('Book payment')
        await waitForCondition(() => pushToast.mock.calls.length > 0, 'confirmation')
        expect(api.assign).toHaveBeenCalledWith('t1', { invoice: 'a', amount_chf: '100.00', expected_remaining: '100.00' })
        expect(pushToast).toHaveBeenCalledWith('Payment booked.', 'success')
    })

    const openAssign = async () => {
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'payment row')
        await click('Assign')
        await waitForCondition(() => document.querySelectorAll('optgroup').length === 2, 'invoice choices')
        return container
    }

    it('says what is left after booking a part', async () => {
        api.assign.mockResolvedValue(payment({ reason: 'partly_assigned', remaining: '40.00' }))
        await openAssign()
        const amount = document.querySelector<HTMLInputElement>('input[inputmode="decimal"]')!
        await act(async () => {
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(amount, '60,0')
            amount.dispatchEvent(new Event('input', { bubbles: true }))
        })
        await click('Book payment')
        await waitForCondition(() => pushToast.mock.calls.length > 0, 'confirmation')
        expect(api.assign).toHaveBeenCalledWith('t1', { invoice: 'a', amount_chf: '60.00', expected_remaining: '100.00' })
        expect(pushToast).toHaveBeenCalledWith('Payment booked. CHF 40.00 remains to be assigned.', 'success')
    })

    it('refuses a fraction of a cent instead of rounding an explicit booking', async () => {
        await openAssign()
        const amount = document.querySelector<HTMLInputElement>('input[inputmode="decimal"]')!
        await act(async () => {
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(amount, '10.005')
            amount.dispatchEvent(new Event('input', { bubbles: true }))
        })
        await click('Book payment')
        expect(amount.getAttribute('aria-invalid')).toBe('true')
        expect(api.assign).not.toHaveBeenCalled()
    })

    it('requires an explicit retry with the original balance after reconnecting', async () => {
        api.assign.mockRejectedValue(new Error('Lost response'))
        await openAssign()
        api.transactions.mockResolvedValue(page([payment({ remaining: '60.00' })]))
        const amount = document.querySelector<HTMLInputElement>('input[inputmode="decimal"]')!
        await act(async () => {
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(amount, '40')
            amount.dispatchEvent(new Event('input', { bubbles: true }))
        })
        onlineManager.setOnline(false)
        try {
            await click('Book payment')
            await waitForCondition(() => pushToast.mock.calls.length > 0, 'network failure')
            expect(pushToast).toHaveBeenCalledWith('Payment unconfirmed. Check recorded payments before retrying.', 'error')
            expect(api.assign).toHaveBeenCalledOnce()
        } finally {
            await act(async () => { onlineManager.setOnline(true) })
        }
        await waitForCondition(() => api.transactions.mock.calls.length > 1, 'refreshed balance')
        expect(api.assign).toHaveBeenCalledOnce()
        await click('Book payment')
        await waitForCondition(() => api.assign.mock.calls.length === 2, 'retry')
        expect(api.assign.mock.calls[1]).toEqual(['t1', { invoice: 'a', amount_chf: '40.00', expected_remaining: '100.00' }])
    })

    it('books once however fast the button is clicked', async () => {
        let answer: (updated: BankTransaction) => void = () => undefined
        api.assign.mockReturnValue(new Promise((resolve) => { answer = resolve }))
        await openAssign()
        await act(async () => { button('Book payment')!.click(); button('Book payment')!.click() })
        await act(async () => answer(payment({ status: 'booked', remaining: '0.00' })))
        await waitForCondition(() => pushToast.mock.calls.length > 0, 'confirmation')
        expect(api.assign).toHaveBeenCalledTimes(1)
    })

    it('keeps the dialog open when the server refuses, and allows another try', async () => {
        api.assign.mockRejectedValue({
            isAxiosError: true, response: { data: { code: 'bank_transaction_used_elsewhere', detail: 'x' } },
        })
        await openAssign()
        await click('Book payment')
        await waitForCondition(() => pushToast.mock.calls.length > 0, 'refusal')
        expect(pushToast).toHaveBeenCalledWith('This payment is no longer available here. Check the other communities on this account.', 'error')
        expect(document.querySelector('[role="dialog"]')).toBeTruthy()
        await click('Book payment')
        await waitForCondition(() => api.assign.mock.calls.length === 2, 'second try')
    })

    it('moves the focus to the list when the row that had it is gone', async () => {
        api.assign.mockResolvedValue(payment({ status: 'booked', remaining: '0.00' }))
        const container = await openAssign()
        api.transactions.mockResolvedValue(page([]))
        await click('Book payment')
        await waitForCondition(() => !!container.textContent?.includes('Nothing to review'), 'empty list')
        await waitForCondition(() => document.activeElement?.getAttribute('aria-label') === 'To review', 'focus on the list')
    })

    it('closes a payment with a note and focuses the list when the row disappears', async () => {
        api.dismiss.mockResolvedValue(payment({ status: 'dismissed' }))
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'payment row')
        await click('Close without an invoice')
        const dialog = document.querySelector('[role="dialog"], [role="alertdialog"]')!
        expect(dialog.textContent).toContain('The payment is not assigned to any invoice.')
        expect(dialog.textContent).toContain('The payer’s name and message are deleted. This cannot be undone.')
        expect(api.dismiss).not.toHaveBeenCalled()
        const note = dialog.querySelector<HTMLInputElement>('input[type="text"]')!
        await act(async () => {
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(note, ' Rent ')
            note.dispatchEvent(new Event('input', { bubbles: true }))
        })
        api.transactions.mockResolvedValue(page([]))
        await act(async () => [...dialog.querySelectorAll('button')].find((el) => el.textContent === 'Close without an invoice')!.click())
        await waitForCondition(() => pushToast.mock.calls.length > 0, 'confirmation')
        expect(api.dismiss).toHaveBeenCalledWith('t1', 'Rent', '100.00')
        await waitForCondition(() => document.activeElement?.getAttribute('aria-label') === 'To review', 'focus on the list')
    })

    it('says that only the rest is closed when a part is booked', async () => {
        api.transactions.mockResolvedValue(page([payment({
            reason: 'overpaid', remaining: '30.00', payments: [
                { invoice_id: 'a', invoice_number: 'INV-a', amount_chf: '40.00' },
                { invoice_id: 'a', invoice_number: 'INV-a', amount_chf: '30.00' },
            ],
        })]))
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'payment row')
        // Two bookings on one invoice are two lines.
        expect(container.querySelectorAll('tbody a[href="/billing/invoices/a"]')).toHaveLength(2)
        await click('Close remainder')
        const dialog = document.querySelector('[role="dialog"], [role="alertdialog"]')!
        expect(dialog.textContent).toContain('Close the remaining CHF 30.00?')
        expect(dialog.textContent).toContain('Existing bookings stay. The payer’s name and message will be permanently deleted.')
        expect(api.dismiss).not.toHaveBeenCalled()
    })

    it('keeps the filter in place while another status loads or fails', async () => {
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'payment row')
        const filter = container.querySelector('select')!
        filter.focus()
        api.transactions.mockRejectedValue(new Error('offline'))
        await act(async () => {
            filter.value = 'booked'
            filter.dispatchEvent(new Event('change', { bubbles: true }))
        })
        await waitForCondition(() => !!container.textContent?.includes('Failed to load the payments.'), 'error')
        expect(container.querySelector('select')).toBe(filter)
        expect(document.activeElement).toBe(filter)
    })

    it('uploads the files one after the other and reports the one that failed', async () => {
        api.upload.mockResolvedValueOnce(imported({ duplicate_count: 4 })).mockRejectedValueOnce({
            isAxiosError: true, response: { data: { code: 'camt_wrong_message', detail: 'x', params: { found: 'camt.053.001.08' } } },
        })
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'payment row')
        await click('Import bank file')
        const input = document.querySelector<HTMLInputElement>('input[type="file"]')!
        const files = [new File(['a'], 'a.xml'), new File(['b'], 'b.xml'), new File(['c'], 'c.xml')]
        api.upload.mockRejectedValueOnce({ isAxiosError: true, response: { status: 413 } })
        Object.defineProperty(input, 'files', { value: files })
        await act(async () => { input.dispatchEvent(new Event('change', { bubbles: true })) })
        await click('Import')
        await waitForCondition(() => !!button('Close'), 'result')

        expect(api.upload.mock.calls).toEqual(files.map(file => ['z1', file]))
        const dialog = document.querySelector('[role="dialog"]')!
        expect(dialog.textContent).toContain('c.xml: The file is too large. The limit is 8\u00a0MB.')
        expect(dialog.textContent).toContain('2 payments booked')
        expect(dialog.textContent).toContain('4 duplicates skipped')
        expect(dialog.textContent).toContain('b.xml: This is not a camt.054 file but “camt.053.001.08”.')
    })

    it('shows the final open count when a later file settles an earlier payment', async () => {
        api.upload.mockResolvedValueOnce(imported({ booked_count: 0, review_count: 1 }))
            .mockResolvedValueOnce(imported({ booked_count: 1, review_count: 0 }))
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'payment row')
        await click('Import bank file')
        const input = document.querySelector<HTMLInputElement>('input[type="file"]')!
        Object.defineProperty(input, 'files', { value: [new File(['a'], 'short.xml'), new File(['b'], 'detail.xml')] })
        await act(async () => { input.dispatchEvent(new Event('change', { bubbles: true })) })
        api.transactions.mockResolvedValue(page([]))
        await click('Import')
        await waitForCondition(() => !!document.querySelector('[role="dialog"]')?.textContent?.includes('0 payments now open'), 'final count')
        expect(document.querySelector('[role="dialog"]')?.textContent).toContain('1 payment booked')
    })

    it('refreshes after a single interrupted upload that already booked a payment', async () => {
        api.upload.mockRejectedValueOnce(new Error('offline'))
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'payment row')
        await click('Import bank file')
        const input = document.querySelector<HTMLInputElement>('input[type="file"]')!
        Object.defineProperty(input, 'files', { value: [new File(['a'], 'a.xml')] })
        await act(async () => { input.dispatchEvent(new Event('change', { bubbles: true })) })
        api.transactions.mockResolvedValue(page([]))
        await click('Import')
        await waitForCondition(() => api.transactions.mock.calls.length > 1, 'refreshed payments')
        expect(api.imports).toHaveBeenCalledTimes(2)
        await waitForCondition(() => !container.textContent?.includes('Anna Muster'), 'settled payment removed')
    })

    it('keeps the queue available when the import history fails', async () => {
        api.imports.mockRejectedValue(new Error('offline'))
        const container = await mount()
        await waitForCondition(() => !!container.textContent?.includes('Could not load the import history.'), 'history error')
        expect(container.textContent).toContain('Anna Muster')
        expect(button('Assign')).toBeTruthy()
    })

    it('shows incomplete totals without offering assignment', async () => {
        api.transactions.mockResolvedValue(page([payment({ reason: 'batch_without_details' })]))
        const container = await mount()
        await waitForCondition(() => !!container.textContent?.includes('detailed notification'), 'request details')
        expect(button('Assign')).toBeUndefined()
    })

    it('allows a manager to resolve a possible duplicate explicitly', async () => {
        api.transactions.mockResolvedValue(page([payment({ reason: 'possible_duplicate' })]))
        const container = await mount()
        await waitForCondition(() => !!container.textContent?.includes('may already be recorded'), 'duplicate warning')
        expect(button('Assign')).toBeTruthy()
    })

    it('labels the currency and explains a credit taken back by the bank', async () => {
        api.transactions.mockResolvedValue(page([payment({ currency: 'EUR', status: 'reversed', reason: '' })]))
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'row')
        expect(container.querySelector('thead')?.textContent).not.toContain('CHF')
        expect(container.querySelector('tbody')?.textContent).toContain('EUR 100.00')
        expect(container.querySelector('tbody')?.textContent).toContain('Taken back by the bank')
        expect(container.querySelector('tbody .invoice-actions-cell')).toBeNull()
    })

    it('retains the completed uploads when access changes', async () => {
        let finish!: (result: BankImportResult) => void
        api.upload.mockReturnValueOnce(new Promise<BankImportResult>((resolve) => { finish = resolve }))
        await mount()
        await waitForCondition(() => !!button('Import bank file'), 'import action')
        await click('Import bank file')
        const input = document.querySelector<HTMLInputElement>('input[type="file"]')!
        Object.defineProperty(input, 'files', { value: [new File(['a'], 'a.xml'), new File(['b'], 'b.xml')] })
        await act(async () => { input.dispatchEvent(new Event('change', { bubbles: true })) })
        await act(async () => { button('Import')!.click(); button('Import')!.click() })
        access.canWriteSelectedCommunity = false
        await rerender()
        await act(async () => finish(imported()))
        await waitForCondition(() => !!button('Close'), 'results')
        expect(api.upload).toHaveBeenCalledTimes(1)
        const dialog = document.querySelector('[role="dialog"]')!
        expect(dialog.textContent).toContain('2 payments booked')
        expect(dialog.textContent).toContain('b.xml: Import stopped')
    })

    it('leaves a viewer without actions', async () => {
        access.canWriteSelectedCommunity = false
        const container = await mount()
        await waitForCondition(() => !!container.querySelector('tbody tr'), 'payment row')
        expect(button('Import bank file')).toBeUndefined()
        expect(button('Assign')).toBeUndefined()
        expect(container.querySelector('tbody .invoice-actions-cell')).toBeNull()
    })
})
