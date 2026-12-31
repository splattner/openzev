import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { AdminSystemHealthPanel } from '../src/pages/AdminSystemHealthPanel'
import type { SystemHealth } from '../src/types/api'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, params?: Record<string, unknown>) => {
            if (key.endsWith('.forecasts')) return `${key} ${params?.stale}/${params?.total}`
            return key
        },
    }),
}))
vi.mock('../src/lib/appSettings', async (importOriginal) => {
    const actual = await importOriginal<typeof import('../src/lib/appSettings')>()
    return { ...actual, formatDateTime: (value: string) => `at:${value}` }
})

const fetchSystemHealth = vi.hoisted(() => vi.fn())
vi.mock('../src/lib/api/auth', async (importOriginal) => {
    const actual = await importOriginal<typeof import('../src/lib/api/auth')>()
    return { ...actual, fetchSystemHealth }
})

const health = (backups: SystemHealth['backups']): SystemHealth => ({
    database: { status: 'ok', engine: 'postgresql', size_bytes: 1024 },
    celery: { status: 'ok', workers_responding: 1, queue_depth: 0, broker_configured: true },
    mfa: { status: 'ok', encryption_key_configured: true, encryption_key_problem: false },
    email: { status: 'ok', mode: 'smtp', backend: 'EmailBackend' },
    backups,
    supplementary: { status: 'unknown', feature_enabled: false },
    checked_at: '2026-09-22T10:00:00Z',
})

const cleanups: (() => void)[] = []
beforeEach(() => {
    Object.defineProperty(window, 'matchMedia', {
        writable: true, configurable: true,
        value: (query: string) => ({ matches: false, media: query, addEventListener: () => undefined, removeEventListener: () => undefined, addListener: () => undefined, removeListener: () => undefined, dispatchEvent: () => false, onchange: null }),
    })
})
afterEach(() => { cleanups.splice(0).forEach((cleanup) => cleanup()); vi.clearAllMocks() })

async function render(backups: SystemHealth['backups'], supplementary?: SystemHealth['supplementary'], queueDepth: number | null = 0, mfa?: SystemHealth['mfa'], credentials?: SystemHealth['credentials']) {
    const data = health(backups)
    data.celery.queue_depth = queueDepth
    if (supplementary) data.supplementary = supplementary
    if (mfa) data.mfa = mfa
    if (credentials) data.credentials = credentials
    fetchSystemHealth.mockResolvedValue(data)
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    cleanups.push(() => { act(() => root.unmount()); client.clear(); container.remove() })
    await act(async () => root.render(
        createElement(QueryClientProvider, { client },
            createElement(MantineProvider, null, createElement(MemoryRouter, null, createElement(AdminSystemHealthPanel)))),
    ))
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 30)) })
    return container
}

it('shows the idle queue count and omits it when the depth is unknown', async () => {
    const key = 'pages.adminOverview.health.celery.queueDepth'
    expect((await render({ status: 'unknown' })).textContent).toContain(key)
    expect((await render({ status: 'unknown' }, undefined, null)).textContent).not.toContain(key)
})

const card = (container: Element) =>
    Array.from(container.querySelectorAll('.system-health-probe')).find((c) => c.textContent?.includes('pages.adminOverview.health.backups.title'))!

describe('the backups card on the system health tab', () => {
    it('says backups are not set up when no destination is enabled — a state, not a fault', async () => {
        const c = card(await render({ status: 'unknown' }))
        expect(c.textContent).toContain('pages.adminOverview.health.status.unknown')
        expect(c.textContent).toContain('pages.adminOverview.health.backups.notSetUp')
    })

    it('shows when the last backup finished, and links to where they are managed', async () => {
        const c = card(await render({ status: 'ok', last_successful_at: '2026-09-22T02:00:00Z', stale: false, encrypted: true }))
        expect(c.textContent).toContain('pages.adminOverview.health.backups.last')
        expect(c.querySelector('a')?.getAttribute('href')).toBe('/admin/system-settings?tab=backup')
        expect(c.textContent).toContain('pages.adminOverview.health.status.ok')
        expect(c.textContent).not.toContain('pages.adminOverview.health.backups.stale')
    })

    it('goes loudly degraded when the schedule has fallen behind', async () => {
        const c = card(await render({ status: 'degraded', last_successful_at: '2026-09-18T02:00:00Z', stale: true, encrypted: true }))
        expect(c.querySelector('.warning-text')?.textContent).toBe('pages.adminOverview.health.status.degraded')
        expect(c.textContent).toContain('pages.adminOverview.health.backups.stale')
    })

    it('says so when nothing has ever finished', async () => {
        const c = card(await render({ status: 'degraded', last_successful_at: null, stale: false, encrypted: true }))
        expect(c.textContent).toContain('pages.adminOverview.health.backups.never')
    })

    it('flags unencrypted backups, but not when backups are not set up', async () => {
        expect(card(await render({ status: 'ok', last_successful_at: '2026-09-22T02:00:00Z', encrypted: false })).textContent)
            .toContain('pages.adminOverview.health.backups.unencrypted')
        cleanups.splice(0).forEach((cleanup) => cleanup())
        expect(card(await render({ status: 'unknown', encrypted: false })).textContent)
            .not.toContain('pages.adminOverview.health.backups.unencrypted')
    })

    it('says backup creation is blocked when encryption is required without a key', async () => {
        const c = card(await render({ status: 'degraded', encrypted: false, encryption_required: true }))
        expect(c.textContent).toContain('pages.adminOverview.health.backups.blocked')
        expect(c.textContent).not.toContain('pages.adminOverview.health.backups.unencrypted')
    })

    it('reports rejected keys as blocked even when encryption is optional', async () => {
        const c = card(await render({ status: 'degraded', encrypted: false, encryption_required: false, encryption_key_problem: true }))
        expect(c.textContent).toContain('pages.adminOverview.health.backups.blocked')
    })
})

