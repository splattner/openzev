import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { waitForCondition } from './helpers/waitForCondition'
import { createElement, act } from 'react'
import { createRoot } from 'react-dom/client'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { PublicInvoice } from '../src/types/api'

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

// Exercise the real invoice readers. Mocking their errors hid the loss of
// HTTP status codes when those requests switched from Axios to Fetch.
const detailRequest = vi.fn()
const chartsRequest = vi.fn()
const pdfRequest = vi.fn()
const throttled = () => Response.json({
    code: 'throttled', detail: 'Wait', params: { wait_seconds: 15 },
}, { status: 429 })
const requestMagicLink = vi.hoisted(() => vi.fn().mockResolvedValue(undefined))
const save = vi.hoisted(() => vi.fn())
vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: save }))
const fetchPrivacyNotice = vi.fn()

vi.mock('../src/lib/api/public', async importOriginal => ({
    ...await importOriginal<typeof import('../src/lib/api/public')>(),
    fetchPrivacyNotice: () => fetchPrivacyNotice(),
    requestMagicLink,
}))

import { PublicInvoicePage } from '../src/pages/PublicInvoicePage'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const invoice = (overrides: Partial<PublicInvoice> = {}): PublicInvoice => ({
    invoice_number: 'R-2026-001',
    zev_name: 'ZEV Musterweg',
    participant_name: 'Anna Muster',
    language: 'fr',
    period_start: '2026-01-01',
    period_end: '2026-01-31',
    status: 'sent',
    is_paid: false,
    due_date: null,
    total_chf: '238.87',
    credit_applied_chf: '0.00',
    amount_due_chf: overrides.total_chf ?? '238.87',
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
    vi.stubGlobal('fetch', (url: string, options: RequestInit) => {
        if (url.endsWith('/charts/')) return chartsRequest(url, options)
        if (url.endsWith('/pdf/')) return pdfRequest(url, options)
        return detailRequest(url, options)
    })
    detailRequest.mockImplementation(async () => Response.json(invoice()))
    fetchPrivacyNotice.mockResolvedValue({ en: 'English notice', de: '', fr: 'Avis en français', it: '' })
    chartsRequest.mockImplementation(async () => Response.json({ title: '', intro: '', charts: [] }))
})

afterEach(() => vi.unstubAllGlobals())

describe('PublicInvoicePage language', () => {
    it('shows the document translation and marks the fallback text with its own language', async () => {
        const french = await renderPage()
        expect(french.container.querySelector('.privacy-notice p[lang="fr"]')?.textContent).toBe('Avis en français')
        french.unmount()
        detailRequest.mockResolvedValueOnce(Response.json(invoice({ language: 'it' })))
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
        detailRequest.mockResolvedValueOnce(Response.json(invoice({ period_start: '2026-07-01', period_end: '2026-07-31' })))
        try {
            const { container, unmount } = await renderPage()

            expect(container.textContent).toContain('1 juil. 2026')
            expect(container.textContent).not.toContain('juin')
            unmount()
        } finally {
            process.env.TZ = savedTz
        }
    })

    it('omits the currency when the total is unavailable and retains a real zero line', async () => {
        const item = invoice().items[0]
        detailRequest.mockResolvedValueOnce(Response.json(invoice({
            language: 'de', total_chf: ' ',
            items: [{ ...item, total_chf: 'bad' }, { ...item, total_chf: '0' }, { ...item, total_chf: '-7.354' }],
        })))
        const { container, unmount } = await renderPage()
        expect(container.querySelector('.public-invoice-amount')?.textContent).toBe('—')
        expect(container.querySelector('.public-invoice-currency')).toBeNull()
        expect([...container.querySelectorAll('tbody td:last-child')].map(cell => cell.textContent)).toEqual(['—', '0.00', '−7.35'])
        unmount()
    })

    it('marks up the page with the document language, not the document root', async () => {
        const { container, unmount } = await renderPage()

        expect(container.querySelector('.public-invoice-page')?.getAttribute('lang')).toBe('fr-CH')
        expect(document.documentElement.lang).not.toBe('fr-CH')
        unmount()
    })

    it('falls back to the browser translation before the invoice has loaded', async () => {
        // Until the payload names a language there is nothing better to use.
        detailRequest.mockReturnValue(new Promise(() => {}))

        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('browser:pages.publicInvoice.loading')
        expect(getFixedT).not.toHaveBeenCalled()
        unmount()
    })
})

