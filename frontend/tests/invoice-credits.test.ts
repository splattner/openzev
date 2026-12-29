import { describe, expect, it, vi } from 'vitest'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import type { Credit, Invoice } from '../src/types/api'
import { queryKeys } from '../src/lib/api/queryKeys'
import { creditableChf } from '../src/features/invoices/invoiceCredits'
import { InvoiceCreditsCard } from '../src/features/invoices/InvoiceCreditsCard'
import { InvoicePaymentsCard } from '../src/features/invoices/InvoicePaymentsCard'
import { ToastProvider } from '../src/lib/toast'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ isCurrentSession: () => true }) }))
vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (k: string, params?: { amount?: string }) =>
            k === 'pages.invoiceDetail.credits.reversalHint' ? `${k} ${params?.amount}` : k,
        i18n: { language: 'en', changeLanguage: vi.fn() },
    }),
}))

vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {}, isLoading: false }),
    formatShortDate: (v: string | null | undefined) => v ?? '',
    toDayJsDateFormat: () => 'DD.MM.YYYY',
}))

const correctInvoice = vi.fn()
const generateCreditPdf = vi.fn()
vi.mock('../src/lib/api/invoices', () => ({
    correctInvoice: (...args: unknown[]) => correctInvoice(...args),
    openCreditPdf: vi.fn(),
    generateCreditPdf: (...args: unknown[]) => generateCreditPdf(...args),
    recordPayment: vi.fn(),
    markInvoicePaid: vi.fn(),
    deletePayment: vi.fn(),
}))

const credit: Credit = {
    id: 'c1', credit_number: 'CN-00001', zev: 'z1', participant: 'p1', participant_name: 'Anna', kind: 'adjustment',
    source_invoice: 'i1', source_invoice_number: 'INV-1', reason: 'Overcharged', amount_chf: '10.00', rounding_chf: '0.00',
    vat_mode: 'not_registered', vat_rate: '0.0000', vat_chf: '0.00', embedded_vat_chf: null, remaining_chf: '10.00',
    refunded_chf: '0.00', refunded_on: null, refund_note: '', applications: [],
    status: 'open', pdf_url: 'http://x/pdf/', pdf_status: 'ready', created_by_name: 'Olga', created_at: '2026-03-02T08:00:00Z',
    allowed_actions: [],
}

const paid: Invoice = {
    id: 'i1', invoice_number: 'INV-1', zev: 'z1', zev_name: 'Community A', participant: 'p1', participant_name: 'Anna',
    period_start: '2026-02-01', period_end: '2026-02-28', status: 'paid', total_chf: '100.00',
    paid_chf: '100.00', outstanding_chf: '0.00', payments: [], credits: [],
    // As the server answers a manager: a paid invoice is open to correction.
    allowed_actions: ['correct', 'adjust'],
}

describe('creditableChf', () => {
    it('is what was received less what is credited', () => {
        expect(creditableChf(paid)).toBe(100)
        expect(creditableChf({ ...paid, credits: [credit] })).toBe(90)
        expect(creditableChf({ paid_chf: undefined, credits: undefined })).toBe(0)
    })

    it('deducts exact amounts before either sign of five-Rappen rounding', () => {
        const up = { ...credit, amount_chf: '12.35', rounding_chf: '0.02' }
        const down = { ...credit, amount_chf: '12.30', rounding_chf: '-0.02' }
        expect(creditableChf({ paid_chf: '108.10', credits: [up] })).toBe(95.77)
        expect(creditableChf({ paid_chf: '108.10', credits: [down] })).toBe(95.78)
        expect(creditableChf({ paid_chf: '24.66', credits: [up, down] })).toBe(0.01)
    })
})

async function render(node: ReturnType<typeof createElement>) {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    const client = new QueryClient()
    const rerender = (child: typeof node) => act(async () => {
        root.render(
            createElement(QueryClientProvider, { client },
                createElement(MantineProvider, null, createElement(ToastProvider, null, child))),
        )
    })
    await rerender(node)
    return { container, root, client, rerender }
}

