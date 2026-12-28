import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { DeliveredDocument, DeliveryResult } from '../src/types/api'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, options?: { count?: number; recipients?: string }) =>
            [key, options?.count, options?.recipients].filter(value => value !== undefined).join(':'),
    }),
}))

const post = vi.fn()
vi.mock('../src/lib/api/client', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../src/lib/api/client')>()),
    api: { post: (...args: unknown[]) => post(...args), get: vi.fn() },
}))

import { DeliveryResultNotice } from '../src/features/inbox/DeliveryResultNotice'
import { issueAnnualStatements, issueTariffOverview, uploadInboxDocument } from '../src/lib/api/inbox'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const result = (overrides: Partial<DeliveryResult> = {}): DeliveryResult => ({
    batch_id: 'b', delivered: 3, without_account: 0, emailed: 0, without_email: 0, email_queue_unconfirmed: [], email_queue_skipped: [], documents: [], ...overrides,
})

beforeEach(() => {
    post.mockReset()
    post.mockResolvedValue({ data: result() })
})

describe('the notify flag', () => {
    it('is sent with an upload only when it is set', async () => {
        const file = new File(['%PDF-'], 'a.pdf', { type: 'application/pdf' })
        await uploadInboxDocument({ zev: 'z', title: 'T', file, audience: 'all' })
        expect((post.mock.calls[0][1] as FormData).has('notify')).toBe(false)
        expect(post.mock.calls[0][2]).toMatchObject({ timeout: 120_000 })

        await uploadInboxDocument({ zev: 'z', title: 'T', file, audience: 'all', notify: true })
        expect((post.mock.calls[1][1] as FormData).get('notify')).toBe('true')
    })

    it('sends the chosen date with a tariff overview', async () => {
        await issueTariffOverview({ zev: 'z', asOf: '2027-01-01' })
        expect(post.mock.calls[0][1].as_of).toBe('2027-01-01')
    })

    it('does not confirm delivery from an unreadable success response', async () => {
        post.mockResolvedValueOnce({ data: '' })
        await expect(uploadInboxDocument({ zev: 'z', title: 'T', file: new File([], 'a.pdf'), audience: 'all' }))
            .rejects.toThrow('Missing inbox delivery confirmation')
    })

    it('is sent with an issue only when it is set', async () => {
        await issueAnnualStatements({ zev: 'z', year: 2025 })
        await issueTariffOverview({ zev: 'z', notify: true })
        expect(post.mock.calls[0][1].notify).toBeUndefined()
        expect(post.mock.calls[1][1].notify).toBe(true)
    })
})

describe('DeliveryResultNotice', () => {
    function text(value: DeliveryResult) {
        const container = document.createElement('div')
        act(() => { createRoot(container).render(createElement(DeliveryResultNotice, { result: value })) })
        return container.textContent ?? ''
    }

    it('says nothing about email when none was asked for', () => {
        const shown = text(result())
        expect(shown).toContain('inbox.result.delivered:3')
        expect(shown).not.toContain('inbox.result.emailed')
        expect(shown).not.toContain('inbox.result.withoutEmail')
        expect(shown).not.toContain('inbox.result.emailUnconfirmed')
    })

    it('reports the emails queued and the recipients without an address', () => {
        const shown = text(result({ emailed: 2, without_email: 1 }))
        expect(shown).toContain('inbox.result.emailed:2')
        expect(shown).toContain('inbox.result.withoutEmail:1')
    })

    it('keeps the delivery result and identifies only recipients with unconfirmed queueing', () => {
        const shown = text(result({
            delivered: 2, emailed: 1, email_queue_unconfirmed: ['b'],
            documents: [{ id: 'a', participant_name: 'Anna' }, { id: 'b', participant_name: 'Ben' }] as DeliveredDocument[],
        }))
        expect(shown).toContain('inbox.result.delivered:2')
        expect(shown).toContain('inbox.result.emailed:1')
        expect(shown).toContain('inbox.result.emailUnconfirmed:1')
        expect(shown).toContain('Ben')
        expect(shown).not.toContain('Anna')
        expect(shown).toContain('inbox.result.doNotRepeat')
    })

    it('distinguishes skipped emails and counts a recipient without a name', () => {
        const shown = text(result({
            delivered: 2, email_queue_unconfirmed: ['a'], email_queue_skipped: ['b'],
            documents: [{ id: 'a', participant_name: 'Anna' }, { id: 'b', participant_name: null }] as DeliveredDocument[],
        }))
        expect(shown).toContain('inbox.result.emailUnconfirmed:1:Anna')
        expect(shown).toContain('inbox.result.emailSkipped:1:inbox.result.unnamedRecipient')
    })
})
