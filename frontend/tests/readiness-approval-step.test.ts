import { describe, it, expect } from 'vitest'
import { stepDetailText } from '../src/features/overview/readinessPresentation'
import type { ReadinessStep } from '../src/types/api'

const t = ((key: string, options?: Record<string, unknown>) =>
    options ? `${key}:${JSON.stringify(options)}` : key) as never

const step = (detail_data?: ReadinessStep['detail_data']): ReadinessStep => ({
    key: 'approved', status: 'todo', count: 2, total: 2, detail_data,
} as ReadinessStep)

const k = (key: string) => `pages.dashboard.cockpit.stepDetails.${key}`

describe('readiness approval step', () => {
    it('only counts the drafts when nothing needs attention', () => {
        expect(stepDetailText(step({}), t)).toBe(`${k('approvedTodo')}:{"count":2}`)
    })

    it('asks to regenerate drafts left on a previous bank account', () => {
        expect(stepDetailText(step({ drafts_on_previous_account: 2 }), t)).toBe(
            `${k('approvedTodo')}:{"count":2} · ${k('draftsOnPreviousAccount')}:{"count":2}`,
        )
    })

    it('shows the remaining recipient count after three names', () => {
        expect(stepDetailText(step({
            missing_payment_addresses: 4, missing_recipient_addresses: ['A', 'B', 'C'], more_recipient_addresses: 1,
        }), t)).toContain('moreRecipientAddresses:{"names":"A, B, C","count":1}')
    })

    it('lists address gaps before the previous-account note', () => {
        expect(stepDetailText(step({
            missing_payment_addresses: 1, missing_recipient_addresses: ['Ada'], drafts_on_previous_account: 1,
        }), t)).toBe([
            `${k('approvedTodo')}:{"count":2}`,
            `${k('missingPaymentAddresses')}:{"count":1}`,
            `${k('completeRecipientAddresses')}:{"names":"Ada"}`,
            `${k('draftsOnPreviousAccount')}:{"count":1}`,
        ].join(' · '))
    })
})
