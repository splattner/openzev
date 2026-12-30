import { describe, it, expect, vi } from 'vitest'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import type { Invoice } from '../src/types/api'
import { InvoiceDetailPage } from '../src/pages/InvoiceDetailPage'
import { ToastProvider } from '../src/lib/toast'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'en', changeLanguage: vi.fn() } }),
}))

let access = 'manager'
vi.mock('../src/lib/auth', () => ({
    useAuth: () => ({
        user: {
            id: 7, username: 'manager@x.ch', role: 'user',
            memberships: [{ zev: 'z1', zev_name: 'Muster ZEV', zev_disabled: false, access, participants: [] }],
        },
    }),
}))

vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {}, isLoading: false }),
    toDayJsDateFormat: () => 'DD.MM.YYYY',
    formatShortDate: (v: string | null | undefined) => v ?? '',
}))

const fetchInvoice = vi.fn()
const getLocalPriceDetail = vi.fn()
vi.mock('../src/lib/api/invoices', () => ({
    fetchInvoice: (...args: unknown[]) => fetchInvoice(...args),
    fetchInvoicePdfBlob: vi.fn(),
    generateInvoicePdf: vi.fn(),
    getLocalPriceDetail: (...args: unknown[]) => getLocalPriceDetail(...args),
}))

const base: Invoice = {
    id: '1', invoice_number: 'R-2', zev: 'z1', zev_name: 'Muster ZEV', participant: 'p1', participant_name: 'Anna Consumer',
    period_start: '2026-01-01', period_end: '2026-01-31', status: 'draft', total_chf: '10.00', pdf_url: null,
    allowed_actions: ['approve', 'delete'],
}

async function renderDetail(invoice: Invoice, inspect?: (container: HTMLElement) => Promise<void>) {
    fetchInvoice.mockResolvedValue(invoice)
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    await act(async () => {
        root.render(createElement(MemoryRouter, { initialEntries: ['/billing/invoices/1'] },
            createElement(QueryClientProvider, { client: new QueryClient() },
                createElement(MantineProvider, null,
                    createElement(ToastProvider, null, createElement(Routes, null, createElement(Route, {
                        path: '/billing/invoices/:invoiceId', element: createElement(InvoiceDetailPage),
                    })))))))
    })
    for (let i = 0; i < 100 && !container.querySelector('.invoice-detail-meta'); i += 1) {
        await act(async () => { await new Promise((r) => setTimeout(r, 50)) })
    }
    if (inspect) await inspect(container)
    const meta = container.querySelector('.invoice-detail-meta') as HTMLElement
    const links = [...meta.querySelectorAll('a')].map((a) => [a.textContent, a.getAttribute('href')])
    act(() => root.unmount())
    container.remove()
    return { text: meta.textContent ?? '', links }
}

describe('InvoiceDetailPage replacement links', () => {
    it.each([false, true])('opens the verified day only for managers and discards the request on unmount (trade: %s)', async hasTrade => {
        getLocalPriceDetail.mockClear()
        const invoice: Invoice = { ...base, items: [{
            id: 'item', is_supply_demand: true, item_type: 'local_energy', tariff_category: 'energy',
            description: 'Solar', quantity_kwh: '3', unit: 'kWh', unit_price_chf: '0.20087', total_chf: '0.60', sort_order: 1,
        }] }
        getLocalPriceDetail.mockResolvedValueOnce(hasTrade ? [{
            item_id: 'item', direction: 'purchase', start: '2026-01-01T12:00:00+01:00', end: '2026-01-01T12:15:00+01:00',
            kwh: '1', feed_in: '0.08', grid: '0.276', weight: '0.25', local: '0.129', amount_chf: '0.129', estimated: false,
        }] : [])
        await renderDetail(invoice, async container => {
            expect(getLocalPriceDetail).not.toHaveBeenCalled()
            const disclosure = Array.from(container.querySelectorAll('details'))
                .find(element => element.querySelector('summary')?.textContent === 'supply.check')!
            await act(async () => {
                disclosure.open = true
                disclosure.dispatchEvent(new Event('toggle'))
            })
            expect(getLocalPriceDetail).toHaveBeenCalledWith('1', '2026-01-01', expect.any(AbortSignal))
            expect(disclosure.textContent).toContain('supply.average')
            expect(disclosure.textContent).not.toContain('supply.suitability')
            expect(disclosure.textContent).toContain('supply.howCalculated')
            expect(disclosure.textContent).toContain('supply.priceFormula')
            expect(disclosure.textContent).not.toContain('supply.priceExample')
            expect(container.textContent).toContain('supply.verified')
            if (hasTrade) {
                expect(disclosure.querySelector('thead')?.textContent).toContain('supply.demandWeight')
                expect(disclosure.querySelector('[data-label="supply.demandWeight"]')?.textContent).toBe('0.25')
            } else {
                expect(container.textContent).toContain('supply.empty')
            }
        })
        expect(getLocalPriceDetail.mock.calls[0][2].aborted).toBe(true)
        access = 'viewer'
        try {
            await renderDetail(invoice, async container => {
                expect(container.textContent).not.toContain('supply.check')
            })
            expect(getLocalPriceDetail).toHaveBeenCalledTimes(1)
        } finally {
            access = 'manager'
        }
    })

    it('links a new invoice to the cancelled ones it replaces', async () => {
        const { text, links } = await renderDetail({
            ...base, replaces: [{ id: 'a', invoice_number: 'R-1' }, { id: 'b', invoice_number: 'R-0' }], replaced_by: null,
        })
        expect(text).toContain('pages.invoiceDetail.replaces R-1, R-0')
        expect(links).toEqual([['R-1', '/billing/invoices/a'], ['R-0', '/billing/invoices/b']])
    })

    it('links a cancelled invoice to the one that replaced it', async () => {
        const { text, links } = await renderDetail({
            ...base, status: 'cancelled', replaces: [], replaced_by: { id: 'c', invoice_number: 'R-3' },
        })
        expect(text).toContain('pages.invoiceDetail.replacedBy R-3')
        expect(links).toEqual([['R-3', '/billing/invoices/c']])
    })

    it('shows neither when the invoice stands alone', async () => {
        const { text } = await renderDetail({ ...base, replaces: [], replaced_by: null })
        expect(text).not.toContain('pages.invoiceDetail.replace')
    })
})
