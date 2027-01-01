import MockAdapter from 'axios-mock-adapter'
import { expect, it } from 'vitest'
import { api } from '../src/lib/api/client'
import { correctInvoice, recordPayment, refundCredit } from '../src/lib/api/invoices'

it('never falls back to unguarded writes on an older server', async () => {
    const mock = new MockAdapter(api)
    try {
        mock.onPost().reply(404)
        await expect(recordPayment('i1', {
            amount_chf: '10.00', paid_on: '2026-02-03', note: '',
            expected_outstanding_chf: '70.00', expected_updated_at: '2026-02-02T10:00:00.123456Z',
        })).rejects.toMatchObject({ response: { status: 404 } })
        await expect(correctInvoice('i1', {
            kind: 'adjustment', reason: 'Discount', amount_chf: '10.00', expected_credit_count: 1,
        })).rejects.toMatchObject({ response: { status: 404 } })
        await expect(refundCredit('c1', {
            expected_remaining_chf: '40.00', expected_refunded_chf: '0.00', refunded_on: '2026-02-03',
        })).rejects.toMatchObject({ response: { status: 404 } })
        expect(mock.history.post.map(request => request.url)).toEqual([
            '/invoices/invoices/i1/confirm-payment/',
            '/invoices/invoices/i1/confirm-correction/',
            '/invoices/credits/c1/confirm-refund/',
        ])
    } finally {
        mock.restore()
    }
})
