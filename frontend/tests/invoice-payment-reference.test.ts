import { describe, expect, it } from 'vitest'
import type { TFunction } from 'i18next'
import { groupedReference, invoiceErrorText, paymentErrorText } from '../src/features/invoices/paymentReference'

const t = ((key: string, params?: Record<string, string>) => params
    ? [key, ...Object.values(params)].join(' ') : key) as TFunction

describe('invoice payment references', () => {
    it('keeps the month, rate name and actual cause on demand refusals', () => {
        const data = { code: 'demand_regenerate', tariff_name: 'Grid', month: '2026-01-01' } as const
        const message = invoiceErrorText(t, { isAxiosError: true, response: { data } }, 'fallback')
        expect(message).toBe('Grid · 2026-01-01 · pages.tariffs.apiErrors.demand_regenerate')
        expect(paymentErrorText(t, data)).toBe(message)
    })

    it('explains a blocked BFE draft on single and batch approval', () => {
        const data = { code: 'bfe_market_billing_unavailable' } as const
        const message = invoiceErrorText(t, { isAxiosError: true, response: { data } }, 'fallback')
        expect(message).toBe('pages.invoices.messages.bfeMarketBillingUnavailable')
        expect(paymentErrorText(t, data)).toBe(message)
    })

    it.each([
        ['001234567890123456789012345', '00 12345 67890 12345 67890 12345'],
        ['RF18539007547034', 'RF18 5390 0754 7034'],
        ['RF12ABCDEFGHIJKLMNOPQRSTU', 'RF12 ABCD EFGH IJKL MNOP QRST U'],
    ])('groups %s for display without dropping zeros', (raw, expected) => {
        expect(groupedReference(raw)).toBe(expected)
    })

    it('translates the same payment error for individual actions and batch results', () => {
        const data = { code: 'payment_address', role: 'debtor', field: 'city', limit: 35 } as const
        const message = invoiceErrorText(t, { isAxiosError: true, response: { data } }, 'fallback')
        expect(message).toBe(paymentErrorText(t, data))
        expect(message).toContain('tooLong')
        expect(message).toContain('debtor')
        expect(message).toContain('city')
        expect(message).toContain('35')
        expect(paymentErrorText(t, { ...data, limit: null })).toContain('missing')
        expect(paymentErrorText(t, { code: 'regenerate_invoice' })).toContain('regenerate')
    })
})
