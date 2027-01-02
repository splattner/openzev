import i18next from 'i18next'
import { describe, expect, it } from 'vitest'
import { fr } from '../src/i18n/locales/fr'
import { isKnownNotificationType, notificationLink, notificationText } from '../src/lib/notifications'
import { consumeOAuthDestination, rememberOAuthDestination, signInDestination } from '../src/lib/signInDestination'
import type { AppSettings, Notification } from '../src/types/api'

function make(overrides: Partial<Notification> = {}): Notification {
    return {
        id: 'n1',
        type: 'invoice.paid',
        audience: 'participant',
        zev: 'z1',
        zev_name: 'ZEV One',
        payload: { invoice_number: 'INV-1' },
        target_type: 'invoice',
        target_id: 'inv-1',
        created_at: '2026-03-01T10:00:00Z',
        read_at: null,
        ...overrides,
    }
}

describe('notificationLink', () => {
    it('sends a participant to their documents and a manager to the invoice', () => {
        expect(notificationLink(make())).toBe('/me/documents')
        expect(notificationLink(make({ audience: 'manager' }))).toBe('/billing/invoices/inv-1')
    })

    it('sends a participant to the documents whether or not the notification names the delivered document', () => {
        expect(notificationLink(make({ type: 'invoice.sent', payload: { invoice_number: 'INV-1', document_id: 'd1' } }))).toBe('/me/documents')
        expect(notificationLink(make({ type: 'invoice.sent' }))).toBe('/me/documents')
    })

    it('sends a delivered document to the inbox', () => {
        const delivered = make({ type: 'document.delivered', target_type: 'document', target_id: 'd1', payload: { document_id: 'd1', kind: 'operator', title: 'House rules' } })
        expect(notificationLink(delivered)).toBe('/me/documents')
        expect(isKnownNotificationType('document.delivered')).toBe(true)
    })

    it('links gap snapshots to the affected community and civil dates only', () => {
        const note = make({
            type: 'metering.gap', audience: 'manager', target_type: 'data_quality',
            payload: { period_start: '2026-03-22', period_end: '2026-04-04', missing_days: 9, affected_points: 2 },
        })
        expect(notificationLink(note)).toBe('/metering/quality?zev=z1&period_start=2026-03-22&period_end=2026-04-04')
        expect(notificationLink({ ...note, audience: 'participant' })).toBeNull()
        expect(notificationLink({ ...note, payload: {} })).toBeNull()
        expect(notificationLink({ ...note, payload: { ...note.payload, period_end: '2026-03-01' } })).toBeNull()
    })

    it('maps the other targets', () => {
        expect(notificationLink(make({ type: 'metering.data', target_type: 'metering_point' }))).toBe('/me/metering-points')
    })

    it.each(['import.failed', 'import.finished'])('links %s to its own import and community', type => {
        const item = make({ type, audience: 'manager', target_type: 'import_log', target_id: 'log-2', payload: { import_log_id: 'log-2' } })
        expect(notificationLink(item)).toBe('/metering/imports?zev=z1&import=log-2')
        expect(notificationLink({ ...item, audience: 'participant' })).toBeNull()
        expect(notificationLink({ ...item, target_id: 'unrelated' })).toBeNull()
    })

    it.each(['invoices.generated', 'invoices.generation_failed'])('links %s to the original invoice dates', type => {
        const item = make({ type, audience: 'manager', target_type: 'period',
            payload: { period_start: '2026-01-01', period_end: '2026-03-31' } })
        expect(notificationLink(item)).toBe('/billing/invoices?zev=z1&period_start=2026-01-01&period_end=2026-03-31')
        expect(notificationLink({ ...item, audience: 'participant' })).toBeNull()
        expect(notificationLink({ ...item, type: 'import.finished' })).toBeNull()
        expect(notificationLink({ ...item, payload: { ...item.payload, period_end: '2026-02-30' } })).toBeNull()
    })

    it('has no link for a type or target this build does not know', () => {
        expect(notificationLink(make({ type: 'future.event' }))).toBeNull()
        expect(notificationLink(make({ target_type: '' }))).toBeNull()
    })
})

