import { describe, it, expect, vi, beforeEach } from 'vitest'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

/**
 * Render the public QR page without a session to catch payload mismatches and verify that the
 * page uses the invoice language.
 */

const fixedT = vi.fn((key: string) => key)
const getFixedT = vi.fn(() => fixedT)
const changeLanguage = vi.fn()
const loadLanguages = vi.fn(() => Promise.resolve())

vi.mock('react-i18next', () => ({
    useTranslation: (_ns?: unknown, options?: { lng?: string }) => ({
        t: options?.lng ? (key: string) => `${options.lng}:${key}` : (key: string) => `browser:${key}`,
        i18n: { language: 'en', getFixedT, changeLanguage, loadLanguages },
    }),
}))

const mockParams = vi.fn(() => ({ prefix: 'abc123' }))
const mockSearch = vi.fn(() => [new URLSearchParams('s=sekret')])

vi.mock('react-router-dom', () => ({
    useParams: () => mockParams(),
    useSearchParams: () => mockSearch(),
}))

const fetchPublicInvoice = vi.fn()
const fetchPublicInvoiceCharts = vi.fn()
const fetchPrivacyNotice = vi.fn()

vi.mock('../src/lib/api/public', () => ({
    fetchPrivacyNotice: () => fetchPrivacyNotice(),
    fetchPublicInvoice: (...args: unknown[]) => fetchPublicInvoice(...args),
    fetchPublicInvoiceCharts: (...args: unknown[]) => fetchPublicInvoiceCharts(...args),
    publicInvoicePdfUrl: () => '/pdf',
    requestMagicLink: vi.fn(() => Promise.resolve()),
}))

import { PublicInvoicePage } from '../src/pages/PublicInvoicePage'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const invoice = (overrides = {}) => ({
    invoice_number: 'R-2026-001',
    zev_name: 'ZEV Musterweg',
    participant_name: 'Anna Muster',
    language: 'fr',
    period_start: '2026-01-01',
    period_end: '2026-01-31',
    status: 'sent',
    is_paid: false,
    total_chf: '238.87',
    currency: 'CHF',
    energy_summary: null,
    items: [
        { category: 'energy', description: 'Solarstrom ZEV', quantity: '320.5', unit: 'kWh', total_chf: '72.11' },
    ],
    has_pdf: true,
    ...overrides,
})

/**
 * Render and let every settled query reach the DOM.
 *
 * One `act` flushes a single round of microtasks, which is not enough: the
 * invoice query resolves, then the charts query it enables resolves after it.
 * Without draining, assertions land on whichever frame the scheduler happened
 * to stop at — and pass or fail by test order rather than by behaviour.
 */
async function renderPage() {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const root = createRoot(container)
    await act(async () => {
        root.render(
            createElement(QueryClientProvider, { client }, createElement(PublicInvoicePage)),
        )
    })
    for (let i = 0; i < 5; i += 1) {
        await act(async () => {
            await new Promise((resolve) => setTimeout(resolve, 0))
        })
    }
    return {
        container,
        unmount: () => {
            act(() => root.unmount())
            container.remove()
        },
    }
}

beforeEach(() => {
    vi.clearAllMocks()
    fixedT.mockImplementation((key: string) => key)
    getFixedT.mockReturnValue(fixedT)
    fetchPublicInvoice.mockResolvedValue(invoice())
    fetchPrivacyNotice.mockResolvedValue({ en: 'English notice', de: '', fr: 'Avis en français', it: '' })
    fetchPublicInvoiceCharts.mockResolvedValue({ title: '', intro: '', charts: [] })
})

