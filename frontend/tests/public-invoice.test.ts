import { afterEach, describe, it, expect, vi } from 'vitest'

import { fetchPublicInvoice, fetchPublicInvoiceCharts, fetchPublicInvoicePdf } from '../src/lib/api/public'
import { groupItemsByCategory } from '../src/features/publicInvoice/grouping'
import type { PublicInvoiceItem } from '../src/types/api'

describe('public invoice reads', () => {
    afterEach(() => {
        vi.unstubAllGlobals()
        vi.unstubAllEnvs()
    })

    it.each([
        ['', fetchPublicInvoice],
        ['charts/', fetchPublicInvoiceCharts],
        ['pdf/', fetchPublicInvoicePdf],
    ] as const)('uses only a bearer header for %s, with no session or referrer', async (path, read) => {
        const ok = path === 'pdf/' ? new Response('%PDF', { headers: { 'Content-Type': 'application/pdf' } }) : Response.json({})
        const request = vi.fn().mockResolvedValueOnce(ok).mockResolvedValueOnce(new Response(null, { status: 404 }))
        vi.stubGlobal('fetch', request)
        await read('abc123', 'sec-ret')
        expect(request).toHaveBeenCalledWith(`/api/v1/public/invoices/abc123/${path}`, {
            headers: { Authorization: 'Bearer sec-ret' },
            credentials: 'omit',
            referrerPolicy: 'no-referrer',
            redirect: 'error',
            cache: 'no-store',
        })
        await expect(read('abc123', 'bad')).rejects.toMatchObject({ status: 404 })
        expect(request).toHaveBeenCalledTimes(2)
    })

    it('keeps only the status and delay from a rate limit', async () => {
        vi.stubGlobal('fetch', async () => Response.json({
            code: 'throttled', detail: 'sensitive detail', params: { wait_seconds: 75 },
        }, { status: 429 }))
        const error = await fetchPublicInvoice('abc', 'secret').catch(err => err)
        expect(error).toMatchObject({ status: 429, waitSeconds: 75 })
        expect(JSON.stringify(error)).not.toMatch(/sensitive detail|secret|Authorization/)
    })

    it.each(['/api/v1', '/api/v1/', 'https://api.example.test/v1', 'https://api.example.test/v1/', '/'])(
        'joins invoice paths under %s', async base => {
            vi.stubEnv('VITE_API_BASE_URL', base)
            vi.resetModules()
            const client = await import('../src/lib/api/public')
            const request = vi.fn().mockImplementationOnce(() => Response.json({}))
                .mockImplementationOnce(() => Response.json({})).mockResolvedValueOnce(new Response(null))
            vi.stubGlobal('fetch', request)
            await client.fetchPublicInvoice('abc', 'secret')
            await client.fetchPublicInvoiceCharts('abc', 'secret')
            await client.fetchPublicInvoicePdf('abc', 'secret')
            const root = base.replace(/\/$/, '') + '/public/invoices/abc/'
            expect(request.mock.calls.map(([url]) => url)).toEqual([root, root + 'charts/', root + 'pdf/'])
        },
    )

    it('rejects a successful HTML proxy response instead of saving it as PDF', async () => {
        vi.stubGlobal('fetch', async () => new Response('<html>', { headers: { 'Content-Type': 'text/html' } }))
        await expect(fetchPublicInvoicePdf('abc', 'secret')).rejects.toThrow('PDF')
    })

    it('keeps a malformed prefix out of the request path', async () => {
        const request = vi.fn()
        vi.stubGlobal('fetch', request)
        await expect(fetchPublicInvoice('../other', 'secret')).rejects.toThrow()
        expect(request).not.toHaveBeenCalled()
    })
})

describe('groupItemsByCategory', () => {
    const item = (category: PublicInvoiceItem['category'], description: string) =>
        ({ category, description, quantity: '1', unit: 'kWh', total_chf: '1.00' }) as PublicInvoiceItem

    it('orders categories the way the invoice PDF does', () => {
        const groups = groupItemsByCategory([
            item('metering', 'Meter'),
            item('energy', 'Solar'),
            item('levies', 'KEV'),
            item('grid_fees', 'Netznutzung'),
        ])

        expect(groups.map((g) => g.category)).toEqual([
            'energy',
            'grid_fees',
            'levies',
            'metering',
        ])
    })

    it('puts one-off charges last and does not drop them (#924)', () => {
        const groups = groupItemsByCategory([item('other', 'Porto'), item('metering', 'Meter'), item('energy', 'Solar')])

        expect(groups.map((g) => g.category)).toEqual(['energy', 'metering', 'other'])
    })

    it('omits categories with no lines rather than rendering empty headings', () => {
        const groups = groupItemsByCategory([item('energy', 'Solar')])

        expect(groups).toHaveLength(1)
        expect(groups[0].items.map((i) => i.description)).toEqual(['Solar'])
    })

    it('keeps several lines within one category', () => {
        const groups = groupItemsByCategory([
            item('energy', 'Solar'),
            item('energy', 'Netzstrom'),
        ])

        expect(groups[0].items).toHaveLength(2)
    })

    it('returns nothing for an invoice with no lines', () => {
        expect(groupItemsByCategory([])).toEqual([])
    })
})