describe('PublicInvoicePage rendering', () => {
    it('keeps a zero share with its sign and leaves the invoice description as written', async () => {
        detailRequest.mockResolvedValueOnce(Response.json(invoice({
            energy_summary: { local_kwh: '0.00', grid_kwh: '320.50', total_kwh: '320.50', local_share_pct: '0' },
            items: [{ ...invoice().items[0], description: 'Grid 50% - A' }],
        })))
        const { container, unmount } = await renderPage()
        expect(container.querySelector('.public-invoice-kpi:last-child .kpi-value')?.textContent).toBe('0\u00a0%')
        expect(container.textContent).toContain('Grid 50% - A')
        unmount()
    })

    const credited = { credit_applied_chf: '12.33', amount_due_chf: '67.65' }
    const payout = { total_chf: '-8.00', amount_due_chf: '-8.00' }
    it.each([
        [{ credit_applied_chf: '80.00', amount_due_chf: '0.00', due_date: '2001-01-01' }, 'pages.publicInvoice.nothingDue', '0.00', undefined],
        [credited, 'invoice.payment.due', '67.65', 'pages.publicInvoice.billedAfterCredit'],
        [{ ...credited, due_date: '2001-01-01' }, 'invoice.payment.overdue', '67.65', 'pages.publicInvoice.billedAfterCredit'],
        [{ ...credited, status: 'paid', is_paid: true }, 'invoice.payment.paid', '67.65', undefined],
        [{ ...credited, status: 'cancelled' }, 'invoice.status.cancelled', '0.00', undefined],
        [{ total_chf: '0.00', amount_due_chf: '0.00' }, 'pages.publicInvoice.nothingDue', '0.00', undefined],
        [payout, 'pages.publicInvoice.payout', '8.00', undefined],
        [{ ...payout, status: 'paid', is_paid: true }, 'pages.publicInvoice.paidOut', '8.00', undefined],
        [{}, 'invoice.payment.due', '80.00', 'pages.publicInvoice.billedAmount'],
    ] as const)('pairs the recipient label with the issued amount for %j', async (fields, label, amount, caption) => {
        detailRequest.mockResolvedValueOnce(Response.json(invoice({ language: 'de', total_chf: '80.00', ...fields })))
        const { container, unmount } = await renderPage()
        expect(container.querySelector('.public-invoice-status')?.textContent).toBe(label)
        expect(container.querySelector('.public-invoice-amount')?.textContent).toBe(`CHF${amount}`)
        expect(container.querySelector('.public-invoice-total > .muted')?.textContent).toBe(caption)
        if (label === 'invoice.payment.overdue') expect(container.querySelector('.public-invoice-credit')?.textContent).toContain('80.00')
        unmount()
    })

    it('keeps the invoice visible without a download when has_pdf is false', async () => {
        detailRequest.mockResolvedValueOnce(Response.json(invoice({ has_pdf: false })))
        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('ZEV Musterweg')
        expect(container.querySelector('footer button')).toBeNull()
        unmount()
    })

    it('keeps the credential out of query keys and the PDF action', async () => {
        const { container, client, unmount } = await renderPage()
        expect(chartsRequest).toHaveBeenCalledWith(expect.stringContaining('/abc123/charts/'),
            expect.objectContaining({ headers: { Authorization: 'Bearer sekret' } }))
        expect(JSON.stringify(client.getQueryCache().getAll().map(query => query.queryKey))).not.toContain('sekret')
        expect(container.innerHTML).not.toContain('sekret')
        expect(container.querySelector('footer button')?.textContent).toBe('pages.publicInvoice.downloadPdf')
        unmount()
    })

    it('sanitizes the PDF filename and discards a download after leaving the visit', async () => {
        detailRequest.mockResolvedValueOnce(Response.json(invoice({ invoice_number: 'INV"\\old\r\n' })))
        const pdf = () => new Response('%PDF', { headers: { 'Content-Type': 'application/pdf' } })
        const late = Promise.withResolvers<Response>()
        pdfRequest.mockResolvedValueOnce(pdf()).mockReturnValueOnce(late.promise)
        const { container, unmount } = await renderPage()
        const button = container.querySelector<HTMLButtonElement>('footer button')!
        await act(async () => button.click())
        expect(save).toHaveBeenCalledWith(expect.objectContaining({ type: 'application/pdf' }), 'INV"_old.pdf')
        await act(async () => { await new Promise(resolve => setTimeout(resolve, 0)) })
        await act(async () => button.click())
        expect(pdfRequest).toHaveBeenCalledTimes(2)
        unmount()
        await act(async () => late.resolve(pdf()))
        expect(save).toHaveBeenCalledTimes(1)
    })

    it.each([
        ['apiErrors.throttledWithWait', throttled],
        ['apiErrors.throttled', () => new Response('Busy', { status: 429 })],
        ['inbox.downloadError', () => new Response(null, { status: 404 })],
    ] as const)('keeps the invoice and shows the PDF error %s', async (message, response) => {
        pdfRequest.mockResolvedValueOnce(response())
        const { container, unmount } = await renderPage()
        await act(async () => container.querySelector<HTMLButtonElement>('footer button')!.click())
        await waitForCondition(() => !!container.querySelector('footer [role=alert]'), 'PDF error')
        expect(container.querySelector('footer [role=alert]')?.textContent).toBe(message)
        if (response === throttled) expect(fixedT).toHaveBeenCalledWith(message, { seconds: 15 })
        expect(container.textContent).toContain('ZEV Musterweg')
        expect(save).not.toHaveBeenCalled()
        unmount()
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
        chartsRequest.mockResolvedValueOnce(Response.json({}))

        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('ZEV Musterweg')
        unmount()
    })

    it('survives a failing charts request', async () => {
        chartsRequest.mockRejectedValue(new Error('boom'))

        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('ZEV Musterweg')
        unmount()
    })

    it('renders an invoice with no line items', async () => {
        detailRequest.mockResolvedValueOnce(Response.json(invoice({ items: [] })))

        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('ZEV Musterweg')
        unmount()
    })

    it('loads the invoice and clears the error after a successful manual retry', async () => {
        detailRequest.mockRejectedValueOnce(new Error('offline'))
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
        if (stage === 'initial') detailRequest.mockResolvedValueOnce(throttled())
        const { client, container, unmount } = await renderPage()
        if (stage === 'refresh') {
            detailRequest.mockResolvedValueOnce(throttled())
            await act(async () => { await client.refetchQueries({ queryKey: ['public-invoice'] }) })
        }
        await waitForCondition(() => !!container.textContent?.includes('apiErrors.throttledWithWait'), 'retry delay')
        const retry = () => container.querySelector<HTMLButtonElement>('.notice--retry button')!
        const attempt = Promise.withResolvers<Response>()
        detailRequest.mockReturnValueOnce(attempt.promise)
        retry().focus()
        await act(async () => { retry().click() })
        await waitForCondition(() => !retry() || retry().disabled, 'pending retry')
        await act(async () => { attempt.resolve(throttled()) })
        await waitForCondition(() => !!retry() && !retry().disabled, 'retry available')
        expect(document.activeElement).toBe(retry())
        unmount()
    })

    it('explains a paused initial load and resumes when online', async () => {
        onlineManager.setOnline(false)
        try {
            const { container, unmount } = await renderPage()
            expect(container.textContent).toContain('pages.publicInvoice.offline')
            expect(detailRequest).not.toHaveBeenCalled()
            await act(async () => { onlineManager.setOnline(true) })
            await waitForCondition(() => !!container.querySelector('.public-invoice-sheet'), 'invoice on reconnect')
            unmount()
        } finally {
            onlineManager.setOnline(true)
        }
    })

    it.each(['detail first', 'charts first', 'late success'])('honours a chart 404 during refresh (%s)', async (order) => {
        const { client, container, unmount } = await renderPage()
        const detail = Promise.withResolvers<Response>()
        const charts = Promise.withResolvers<Response>()
        const outage = () => new Response(null, { status: 503 })
        detailRequest.mockReturnValueOnce(detail.promise)
        chartsRequest.mockReturnValueOnce(charts.promise)
        const refresh = client.refetchQueries({ queryKey: ['public-invoice'] })
        const figures = client.refetchQueries({ queryKey: ['public-invoice-charts'] })
        if (order === 'detail first') {
            await act(async () => { detail.resolve(outage()); await refresh })
            await waitForCondition(() => !!container.querySelector('.warning-banner'), 'stale invoice warning')
        }
        await act(async () => {
            charts.resolve(new Response(null, { status: 404 }))
            await figures
        })
        await waitForCondition(() => !!container.textContent?.includes('invalidTitle'), 'revoked link')
        await act(async () => {
            if (order === 'late success') detail.resolve(Response.json(invoice()))
            if (order === 'charts first') detail.resolve(outage())
            await refresh
            detailRequest.mockResolvedValueOnce(outage())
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
            detailRequest.mockResolvedValueOnce(new Response(null, { status }))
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
        detailRequest.mockResolvedValueOnce(new Response('Not found', { status: 404 }))

        const { container, unmount } = await renderPage()

        expect(container.textContent).toContain('invalidTitle')
        expect(container.querySelector('button')).toBeNull()
        expect(container.textContent).toContain('English notice')
        unmount()
    })
})
