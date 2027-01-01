import { describe, it, expect } from 'vitest'
import { stepBreakdown, stepDetailText } from '../src/features/overview/readinessPresentation'
import type { ReadinessStep } from '../src/types/api'

const t = ((key: string, options?: Record<string, unknown>) =>
    options ? `${key}:${JSON.stringify(options)}` : key) as never

const step = (detail_data?: ReadinessStep['detail_data']): ReadinessStep => ({
    key: 'approved', status: 'todo', count: 2, total: 2, detail_data,
} as ReadinessStep)

const k = (key: string) => `pages.dashboard.cockpit.stepDetails.${key}`

it('identifies an out-of-service reading including its repeated-hour offset and further problems', () => {
    const warning: ReadinessStep = { ...step({
        supply_gaps: [{ meter_id: 'PV', code: 'supply_outside', direction: 'out', start: '2026-10-25T02:15:00+01:00' }],
        more_supply_gaps: 4,
    }), key: 'metering', status: 'warn' }
    const format = () => '25.10.2026'
    const title = stepDetailText(warning, t, format)
    expect(title).toContain('supply_outside')
    expect(title).toContain('25.10.2026 02:15 +01:00')
    const details = stepBreakdown(warning, t, format)
    expect(details?.rows[0].label).toBe('PV OUT')
    expect(details?.more).toContain('"count":4')
})

describe('readiness approval step', () => {
    it('only counts the drafts when nothing needs attention', () => {
        expect(stepDetailText(step({}), t)).toBe(`${k('approvedTodo')}:{"count":2}`)
    })

    it('explains why restored drafts with BFE market prices cannot be approved', () => {
        expect(stepDetailText(step({ price_issues: ['bfe_market_billing_unavailable'] }), t))
            .toContain(k('priceIssues.bfe_market_billing_unavailable'))
    })

    it('asks to regenerate drafts left on a previous bank account', () => {
        expect(stepDetailText(step({ drafts_to_regenerate: 2 }), t)).toBe(
            `${k('approvedTodo')}:{"count":2} · ${k('draftsToRegenerate')}:{"count":2}`,
        )
    })

    it('shows the remaining recipient count after three names', () => {
        expect(stepDetailText(step({
            missing_payment_addresses: 4, missing_recipient_addresses: ['A', 'B', 'C'], more_recipient_addresses: 1,
        }), t)).toContain('moreRecipientAddresses:{"names":"A, B, C","count":1}')
    })

    it('lists address gaps before the regeneration notice', () => {
        expect(stepDetailText(step({
            missing_payment_addresses: 1, missing_recipient_addresses: ['Ada'], drafts_to_regenerate: 1,
        }), t)).toBe([
            `${k('approvedTodo')}:{"count":2}`,
            `${k('missingPaymentAddresses')}:{"count":1}`,
            `${k('completeRecipientAddresses')}:{"names":"Ada"}`,
            `${k('draftsToRegenerate')}:{"count":1}`,
        ].join(' · '))
    })
})
