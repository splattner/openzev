import { describe, it, expect, vi, beforeEach } from 'vitest'
import { waitForCondition } from './helpers/waitForCondition'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'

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
vi.mock('../src/components/LinkEntry', () => ({ useLinkCredential: () => 'sekret' }))

vi.mock('react-router-dom', () => ({
    useParams: () => mockParams(),
}))

const fetchPublicInvoice = vi.fn()
const fetchPublicInvoiceCharts = vi.fn()
const fetchPublicInvoicePdf = vi.fn()
const requestMagicLink = vi.hoisted(() => vi.fn().mockResolvedValue(undefined))
const save = vi.hoisted(() => vi.fn())
vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: save }))
const fetchPrivacyNotice = vi.fn()

vi.mock('../src/lib/api/public', () => ({
    fetchPrivacyNotice: () => fetchPrivacyNotice(),
    fetchPublicInvoice: (...args: unknown[]) => fetchPublicInvoice(...args),
    fetchPublicInvoiceCharts: (...args: unknown[]) => fetchPublicInvoiceCharts(...args),
    fetchPublicInvoicePdf: (...args: unknown[]) => fetchPublicInvoicePdf(...args),
    requestMagicLink,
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
        client,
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
    it('keeps the invoice visible without a download when has_pdf is false', async () => {
        fetchPublicInvoice.mockResolvedValue(invoice({ has_pdf: false }))
        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('ZEV Musterweg')
        expect(container.querySelector('footer button')).toBeNull()
        unmount()
    })

    it('keeps the credential out of query keys and the PDF action', async () => {
        const { container, client, unmount } = await renderPage()
        expect(fetchPublicInvoiceCharts).toHaveBeenCalledWith('abc123', 'sekret')
        expect(JSON.stringify(client.getQueryCache().getAll().map(query => query.queryKey))).not.toContain('sekret')
        expect(container.innerHTML).not.toContain('sekret')
        expect(container.querySelector('footer button')?.textContent).toBe('pages.publicInvoice.downloadPdf')
        unmount()
    })

    it('sanitizes the PDF filename and discards a download after leaving the visit', async () => {
        fetchPublicInvoice.mockResolvedValue(invoice({ invoice_number: 'INV"\\old\r\n' }))
        const blob = new Blob(['%PDF'])
        const late = Promise.withResolvers<Blob>()
        fetchPublicInvoicePdf.mockResolvedValueOnce(blob).mockReturnValueOnce(late.promise)
        const { container, unmount } = await renderPage()
        const button = container.querySelector<HTMLButtonElement>('footer button')!
        await act(async () => button.click())
        expect(save).toHaveBeenCalledWith(blob, 'INV"_old.pdf')
        await act(async () => { await new Promise(resolve => setTimeout(resolve, 0)) })
        await act(async () => button.click())
        expect(fetchPublicInvoicePdf).toHaveBeenCalledTimes(2)
        unmount()
        await act(async () => late.resolve(blob))
        expect(save).toHaveBeenCalledTimes(1)
    })

    it('keeps the retry action after a throttled request and confirms only a successful retry', async () => {
        requestMagicLink.mockRejectedValueOnce({ isAxiosError: true, response: { status: 429 } })
        const { container, unmount } = await renderPage()
        const button = container.querySelector<HTMLButtonElement>('.public-invoice-more button')!
        await act(async () => button.click())
        await waitForCondition(() => !!container.querySelector('[role=alert]'), 'rate limit')
        expect(container.textContent).toContain('apiErrors.throttled')
        expect(container.textContent).not.toContain('pages.publicInvoice.linkSent')
        await act(async () => button.click())
        await waitForCondition(() => !!container.textContent?.includes('pages.publicInvoice.linkSent'), 'sent')
        expect(requestMagicLink).toHaveBeenCalledTimes(2)
        unmount()
    })

    it.each([true, false])('sends a queued email request only for an active visit (active %s)', async active => {
        const { container, client, unmount } = await renderPage()
        onlineManager.setOnline(false)
        try {
            await act(async () => container.querySelector<HTMLButtonElement>('.public-invoice-more button')!.click())
            expect(client.isMutating()).toBe(1)
            if (!active) unmount()
            await act(async () => {
                onlineManager.setOnline(true)
                await client.resumePausedMutations()
            })
            expect(requestMagicLink).toHaveBeenCalledTimes(active ? 1 : 0)
        } finally {
            onlineManager.setOnline(true)
            if (container.isConnected) unmount()
            client.clear()
        }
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

    it('loads the invoice and clears the error after a successful manual retry', async () => {
        fetchPublicInvoice.mockRejectedValueOnce(new Error('offline'))
        const { container, unmount } = await renderPage()
        expect(container.textContent).toContain('pages.publicInvoice.loadFailed')
        expect(container.textContent).not.toContain('invalidTitle')
        await act(async () => { container.querySelector<HTMLButtonElement>('[role=alert] button')!.click() })
        await waitForCondition(() => !!container.querySelector('.public-invoice-sheet'), 'invoice after retry')
        expect(container.textContent).toContain('ZEV Musterweg')
        expect(container.querySelector('[role=alert]')).toBeNull()
        unmount()
    })

    it.each(['initial', 'refresh'])('returns focus to Retry when the %s error persists', async (stage) => {
        const error = { isAxiosError: true, response: { status: 429, data: {
            code: 'throttled', detail: 'Wait', params: { wait_seconds: 15 },
        } } }
        if (stage === 'initial') fetchPublicInvoice.mockRejectedValueOnce(error)
        const { client, container, unmount } = await renderPage()
        if (stage === 'refresh') {
            fetchPublicInvoice.mockRejectedValueOnce(error)
            await act(async () => { await client.refetchQueries({ queryKey: ['public-invoice'] }) })
        }
        await waitForCondition(() => !!container.textContent?.includes('apiErrors.throttledWithWait'), 'retry delay')
        const retry = () => container.querySelector<HTMLButtonElement>('.notice--retry button')!
        const attempt = Promise.withResolvers<never>()
        fetchPublicInvoice.mockReturnValueOnce(attempt.promise)
        retry().focus()
        await act(async () => { retry().click() })
        await waitForCondition(() => !retry() || retry().disabled, 'pending retry')
        await act(async () => { attempt.reject({ ...error }) })
        await waitForCondition(() => !!retry() && !retry().disabled, 'retry available')
        expect(document.activeElement).toBe(retry())
        unmount()
    })

    it('explains a paused initial load and resumes when online', async () => {
        onlineManager.setOnline(false)
        try {
            const { container, unmount } = await renderPage()
            expect(container.textContent).toContain('pages.publicInvoice.offline')
            expect(fetchPublicInvoice).not.toHaveBeenCalled()
            await act(async () => { onlineManager.setOnline(true) })
            await waitForCondition(() => !!container.querySelector('.public-invoice-sheet'), 'invoice on reconnect')
            unmount()
        } finally {
            onlineManager.setOnline(true)
        }
    })

    it.each(['detail first', 'charts first', 'late success'])('honours a chart 404 during refresh (%s)', async (order) => {
        const { client, container, unmount } = await renderPage()
        const detail = Promise.withResolvers<ReturnType<typeof invoice>>()
        const charts = Promise.withResolvers<never>()
        const outage = { isAxiosError: true, response: { status: 503 } }
        fetchPublicInvoice.mockReturnValueOnce(detail.promise)
        fetchPublicInvoiceCharts.mockReturnValueOnce(charts.promise)
        const refresh = client.refetchQueries({ queryKey: ['public-invoice'] })
        const figures = client.refetchQueries({ queryKey: ['public-invoice-charts'] })
        if (order === 'detail first') {
            await act(async () => { detail.reject(outage); await refresh })
            await waitForCondition(() => !!container.querySelector('.warning-banner'), 'stale invoice warning')
        }
        await act(async () => {
            charts.reject({ isAxiosError: true, response: { status: 404 } })
            await figures
        })
        await waitForCondition(() => !!container.textContent?.includes('invalidTitle'), 'revoked link')
        await act(async () => {
            if (order === 'late success') detail.resolve(invoice())
            if (order === 'charts first') detail.reject(outage)
            await refresh
            fetchPublicInvoice.mockRejectedValueOnce(outage)
            await client.refetchQueries({ queryKey: ['public-invoice'] })
        })
        expect(client.getQueryCache().find({ queryKey: ['public-invoice', 'abc123'], exact: false })?.state.data).toBeNull()
        expect(container.textContent).toContain('invalidTitle')
        expect(container.querySelector('.public-invoice-sheet, button, a[href="/pdf"]')).toBeNull()
        unmount()
    })

    it('retains a loaded invoice on a failed refresh but hides it after revocation', async () => {
        const { client, container, unmount } = await renderPage()
        const refresh = async (status: number) => {
            fetchPublicInvoice.mockRejectedValueOnce({ isAxiosError: true, response: { status } })
            await act(async () => {
                await client.refetchQueries({ queryKey: ['public-invoice'] })
                await new Promise(resolve => setTimeout(resolve, 0))
            })
        }
        await refresh(503)
        expect(container.textContent).toContain('ZEV Musterweg')
        expect(container.textContent).toContain('common.refreshError')
        expect(container.querySelector('.warning-banner button')?.textContent).toBe('fr:common.retry')
        await refresh(404)
        expect(container.textContent).not.toContain('ZEV Musterweg')
        expect(container.textContent).toContain('browser:pages.publicInvoice.invalidTitle')
        // A later background refresh must not bring the revoked invoice back.
        await refresh(503)
        expect(container.textContent).not.toContain('ZEV Musterweg')
        expect(container.textContent).toContain('browser:pages.publicInvoice.invalidTitle')
        expect(container.querySelector('button')).toBeNull()
        unmount()
    })

    it('shows the invalid-link card when the request 404s', async () => {
        fetchPublicInvoice.mockRejectedValue({ isAxiosError: true, response: { status: 404 } })

        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('invalidTitle')
        expect(container.querySelector('button')).toBeNull()
        expect(container.textContent).toContain('English notice')
        unmount()
    })
})