describe('notificationText', () => {
    it('shows Swiss dates and preserves the document title in French', async () => {
        const i18n = i18next.createInstance()
        await i18n.init({ lng: 'fr-CH', resources: { fr: { translation: fr } }, interpolation: { escapeValue: false } })
        const t = i18n.getFixedT('fr-CH')
        expect(notificationText(t, make({
            type: 'metering.data',
            payload: { meter_id: 'CH-1', first_day: '2026-04-01', last_day: '2026-04-30' },
        }))).toBe('Nouveaux relevés pour le point de mesure CH-1 du 01.04.2026 au 30.04.2026.')
        expect(notificationText(t, make({
            type: 'metering.gap', audience: 'manager',
            payload: { period_start: '2026-03-01', period_end: '2026-03-03', affected_points: 2, missing_days: 5 },
        }))).toMatch(/01\.03\.2026 au 03\.03\.2026.*points de mesure concernés : 2.*journées sans relevé.*: 5/i)
        expect(notificationText(t, make({
            type: 'document.delivered', payload: { title: 'Décompte annuel 2025' },
        }))).toBe('Nouveau document : Décompte annuel 2025')
    })

    it('renders a known type through its translation key with the payload', () => {
        const calls: Array<[string, unknown]> = []
        const t = ((key: string, options?: unknown) => { calls.push([key, options]); return key }) as never
        expect(notificationText(t, make())).toBe('notifications.types.invoice.paid')
        expect(calls[0]).toEqual(['notifications.types.invoice.paid', { invoice_number: 'INV-1' }])
    })

    it('formats the dates of a period or a range of days', () => {
        const t = ((_key: string, options?: unknown) => JSON.stringify(options)) as never
        const values = (payload: Notification['payload'], settings?: AppSettings) =>
            JSON.parse(notificationText(t, make({ type: 'invoice.sent', payload }), settings))
        expect(values({ invoice_number: 'INV-1', period_start: '2026-07-01', period_end: '2026-09-30' }))
            .toEqual({ invoice_number: 'INV-1', period_start: '01.07.2026', period_end: '30.09.2026' })
        expect(values({ first_day: '2026-07-01', last_day: null }, { date_format_short: 'dd/MM/yyyy' } as AppSettings))
            .toEqual({ first_day: '01/07/2026', last_day: null })
    })

    it('falls back for an unknown type', () => {
        const t = ((key: string) => key) as never
        expect(notificationText(t, make({ type: 'future.event' }))).toBe('notifications.types.unknown')
        expect(isKnownNotificationType('future.event')).toBe(false)
    })
})

it.each(['/me/documents', '/account?tab=teams', '/metering/quality?zev=z1&period_start=2026-01-01&period_end=2026-01-02'])(
    'keeps only the allowed fields of %s through one OAuth redirect', path => {
        rememberOAuthDestination(path + (path.includes('?') ? '&' : '?') + 'next=https://example.com')
        expect(consumeOAuthDestination()).toBe(path)
        expect(consumeOAuthDestination()).toBe('/')
    },
)

it.each([
    '/account?tab=teams?tab=security', '/account?tab=teams&tab=security',
    '/metering/quality?zev=z1&zev=z2&period_start=2026-01-01&period_end=2026-01-02',
    '/metering/quality?zev=z1&period_start=2026-01-01&period_end=2026-01-02&period_end=2026-01-03',
    'https://example.com/me/documents', '//example.com', '/account?tab=security', '/admin', '/metering/quality?zev=z1', '/me/documents/../admin',
])(
    'ignores unrecognised navigation and storage values %s', value => {
        expect(signInDestination(value)).toBe('/')
        sessionStorage.setItem('openzev.oauth.destination', value)
        expect(consumeOAuthDestination()).toBe('/')
        expect(sessionStorage.getItem('openzev.oauth.destination')).toBeNull()
    },
)