const byText = (container: ParentNode, text: string) =>
    Array.from(container.querySelectorAll('button')).find((b) => b.textContent?.includes(text))

const setValue = (el: HTMLInputElement | HTMLTextAreaElement, value: string) => {
    const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype
    Object.getOwnPropertyDescriptor(proto, 'value')?.set?.call(el, value)
    el.dispatchEvent(new Event('input', { bubbles: true }))
}

describe('InvoiceCreditsCard', () => {
    it('renders a missing document again for those the server allows', async () => {
        const failed: Credit = { ...credit, pdf_url: null, pdf_status: 'failed', allowed_actions: ['generate_pdf'] }
        generateCreditPdf.mockResolvedValue(undefined)
        const { container, root, client } = await render(createElement(InvoiceCreditsCard, {
            invoice: { ...paid, credits: [failed, { ...failed, id: 'c2', allowed_actions: [] }], allowed_actions: [] },
        }))
        client.setQueryData(queryKeys.inbox.all, [])
        const buttons = Array.from(container.querySelectorAll('button')).filter(item => item.textContent === 'pages.invoiceDetail.credits.generatePdf')
        expect(buttons).toHaveLength(1)
        await act(async () => buttons[0].click())
        expect(generateCreditPdf).toHaveBeenCalledExactlyOnceWith('c1')
        expect(client.getQueryState(queryKeys.inbox.all)?.isInvalidated).toBe(true)
        act(() => root.unmount())
    })

    it.each([
        ['none', 'pages.invoices.pdfMissing'],
        ['pending', 'pages.invoiceDetail.credits.pdfPending'],
        ['failed', 'pages.invoiceDetail.credits.pdfFailed'],
    ] as const)('says why a document with status %s is not there', async (pdf_status, text) => {
        const { container, root } = await render(createElement(InvoiceCreditsCard, {
            invoice: { ...paid, credits: [{ ...credit, pdf_url: null, pdf_status }], allowed_actions: [] },
        }))
        expect(container.querySelector('.actions-cell .muted')?.textContent).toBe(text)
        act(() => root.unmount())
    })

    it('lists the credit notes with their PDF action', async () => {
        const { container, root } = await render(createElement(InvoiceCreditsCard, {
            invoice: { ...paid, credits: [credit], allowed_actions: [] },
        }))
        expect(container.textContent).toContain('CN-00001')
        expect(container.textContent).toContain('Overcharged')
        expect(container.querySelector('button[aria-label="pages.invoiceDetail.credits.openPdf"]')).toBeTruthy()
        expect(byText(container, 'pages.invoiceDetail.credits.correct')).toBeUndefined()
        act(() => root.unmount())
        container.remove()
    })

    it('stays hidden when there is nothing to show or do', async () => {
        const { container, root } = await render(createElement(InvoiceCreditsCard, {
            invoice: { ...paid, status: 'draft', paid_chf: '0.00', allowed_actions: ['approve', 'delete'] },
        }))
        expect(container.querySelector('section')).toBeNull()
        act(() => root.unmount())
        container.remove()
    })

    it('offers Correct only when the server allows it, and a refund per credit the same way', async () => {
        const shown = await render(createElement(InvoiceCreditsCard, {
            invoice: { ...paid, credits: [{ ...credit, allowed_actions: ['refund'] }] },
        }))
        expect(byText(shown.container, 'pages.invoiceDetail.credits.correct')).toBeTruthy()
        expect(shown.container.querySelector('button[aria-label="pages.invoiceDetail.credits.refund"]')?.textContent).toBe('pages.invoiceDetail.credits.refundTitle')
        act(() => shown.root.unmount())
        shown.container.remove()

        // Fully credited, or a viewer: the server leaves both out.
        const hidden = await render(createElement(InvoiceCreditsCard, {
            invoice: { ...paid, credits: [credit], allowed_actions: [] },
        }))
        expect(byText(hidden.container, 'pages.invoiceDetail.credits.correct')).toBeUndefined()
        expect(hidden.container.querySelector('button[aria-label="pages.invoiceDetail.credits.refund"]')).toBeNull()
        act(() => hidden.root.unmount())
        hidden.container.remove()
    })

    it('keeps the reviewed credit count on retry across refetches and refreshes after a conflict', async () => {
        correctInvoice.mockReset().mockRejectedValueOnce(new Error('lost response')).mockRejectedValueOnce({
            isAxiosError: true, response: { status: 409, data: { code: 'invoice_credits_changed', detail: 'Check notes' } },
        })
        const up = { ...credit, amount_chf: '12.35', rounding_chf: '0.02' }
        const initial = { ...paid, paid_chf: '108.10', credits: [up] }
        const card = (invoice: Invoice) => createElement(InvoiceCreditsCard, { invoice })
        const { container, root, client, rerender } = await render(card(initial))
        const detail = queryKeys.invoices.detail(initial.id)
        client.setQueryData(detail, initial)
        await act(async () => { byText(container, 'pages.invoiceDetail.credits.correct')!.click() })
        const form = document.querySelector<HTMLFormElement>('.form-modal form')!
        expect(form.textContent).toContain('pages.invoiceDetail.credits.reversalHint CHF 95.77')
        await act(async () => { form.querySelector<HTMLInputElement>('input[value="adjustment"]')!.click() })
        const amount = form.querySelector<HTMLInputElement>('input[inputmode="decimal"]')!
        await act(async () => {
            setValue(form.querySelector('textarea')!, 'Price')
            setValue(amount, '95.77')
        })
        expect(form.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled).toBe(false)
        await act(async () => { setValue(amount, '0.29') })
        onlineManager.setOnline(false)
        try {
            await act(async () => { form.requestSubmit(); form.requestSubmit() })
            expect(form.querySelector('[role="alert"]')?.textContent).toContain('correctionUnconfirmed')
            expect(amount.value).toBe('0.29')
            expect(correctInvoice).toHaveBeenCalledTimes(1)
        } finally {
            await act(async () => { onlineManager.setOnline(true); await client.resumePausedMutations() })
        }
        expect(correctInvoice).toHaveBeenCalledTimes(1)
        await rerender(card({ ...initial, credits: [{ ...up }] }))
        await act(async () => { form.requestSubmit() })
        expect(correctInvoice).toHaveBeenCalledTimes(2)
        for (const [, body] of correctInvoice.mock.calls) {
            expect(body).toEqual({ kind: 'adjustment', amount_chf: '0.29', reason: 'Price', expected_credit_count: 1 })
        }
        expect(client.getQueryState(detail)?.isInvalidated).toBe(true)
        expect(document.contains(form)).toBe(false)
        act(() => root.unmount())
        container.remove()
    })

    it('explains a changed cap and keeps the lost-response warning when the correction action disappears', async () => {
        correctInvoice.mockReset().mockRejectedValueOnce({
            isAxiosError: true, response: { status: 409, data: { code: 'other_conflict', detail: 'Check settings' } },
        }).mockRejectedValueOnce(new Error('lost response'))
        const card = (invoice: Invoice) => createElement(InvoiceCreditsCard, { invoice })
        const { container, root, rerender } = await render(card(paid))
        await act(async () => { byText(container, 'pages.invoiceDetail.credits.correct')!.click() })
        const form = document.querySelector<HTMLFormElement>('.form-modal form')!
        await act(async () => { form.querySelector<HTMLInputElement>('input[value="adjustment"]')!.click() })
        await act(async () => {
            setValue(form.querySelector('textarea')!, 'Price')
            setValue(form.querySelector<HTMLInputElement>('input[inputmode="decimal"]')!, '95')
        })
        await act(async () => { form.requestSubmit() })
        expect(document.contains(form)).toBe(true)
        expect(form.querySelector('textarea')!.value).toBe('Price')
        await act(async () => { form.requestSubmit() })
        await rerender(card({ ...paid, credits: [credit] }))
        expect(form.querySelector('[role="alert"]')?.textContent).toContain('invoiceCreditsChanged')
        expect(form.textContent).not.toContain('amountTooHigh')
        expect(form.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled).toBe(true)
        await act(async () => { form.requestSubmit() })
        expect(correctInvoice).toHaveBeenCalledTimes(2)
        await rerender(card({ ...paid, credits: [credit], allowed_actions: [] }))
        expect(document.contains(form)).toBe(false)
        expect(container.querySelector('.toast-stack')?.textContent).toContain('correctionUnconfirmed')
        act(() => root.unmount())
        container.remove()
    })

    it('issues a partial credit through the dialog, with a reason and a capped amount', async () => {
        const booking = Promise.withResolvers<{ invoice: Invoice; credit: Credit }>()
        correctInvoice.mockReset().mockReturnValue(booking.promise)
        const { container, root, client } = await render(createElement(InvoiceCreditsCard, { invoice: paid }))
        await act(async () => { byText(container, 'pages.invoiceDetail.credits.correct')?.click() })
        const form = document.querySelector('form') as HTMLFormElement
        expect(form).toBeTruthy()
        // A reversal is the default and needs only a reason.
        expect(form.querySelector('button[type="submit"]')?.textContent).toBe('pages.invoiceDetail.credits.reversal')
        expect(form.querySelector('input[inputmode="decimal"]')).toBeNull()
        const radios = Array.from(form.querySelectorAll('input[type="radio"]')) as HTMLInputElement[]
        await act(async () => { radios[1].click() })
        expect(form.querySelector('button[type="submit"]')?.textContent).toBe('pages.invoiceDetail.credits.submit')
        const amount = form.querySelector('input[inputmode="decimal"]') as HTMLInputElement
        expect((form.querySelector('button[type="submit"]') as HTMLButtonElement).disabled).toBe(true)
        await act(async () => {
            setValue(amount, '99.999')
            setValue(form.querySelector('textarea') as HTMLTextAreaElement, ' Overcharged ')
        })
        expect(amount.getAttribute('aria-invalid')).toBe('true')
        expect(form.textContent).toContain('common.amountPrecision')
        await act(async () => { form.requestSubmit() })
        await act(async () => { setValue(amount, '100.01') })
        await act(async () => { form.requestSubmit() })
        expect(correctInvoice).not.toHaveBeenCalled()
        await act(async () => { setValue(amount, '10,0') })
        await act(async () => { form.requestSubmit() })
        expect(correctInvoice).toHaveBeenCalledExactlyOnceWith('i1', {
            kind: 'adjustment', reason: 'Overcharged', amount_chf: '10.00', expected_credit_count: 0,
        })
        await waitForCondition(() => amount.disabled, 'the pending correction to lock the amount')
        expect(form.querySelector('textarea')!.disabled).toBe(true)
        const detail = queryKeys.invoices.detail(paid.id)
        const newer = { ...paid, total_chf: '110.00', paid_chf: '110.00', credits: [credit] }
        client.setQueryData(detail, newer)
        await act(async () => { booking.resolve({ invoice: { ...paid, credits: [credit] }, credit }) })
        expect(client.getQueryData(detail)).toEqual(newer)
        expect(client.getQueryState(detail)?.isInvalidated).toBe(true)
        act(() => root.unmount())
        container.remove()
    })
})

describe('InvoicePaymentsCard with credits', () => {
    const payment = {
        id: 'pay1', invoice: 'i1', amount_chf: '100.00', paid_on: '2026-03-01', note: '',
        source: 'manual' as const, created_by_name: 'Olga', created_at: '2026-03-01T08:00:00Z',
    }

    it('offers removing a payment only while no credit note exists', async () => {
        const open = await render(createElement(InvoicePaymentsCard, {
            invoice: { ...paid, payments: [payment] }, canManage: true, onChanged: vi.fn(),
        }))
        expect(open.container.querySelector('button[aria-label="pages.invoiceDetail.payments.remove"]')).toBeTruthy()
        act(() => open.root.unmount())
        open.container.remove()

        const credited = await render(createElement(InvoicePaymentsCard, {
            invoice: { ...paid, payments: [payment], credits: [credit] }, canManage: true, onChanged: vi.fn(),
        }))
        expect(credited.container.querySelector('button[aria-label="pages.invoiceDetail.payments.remove"]')).toBeNull()
        act(() => credited.root.unmount())
        credited.container.remove()
    })
})