describe('PublicInvoicePage language', () => {
    it('shows the document translation and marks the fallback text with its own language', async () => {
        const french = await renderPage()
        expect(french.container.querySelector('.privacy-notice p[lang="fr"]')?.textContent).toBe('Avis en français')
        french.unmount()
        fetchPublicInvoice.mockResolvedValue(invoice({ language: 'it' }))
        const fallback = await renderPage()
        expect(fallback.container.querySelector('.privacy-notice p[lang="en"]')?.textContent).toBe('English notice')
        fallback.unmount()
    })

    it('keeps the invoice readable if the operator notice fails', async () => {
        fetchPrivacyNotice.mockRejectedValue(new Error('offline'))
        const { container, unmount } = await renderPage()
        expect(container.textContent).toContain('ZEV Musterweg')
        expect(container.textContent).toContain('fr:privacyNotice.loadError')
        expect(container.querySelector('.privacy-notice button')?.textContent).toBe('fr:common.retry')
        unmount()
    })

    it('renders in the language the invoice was issued in', async () => {
        const { unmount } = await renderPage()

        expect(loadLanguages).toHaveBeenCalledWith('fr')
        expect(getFixedT).toHaveBeenCalledWith('fr')
        unmount()
    })

    it('never switches the app language', async () => {
        // `changeLanguage` persists to localStorage and re-renders every
        // mounted tree, so it would leave this visitor's whole app in the
        // ZEV's language long after they closed the invoice.
        const { unmount } = await renderPage()

        expect(changeLanguage).not.toHaveBeenCalled()
        unmount()
    })

    it('shows the period dates of the invoice in its language, whatever the viewer\'s zone', async () => {
        // West of UTC, a date-only bound read in the local zone would show as 30 June.
        const savedTz = process.env.TZ
        process.env.TZ = 'America/New_York'
        fetchPublicInvoice.mockResolvedValue(invoice({ period_start: '2026-07-01', period_end: '2026-07-31' }))
        try {
            const { container, unmount } = await renderPage()

            expect(container.textContent).toContain('1 juil. 2026')
            expect(container.textContent).not.toContain('juin')
            unmount()
        } finally {
            process.env.TZ = savedTz
        }
    })

    it('marks up the page with the document language, not the document root', async () => {
        const { container, unmount } = await renderPage()

        expect(container.querySelector('.public-invoice-page')?.getAttribute('lang')).toBe('fr-CH')
        expect(document.documentElement.lang).not.toBe('fr-CH')
        unmount()
    })

    it('falls back to the browser translation before the invoice has loaded', async () => {
        // Until the payload names a language there is nothing better to use.
        fetchPublicInvoice.mockReturnValue(new Promise(() => {}))

        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('browser:pages.publicInvoice.loading')
        expect(getFixedT).not.toHaveBeenCalled()
        unmount()
    })
})

describe('PublicInvoicePage rendering', () => {
    it('shows the PDF link when has_pdf is true', async () => {
        const { container, unmount } = await renderPage()

        expect(container.querySelector('a[href="/pdf"]')?.textContent).toBe('pages.publicInvoice.downloadPdf')
        unmount()
    })

    it('keeps the invoice visible without a download when has_pdf is false', async () => {
        fetchPublicInvoice.mockResolvedValue(invoice({ has_pdf: false }))
        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('ZEV Musterweg')
        expect(container.querySelector('a[href="/pdf"]')).toBeNull()
        unmount()
    })

    it('renders the invoice without charts', async () => {
        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('ZEV Musterweg')
        expect(container.textContent).toContain('Solarstrom ZEV')
        unmount()
    })

    it('survives a charts payload with no charts key', async () => {
        // The shape that white-screened in production: a cached payload from
        // before the response was restructured.
        fetchPublicInvoiceCharts.mockResolvedValue({} as never)

        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('ZEV Musterweg')
        unmount()
    })

    it('survives a failing charts request', async () => {
        fetchPublicInvoiceCharts.mockRejectedValue(new Error('boom'))

        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('ZEV Musterweg')
        unmount()
    })

    it('renders an invoice with no line items', async () => {
        fetchPublicInvoice.mockResolvedValue(invoice({ items: [] }))

        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('ZEV Musterweg')
        unmount()
    })

    it('shows the invalid-link card when the request 404s', async () => {
        fetchPublicInvoice.mockRejectedValue(new Error('404'))

        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('invalidTitle')
        expect(container.textContent).toContain('English notice')
        unmount()
    })
})