const energyCard = (container: Element) =>
    Array.from(container.querySelectorAll('.system-health-probe')).find((c) => c.textContent?.includes('pages.adminOverview.health.supplementary.title'))!

describe('the energy data card on the system health tab', () => {
    it('says the feature is switched off — a state, not a fault', async () => {
        const c = energyCard(await render({ status: 'unknown' }))
        expect(c.textContent).toContain('pages.adminOverview.health.status.unknown')
        expect(c.textContent).toContain('pages.adminOverview.health.supplementary.off')
        expect(c.textContent).not.toContain('supplementary.forecast')
    })

    it('counts the connected sources and points to the Functions tab', async () => {
        const c = energyCard(await render({ status: 'unknown' }, {
            status: 'ok', feature_enabled: true, encryption_key_configured: true,
            forecast_sources: 0, forecast_stale: 0,
            sources_by_status: { ok: 2, pending: 1 }, stale_sources: 0, oldest_last_success_at: '2026-10-10T08:00:00Z',
        }))
        expect(c.textContent).toContain('pages.adminOverview.health.supplementary.sources')
        expect(c.textContent).toContain('pages.adminOverview.health.supplementary.oldest')
        expect(c.textContent).not.toContain('pages.adminOverview.health.supplementary.noKey')
        expect(c.textContent).toContain('pages.adminOverview.health.status.ok')
        expect(c.textContent).not.toContain('supplementary.forecast')
        expect(c.querySelector('a')?.getAttribute('href')).toBe('/admin/system-settings?tab=features')
    })

    it('says the check could not run when the probe reports nothing about the feature', async () => {
        const c = energyCard(await render({ status: 'unknown' }, { status: 'unknown' }))
        expect(c.textContent).toContain('pages.adminOverview.health.supplementary.unavailable')
        expect(c.textContent).not.toContain('pages.adminOverview.health.supplementary.off')
        expect(c.textContent).not.toContain('supplementary.forecast')
    })

    it.each([
        [0, 2, 'ok', false],
        [1, 2, 'ok', false],
        [1, 2, 'degraded', false],
        [2, 3, 'degraded', true],
    ] as const)('shows %i stale forecasts out of %i with status %s', async (stale, total, status, warn) => {
        const c = energyCard(await render({ status: 'unknown' }, {
            status, feature_enabled: true, encryption_key_configured: true,
            stale_sources: status === 'degraded' && !warn ? 1 : 0, sources_by_status: { ok: 7 },
            forecast_stale: stale, forecast_sources: total, forecast_solar_calls_last_hour: 0,
        }))
        expect(c.textContent).toContain(`supplementary.forecasts ${stale}/${total}`)
        expect(c.textContent?.includes('supplementary.forecastHelp')).toBe(warn)
        expect(c.textContent).toContain(`pages.adminOverview.health.status.${status}`)
    })

    it('flags a missing key and stale sources', async () => {
        const c = energyCard(await render({ status: 'unknown' }, {
            status: 'degraded', feature_enabled: true, encryption_key_configured: false,
            sources_by_status: { error: 1 }, stale_sources: 1, oldest_last_success_at: null,
        }))
        expect(c.textContent).toContain('pages.adminOverview.health.supplementary.noKey')
        expect(c.textContent).toContain('pages.adminOverview.health.supplementary.stale')
        expect(c.querySelector('.warning-text')?.textContent).toBe('pages.adminOverview.health.status.degraded')
    })
})

it.each([
    ['set', { status: 'ok', encryption_key_configured: true, encryption_key_problem: false }, 'configured'],
    ['missing', { status: 'unknown', encryption_key_configured: false, encryption_key_problem: false }, 'notConfigured'],
    ['malformed', { status: 'degraded', encryption_key_configured: true, encryption_key_problem: true }, 'malformed'],
] as const)('says on the two-factor card that the key is %s', async (_case, mfa, message) => {
    const container = await render({ status: 'unknown' }, undefined, 0, mfa)
    const c = Array.from(container.querySelectorAll('.system-health-probe'))
        .find((probe) => probe.textContent?.includes('pages.adminOverview.health.mfa.title'))!
    expect(c.querySelector('h3 .dot')).toBeNull()
    expect(c.querySelector(`h3 + p > .dot-${mfa.status}`)?.getAttribute('aria-hidden')).toBe('true')
    expect(Array.from(c.querySelectorAll('p')).map((p) => p.textContent))
        .toEqual([`pages.adminOverview.health.status.${mfa.status}`, `pages.adminOverview.health.mfa.${message}`])
})

it.each([
    ['ok', true, 'configured'], ['unknown', false, 'missing'], ['degraded', true, 'invalid'],
] as const)('shows %s credential key configuration without exposing key material', async (status, configured, message) => {
    const container = await render({ status: 'unknown' }, undefined, 0, undefined,
        { status, encryption_key_configured: configured })
    expect(container.textContent).toContain('pages.adminOverview.health.credentials.title')
    expect(container.textContent).toContain(`pages.adminOverview.health.credentials.${message}`)
})
