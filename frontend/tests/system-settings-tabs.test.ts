import { act, createElement } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Link, useLocation } from 'react-router-dom'
import { onlineManager, type QueryClient } from '@tanstack/react-query'
import { AdminSystemSettingsPage } from '../src/pages/AdminSystemSettingsPage'
import { createOAuthProviderConfig, fetchAppSettings, fetchInstallationStatisticsPreview, fetchOAuthProviderConfigs, updateAppSettings } from '../src/lib/api/auth'
import { queryKeys } from '../src/lib/api/queryKeys'
import { AppSettingsProvider } from '../src/lib/appSettings'
import type { AppSettings, InstallationStatisticsPreview } from '../src/types/api'
import { renderWithDataRouter, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

const flagApi = vi.hoisted(() => ({ fetchFeatureFlags: vi.fn(), updateFeatureFlag: vi.fn() }))
const pushToast = vi.hoisted(() => vi.fn())

vi.mock('react-i18next', () => ({
    useTranslation: () => ({ i18n: { language: 'en' }, t: (key: string, options?: Record<string, unknown>) => (options?.variable ? `${key}:${options.variable}` : key) }),
}))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast }) }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ isAuthenticated: true, isCurrentSession: () => true }) }))
vi.mock('../src/lib/api/auth', () => ({
    createOAuthProviderConfig: vi.fn(),
    deleteOAuthProviderConfig: vi.fn(),
    fetchAppSettings: vi.fn(),
    fetchFeatureFlags: flagApi.fetchFeatureFlags,
    fetchInstallationStatisticsPreview: vi.fn(),
    fetchOAuthProviderConfigs: vi.fn().mockResolvedValue([]),
    fetchSystemHealth: vi.fn().mockResolvedValue({ mfa: { status: 'ok', encryption_key_configured: true } }),
    updateAppSettings: vi.fn(),
    updateFeatureFlag: flagApi.updateFeatureFlag,
    updateOAuthProviderConfig: vi.fn(),
}))
vi.mock('../src/features/settings/VatSettingsSection', () => ({
    VatSettingsSection: () => createElement('section', null, 'vat-stub'),
}))
vi.mock('../src/features/backups/BackupSettingsSection', () => ({
    BackupSettingsSection: ({ onTrackingRestore }: { onTrackingRestore: (active: boolean) => void }) =>
        createElement('button', { onClick: () => onTrackingRestore(true) }, 'backup-stub'),
}))

function RoutedPage() {
    const location = useLocation()
    return createElement('div', null,
        createElement('output', null, location.pathname + location.search + location.hash),
        createElement(Link, { to: '/admin/health' }, 'Exit'),
        createElement(AdminSystemSettingsPage),
    )
}

const cleanups: (() => void)[] = []
let lastClient: QueryClient
const settings: AppSettings = {
    date_format_short: 'yyyy-MM-dd',
    date_format_long: 'd. MMMM yyyy',
    date_time_format: 'dd/MM/yyyy HH:mm',
    mfa_required: false,
    mfa_grace_period_days: 14,
    privacy_notice_en: 'Original',
    map_tile_url: '',
    map_tile_attribution: '',
    updated_at: '2026-01-01T00:00:00Z',
}
beforeEach(() => {
    vi.clearAllMocks()
    flagApi.fetchFeatureFlags.mockResolvedValue([])
    vi.mocked(fetchAppSettings).mockResolvedValue(settings)
    vi.mocked(updateAppSettings).mockImplementation(async changes => ({ ...settings, ...changes }))
})
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

async function render(url: string) {
    const page = createElement(AppSettingsProvider, null, createElement(RoutedPage))
    const { client, container } = await renderWithDataRouter(page, cleanups, [url])
    lastClient = client
    if (tab(container, 'regional').hasAttribute('data-active') || tab(container, 'privacy').hasAttribute('data-active')) {
        await waitForCondition(() => !!container.querySelector('form, [role="alert"]')
            || !!container.textContent?.includes('adminSystemSettings.regional.offline'), 'loaded settings or notice')
    }
    return container
}

const tab = (container: Element, value: string) =>
    Array.from(container.querySelectorAll<HTMLButtonElement>('[role="tab"]'))
        .find((button) => button.textContent === `adminSystemSettings.tabs.${value}.label`)!

function activePanel(container: Element) {
    const activeTab = container.querySelector('[role="tab"][data-active]')!
    return container.ownerDocument.getElementById(activeTab.getAttribute('aria-controls')!)!
}

describe('system settings tab strip', () => {
    it('renders the standard tab strip with panels instead of a boxed strip', async () => {
        const container = await render('/admin/system-settings')
        const root = container.querySelector('.app-tabs')
        expect(root).not.toBeNull()
        const list = container.querySelector('.app-tabs-list')
        expect(list).not.toBeNull()
        expect(list!.closest('section')).toBeNull()
        const tabs = container.querySelectorAll('[role="tab"]')
        expect(tabs).toHaveLength(7)
        for (const tabElement of Array.from(tabs)) {
            expect(tabElement.classList.contains('app-tabs-tab')).toBe(true)
            const panel = container.querySelector(`#${tabElement.getAttribute('aria-controls')}`)
            expect(panel?.getAttribute('role')).toBe('tabpanel')
        }
        // Inactive panels render as empty shells (Mantine hides panel content
        // for inactive tabs in the test env); only the active panel has content.
        expect(container.querySelectorAll('[role="tabpanel"]')).toHaveLength(7)
        expect(tab(container, 'regional').hasAttribute('data-active')).toBe(true)
        expect(activePanel(container).textContent).toContain('adminSystemSettings.regional.title')
    })

    it('switches panels and defaults invalid tabs to regional', async () => {
        const container = await render('/admin/system-settings?tab=oauth')
        expect(tab(container, 'oauth').hasAttribute('data-active')).toBe(true)
        await act(async () => { tab(container, 'features').click() })
        expect(container.querySelector('output')?.textContent).toBe('/admin/system-settings?tab=features')
        expect(activePanel(container).textContent).toContain('features.title')
        expect(activePanel(container).textContent).not.toContain('adminSystemSettings.regional.title')

        const invalid = await render('/admin/system-settings?tab=bogus')
        expect(tab(invalid, 'regional').hasAttribute('data-active')).toBe(true)
        expect(activePanel(invalid).textContent).toContain('adminSystemSettings.regional.title')
    })

    it('focuses the token URL and clears its localized verifier error on edit', async () => {
        const container = await render('/admin/system-settings?tab=oauth')
        const add = Array.from(container.querySelectorAll('button')).find(b => b.textContent === 'adminOAuth.addProvider')!
        await act(async () => add.click())
        const input = container.querySelector<HTMLInputElement>('[name="token_url"]')!
        vi.mocked(createOAuthProviderConfig).mockRejectedValueOnce({
            isAxiosError: true, response: { data: { code: 'oauth_static_verifier', detail: 'Server fallback' } },
        })
        await act(async () => setInputValue(input, 'https://idp.example/token?code_verifier=old'))
        await act(async () => { input.form!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })) })
        await waitForCondition(() => document.activeElement === input, 'token URL focus')
        expect(input.getAttribute('aria-invalid')).toBe('true')
        expect(document.getElementById(input.getAttribute('aria-describedby')!)?.textContent).toBe('adminOAuth.staticVerifier')
        expect(input.value).toContain('code_verifier=old')
        await act(async () => setInputValue(input, 'https://idp.example/token'))
        expect(input.getAttribute('aria-invalid')).toBe('false')
        expect(input.hasAttribute('aria-describedby')).toBe(false)
    })

    it('warns when changing the token URL would send the existing secret to a new destination', async () => {
        vi.mocked(fetchOAuthProviderConfigs).mockResolvedValueOnce([{
            id: 1, name: 'demo', display_name: 'Demo', client_id: 'client', has_client_secret: true,
            authorization_url: 'https://provider.example/auth', token_url: 'https://provider.example/token',
            userinfo_url: 'https://provider.example/user', redirect_url: 'https://app.example/callback',
            scope: 'openid', enabled: true, require_mfa_claim: false, trust_missing_email_verified: false,
            created_at: '', updated_at: '',
        }])
        const container = await render('/admin/system-settings?tab=oauth')
        const edit = () => activePanel(container).querySelector<HTMLButtonElement>('tbody button')
        await waitForCondition(() => !!edit(), 'provider available')
        await act(async () => { edit()!.click() })
        const input = (name: string) => document.querySelector<HTMLInputElement>(`input[name="${name}"]`)!
        await waitForCondition(() => !!input('token_url'), 'provider dialog shown')
        const warning = 'adminOAuth.tokenDestinationWarning'
        expect(document.body.textContent).not.toContain(warning)
        act(() => setInputValue(input('token_url'), 'https://new.example/token'))
        expect(document.body.textContent).toContain(warning)
        act(() => setInputValue(input('client_secret'), 'replacement'))
        expect(document.body.textContent).not.toContain(warning)
    })

    it('opens the backup tab from its URL and renders its section', async () => {
        const container = await render('/admin/system-settings?tab=backup')
        expect(tab(container, 'backup').hasAttribute('data-active')).toBe(true)
        expect(activePanel(container).textContent).toContain('backup-stub')
    })

    it('keeps restore tracking alive when switching tabs during a restore', async () => {
        const container = await render('/admin/system-settings?tab=backup')
        const start = activePanel(container).querySelector('button')!
        await act(async () => start.click())
        await act(async () => tab(container, 'regional').click())
        expect(activePanel(container).textContent).not.toContain('backup-stub')
        await act(async () => tab(container, 'backup').click())
        expect(activePanel(container).contains(start)).toBe(true)
    })

    it('edits four public translations and saves only changed privacy settings', async () => {
        const container = await render('/admin/system-settings?tab=privacy')
        const notices = activePanel(container).querySelectorAll('textarea')
        expect(Array.from(notices, el => el.lang)).toEqual(['en', 'de', 'fr', 'it'])
        expect(notices[0].value).toBe('Original')
        const url = container.querySelector<HTMLInputElement>('[name="map_tile_url"]')!
        const credit = container.querySelector<HTMLInputElement>('[name="map_tile_attribution"]')!
        const save = container.querySelector<HTMLButtonElement>('button[type="submit"]')!
        expect(save.disabled).toBe(true)
        const template = 'https://{s}.tiles.example.org/{z}/{x}/{y}{r}.png'
        await act(async () => setInputValue(url, template))
        expect(credit.required).toBe(true)
        await act(async () => {
            setInputValue(credit, 'Provider')
            Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value')!.set!.call(notices[2], 'Texte')
            notices[2].dispatchEvent(new Event('input', { bubbles: true }))
        })
        const invalidate = vi.spyOn(lastClient, 'invalidateQueries')
        await act(async () => save.click())
        expect(vi.mocked(updateAppSettings).mock.calls.at(-1)?.[0]).toEqual({
            privacy_notice_fr: 'Texte', map_tile_url: template, map_tile_attribution: 'Provider',
        })
        expect(invalidate).toHaveBeenCalledWith({ queryKey: ['public', 'privacy-notice'] })
        expect(invalidate).toHaveBeenCalledWith({ queryKey: ['zev', 'building-map-tiles'] })
    })

    it.each([
        ['map_tile_url', 'invalidUrl'],
        ['map_tile_attribution', 'missingCredit'],
    ])('links the localized error to %s and resets the provider pair', async (field, message) => {
        const container = await render('/admin/system-settings?tab=privacy')
        const input = (name: string) => container.querySelector<HTMLInputElement>(`[name="${name}"]`)!
        const save = container.querySelector<HTMLButtonElement>('button[type="submit"]')!
        vi.mocked(updateAppSettings).mockRejectedValueOnce({
            isAxiosError: true, response: { data: { [field]: ['Server error'] } },
        })
        await act(async () => {
            setInputValue(input('map_tile_url'), 'https://tiles.example.org/{z}/{x}/{y}')
            setInputValue(input('map_tile_attribution'), 'Custom')
        })
        await act(async () => save.click())
        await waitForCondition(() => input(field).getAttribute('aria-invalid') === 'true', 'tile field error')
        const hint = input(field).getAttribute('aria-describedby')
        expect(container.querySelector(`#${hint}`)?.textContent).toBe(`adminSystemSettings.privacy.${message}`)
        const reset = Array.from(container.querySelectorAll('button')).find(b => b.textContent === 'adminSystemSettings.privacy.resetTiles')!
        await act(async () => reset.click())
        expect(input('map_tile_url').value).toBe('')
        expect(input('map_tile_attribution').value).toBe('')
        expect(save.disabled).toBe(true)
    })

    it('asks before a tab switch discards privacy edits', async () => {
        const container = await render('/admin/system-settings?tab=privacy')
        const credit = container.querySelector<HTMLInputElement>('[name="map_tile_attribution"]')!
        await act(async () => setInputValue(credit, 'Provider'))
        await act(async () => tab(container, 'features').click())
        await act(async () => container.querySelector<HTMLButtonElement>('[role="dialog"] .button-secondary')!.click())
        expect(activePanel(container).contains(credit)).toBe(true)
        expect(credit.value).toBe('Provider')
        await act(async () => tab(container, 'features').click())
        await act(async () => container.querySelector<HTMLButtonElement>('[role="dialog"] .button-danger')!.click())
        expect(activePanel(container).textContent).toContain('features.title')
    })

    it('retains unrelated parameters and hash when changing tabs or returning to the default', async () => {
        const container = await render('/admin/system-settings?tab=backup&source=bookmark#settings')
        await act(async () => tab(container, 'security').click())
        expect(container.querySelector('output')?.textContent).toBe('/admin/system-settings?tab=security&source=bookmark#settings')
        await act(async () => tab(container, 'regional').click())
        expect(container.querySelector('output')?.textContent).toBe('/admin/system-settings?source=bookmark#settings')
    })
})

describe('regional settings', () => {
    function change(select: HTMLSelectElement, value: string) {
        act(() => {
            select.value = value
            select.dispatchEvent(new Event('change', { bubbles: true }))
        })
    }

    it('explains a paused first load and resumes automatically on reconnect', async () => {
        onlineManager.setOnline(false)
        try {
            const panel = activePanel(await render('/admin/system-settings'))
            expect(panel.textContent).toContain('adminSystemSettings.regional.offline')
            expect(panel.querySelector('form')).toBeNull()
            expect(fetchAppSettings).not.toHaveBeenCalled()
            await act(async () => { onlineManager.setOnline(true) })
            await waitForCondition(() => !!panel.querySelector('form'), 'settings after reconnect')
            expect(panel.querySelector('select')!.value).toBe(settings.date_format_short)
        } finally {
            onlineManager.setOnline(true)
        }
    })

    it('never offers fallback values for editing and loads all three stored formats on retry', async () => {
        vi.mocked(fetchAppSettings).mockRejectedValueOnce(new Error('offline'))
        const container = await render('/admin/system-settings')
        const panel = activePanel(container)
        expect(panel.textContent).toContain('adminSystemSettings.regional.loadError')
        expect(panel.querySelector('form')).toBeNull()
        expect(updateAppSettings).not.toHaveBeenCalled()
        const retry = panel.querySelector<HTMLButtonElement>('[role="alert"] button')!
        const pending = Promise.withResolvers<AppSettings>()
        vi.mocked(fetchAppSettings).mockReturnValueOnce(pending.promise)
        retry.focus()
        await act(async () => retry.click())
        await waitForCondition(() => retry.disabled, 'busy retry')
        expect(retry.isConnected).toBe(true)
        expect(retry.getAttribute('aria-busy')).toBe('true')
        retry.blur()
        await act(async () => pending.reject(new Error('still offline')))
        await waitForCondition(() => !retry.disabled && document.activeElement === retry, 'focus after failure')
        await act(async () => retry.click())
        await waitForCondition(() => panel.querySelectorAll('select').length === 3, 'settings after retry')
        expect(document.activeElement).toBe(panel.querySelector('select'))
        expect(Array.from(panel.querySelectorAll('select'), el => el.value))
            .toEqual(['yyyy-MM-dd', 'd. MMMM yyyy', 'dd/MM/yyyy HH:mm'])
        expect(panel.querySelector<HTMLButtonElement>('button[type="submit"]')!.disabled).toBe(true)
    })

    it('keeps the regional draft across tabs and shares one exit prompt with Privacy', async () => {
        const container = await render('/admin/system-settings')
        change(activePanel(container).querySelector('select')!, 'dd/MM/yyyy')
        const reload = new Event('beforeunload', { cancelable: true })
        window.dispatchEvent(reload)
        expect(reload.defaultPrevented).toBe(true)
        await act(async () => tab(container, 'privacy').click())
        await waitForCondition(() => !!container.querySelector('textarea'), 'privacy form')
        await act(async () => setInputValue(container.querySelector<HTMLInputElement>('[name="map_tile_attribution"]')!, 'Credit'))
        const leave = () => container.querySelector<HTMLAnchorElement>('a')!.click()
        await act(async () => leave())
        expect(container.querySelectorAll('[role="dialog"]')).toHaveLength(1)
        expect(container.textContent).toContain('adminSystemSettings.regional.unsaved')
        await act(async () => container.querySelector<HTMLButtonElement>('[role="dialog"] .button-secondary')!.click())
        await act(async () => tab(container, 'regional').click())
        await act(async () => container.querySelector<HTMLButtonElement>('[role="dialog"] .button-danger')!.click())
        expect(activePanel(container).querySelector('select')!.value).toBe('dd/MM/yyyy')
        await act(async () => leave())
        await act(async () => container.querySelector<HTMLButtonElement>('[role="dialog"] .button-danger')!.click())
        expect(container.querySelector('output')?.textContent).toBe('/admin/health')
    })

    it('retains edits through failed and successful refreshes and patches only the edited format', async () => {
        const panel = activePanel(await render('/admin/system-settings'))
        const [short, long, dateTime] = panel.querySelectorAll('select')
        const save = panel.querySelector<HTMLButtonElement>('button[type="submit"]')!
        change(short, 'dd/MM/yyyy')
        change(long, 'yyyy-MM-dd')
        change(long, settings.date_format_long)
        change(dateTime, 'yyyy-MM-dd HH:mm')
        vi.mocked(fetchAppSettings).mockRejectedValueOnce(new Error('offline'))
        await act(async () => lastClient.refetchQueries({ queryKey: queryKeys.auth.appSettings() }))
        await waitForCondition(() => !!panel.querySelector('[role="status"] button'), 'cached settings warning')
        expect(short.value).toBe('dd/MM/yyyy')
        const refreshed: AppSettings = {
            ...settings, date_format_short: 'MM/dd/yyyy', date_format_long: 'MMMM d, yyyy', date_time_format: 'yyyy-MM-dd HH:mm',
            updated_at: '2026-01-01T00:00:01Z',
        }
        vi.mocked(fetchAppSettings).mockResolvedValueOnce(refreshed)
        await act(async () => panel.querySelector<HTMLButtonElement>('[role="status"] button')!.click())
        await waitForCondition(() => long.value === refreshed.date_format_long, 'new stored long date')
        expect(short.value).toBe('dd/MM/yyyy')
        vi.mocked(updateAppSettings).mockResolvedValueOnce({
            ...refreshed, date_format_short: 'dd/MM/yyyy', updated_at: '2026-01-01T00:00:02Z',
        })
        await act(async () => save.click())
        expect(vi.mocked(updateAppSettings).mock.calls[0][0]).toEqual({ date_format_short: 'dd/MM/yyyy' })
        await waitForCondition(() => save.disabled && !short.disabled, 'accepted regional changes')
        expect(short.value).toBe('dd/MM/yyyy')
        expect(dateTime.value).toBe(refreshed.date_time_format)
    })

    it.each([true, false])('handles a newer read during save (submitted format replaced: %s)', async replaced => {
        const panel = activePanel(await render('/admin/system-settings'))
        const [short, long] = panel.querySelectorAll('select')
        const save = panel.querySelector<HTMLButtonElement>('button[type="submit"]')!
        change(short, 'dd/MM/yyyy')
        const pending = Promise.withResolvers<AppSettings>()
        vi.mocked(updateAppSettings).mockReturnValueOnce(pending.promise)
        save.focus()
        await act(async () => save.click())
        await waitForCondition(() => short.disabled, 'pending save')
        save.blur()
        const saved: AppSettings = { ...settings, date_format_short: 'dd/MM/yyyy', updated_at: '2026-01-01T00:01:00.123100Z' }
        const latest: AppSettings = {
            ...saved, date_format_short: replaced ? 'MM/dd/yyyy' : saved.date_format_short,
            date_format_long: 'MMMM d, yyyy', updated_at: '2026-01-01T00:01:00.123900Z',
        }
        vi.mocked(fetchAppSettings).mockResolvedValueOnce(latest)
        await act(async () => lastClient.refetchQueries({ queryKey: queryKeys.auth.appSettings() }))
        await waitForCondition(() => long.value === latest.date_format_long, 'newer server settings')
        await act(async () => pending.resolve(saved))
        await waitForCondition(() => !short.disabled, 'settled save')
        expect(short.value).toBe(saved.date_format_short)
        expect(save.disabled).toBe(!replaced)
        expect(lastClient.getQueryData(queryKeys.auth.appSettings())).toEqual(latest)
        if (replaced) {
            expect(pushToast).not.toHaveBeenCalled()
            expect(panel.textContent).toContain('adminSystemSettings.regional.superseded')
            expect(document.activeElement).toBe(save)
            await act(async () => panel.querySelector<HTMLButtonElement>('form [role="status"] button')!.click())
            expect(short.value).toBe(latest.date_format_short)
            expect(save.disabled).toBe(true)
        } else {
            expect(pushToast).toHaveBeenCalledWith('adminSystemSettings.regional.updated', 'success')
            expect(panel.textContent).not.toContain('adminSystemSettings.regional.superseded')
        }
        expect(document.activeElement).toBe(short)
    })

    it('clears edits confirmed by a refresh after the save response was lost', async () => {
        const panel = activePanel(await render('/admin/system-settings'))
        const short = panel.querySelector('select')!
        const save = panel.querySelector<HTMLButtonElement>('button[type="submit"]')!
        change(short, 'dd/MM/yyyy')
        const pending = Promise.withResolvers<AppSettings>()
        vi.mocked(updateAppSettings).mockReturnValueOnce(pending.promise)
        await act(async () => save.click())
        await waitForCondition(() => short.disabled && save.form?.getAttribute('aria-busy') === 'true', 'saving')
        expect(save.textContent).toContain('common.saving')
        await act(async () => pending.reject(new Error('response lost')))
        await waitForCondition(() => !!panel.querySelector('[role="alert"]'), 'persistent save error')
        expect(short.value).toBe('dd/MM/yyyy')
        vi.mocked(fetchAppSettings).mockResolvedValueOnce({ ...settings, date_format_short: 'dd/MM/yyyy' })
        await act(async () => lastClient.refetchQueries({ queryKey: queryKeys.auth.appSettings() }))
        await waitForCondition(() => save.disabled && !short.disabled, 'refresh confirmed the save')
        expect(panel.querySelector('[role="alert"]')).toBeNull()
        await act(async () => lastClient.refetchQueries({ queryKey: queryKeys.auth.appSettings() }))
        await waitForCondition(() => short.value === settings.date_format_short, 'subsequent server change')
        expect(updateAppSettings).toHaveBeenCalledOnce()
    })
})

describe('the Functions tab', () => {
    const flag = (overrides: Record<string, unknown> = {}) => ({
        id: 1, name: 'supplementary_energy_data_enabled', description: 'Energy data', enabled: true,
        follows_default: false, controlled_by_env: false, updated_at: '2026-10-12T00:00:00Z', ...overrides,
    })
    const switchOf = (container: Element) => container.querySelector<HTMLInputElement>('input[type="checkbox"]')!

    async function renderFeatures(flags: unknown[]) {
        flagApi.fetchFeatureFlags.mockResolvedValue(flags)
        const container = await render('/admin/system-settings?tab=features')
        await waitForCondition(() => !!switchOf(container), 'feature switches')
        return container
    }

    it('says that a flag follows the instance default, and leaves the switch usable', async () => {
        const container = await renderFeatures([flag({ follows_default: true })])

        expect(container.textContent).toContain('features.followsDefault')
        expect(container.textContent).not.toContain('features.controlledByEnv')
        expect(switchOf(container).disabled).toBe(false)
    })

    it('explains a flag the server environment decides, and does not offer a switch that has no effect', async () => {
        const container = await renderFeatures([flag({ follows_default: true, controlled_by_env: true })])

        expect(container.textContent).toContain('features.controlledByEnv:FEATURE_SUPPLEMENTARY_ENERGY_DATA_ENABLED')
        expect(container.textContent).not.toContain('features.followsDefault')
        expect(switchOf(container).disabled).toBe(true)
    })

    it('uses localized descriptions for all built-ins and preserves unknown flags', async () => {
        const descriptions = {
            analytics_tokens_enabled: 'analyticsTokens',
            feasibility_calculator_enabled: 'feasibilityCalculator',
            live_energy_data_enabled: 'liveEnergyData',
            mcp_server_enabled: 'mcpServer',
            participant_geocoding_enabled: 'geocoding',
            price_feed_enabled: 'priceFeed',
            supplementary_energy_data_enabled: 'supplementaryEnergyData',
            zev_self_registration_enabled: 'selfRegistration',
        }
        const flags = Object.keys(descriptions).map((name, id) => flag({ id, name, description: 'Registry text' }))
        const container = await renderFeatures([...flags, flag({ id: 9, name: 'custom', description: 'Custom description' })])
        expect(container.textContent).not.toContain('Registry text')
        const rows = Array.from(container.querySelectorAll('tbody tr'))
        expect(rows.map(row => row.children[1].textContent))
            .toEqual([...Object.values(descriptions).map(key => `features.${key}`), 'Custom description'])
        for (const row of rows) {
            expect(switchOf(row).getAttribute('aria-label')).toBe(row.children[0].textContent)
            expect(switchOf(row).getAttribute('aria-describedby')).toBe(row.children[1].id)
        }
    })

    it('invalidates dependent queries after a flag toggle', async () => {
        flagApi.updateFeatureFlag.mockResolvedValue(flag({ enabled: false }))
        const container = await renderFeatures([flag()])
        const invalidate = vi.spyOn(lastClient, 'invalidateQueries')

        await act(async () => { switchOf(container).click() })
        await waitForCondition(() => invalidate.mock.calls.length > 0, 'feature invalidation')

        const keys = invalidate.mock.calls.map(([filters]) => JSON.stringify(filters?.queryKey))
        for (const expected of [
            ['auth', 'feature-flags'], ['auth', 'system-health'], ['metering', 'supplementary-eligible'],
            ['metering', 'supplementary-sources'], ['metering', 'points'],
            ['feasibility', 'enabled'], ['live', 'enabled'],
            ['zev', 'building-map-tiles'], ['auth', 'credentials'], ['auth', 'all-credentials'],
        ]) {
            expect(keys, expected.join('/')).toContain(JSON.stringify(expected))
        }
    })
})

describe('local installation statistics', () => {
    const payload: InstallationStatisticsPreview = {
        schema_version: 1, installation_id: 'preview-installation', report_id: 'preview-report',
        release_version: '1.32.0', zevs_total: 3, zevs_enabled: 2,
        participations_total: 47, participations_current: 39,
    }
    const preview = vi.mocked(fetchInstallationStatisticsPreview)
    const queryKey = queryKeys.auth.installationStatisticsPreview()

    beforeEach(() => { preview.mockReset() })
    afterEach(() => { onlineManager.setOnline(true) })

    async function renderPreview() {
        const container = await render('/admin/system-settings?tab=privacy')
        const details = activePanel(container).querySelector<HTMLDetailsElement>('[aria-labelledby="installation-statistics-title"] details')!
        const toggle = () => act(() => {
            details.open = !details.open
            details.dispatchEvent(new Event('toggle'))
        })
        return { details, toggle }
    }

    it('loads on demand, retries a failed preview and drops it on close', async () => {
        preview.mockRejectedValueOnce(new Error('unavailable')).mockResolvedValueOnce(payload)
        const { details, toggle } = await renderPreview()
        expect(preview).not.toHaveBeenCalled()
        expect(details.closest('form')).toBeNull()
        toggle()
        await waitForCondition(() => !!details.querySelector('[role="alert"]'), 'preview load error')
        expect(details.textContent).toContain('adminSystemSettings.installationStatistics.loadError')
        await act(async () => details.querySelector<HTMLButtonElement>('[role="alert"] button')!.click())
        await waitForCondition(() => !!details.querySelector('code'), 'statistics')
        expect(preview).toHaveBeenCalledTimes(2)
        expect(JSON.parse(details.querySelector('code')!.textContent!)).toEqual(payload)
        expect(Array.from(details.querySelectorAll('.stat-figure'), n => n.textContent)).toEqual(['3', '2', '47', '39'])
        expect(details.querySelector('button, input, select, textarea, a')).toBeNull()
        toggle()
        expect(details.querySelector('code')).toBeNull()
        await waitForCondition(() => !lastClient.getQueryCache().find({ queryKey }), 'discard preview')
    })

    it('explains an offline pause and resumes on reconnect only while open', async () => {
        preview.mockResolvedValue(payload)
        const { details, toggle } = await renderPreview()
        onlineManager.setOnline(false)
        toggle()
        expect(details.querySelector('[role="status"]')?.textContent).toContain('installationStatistics.offline')
        expect(preview).not.toHaveBeenCalled()
        await act(async () => { onlineManager.setOnline(true) })
        await waitForCondition(() => !!details.querySelector('code'), 'preview after reconnect')
        toggle()
        await waitForCondition(() => !lastClient.getQueryCache().find({ queryKey }), 'discard preview')
        onlineManager.setOnline(false)
        toggle()
        toggle()
        await act(async () => { onlineManager.setOnline(true) })
        expect(preview).toHaveBeenCalledTimes(1)
    })

    it('aborts a pending preview and ignores its late response after reopening', async () => {
        const pending = Promise.withResolvers<InstallationStatisticsPreview>()
        const fresh = { ...payload, zevs_total: 4 }
        preview.mockReturnValueOnce(pending.promise).mockResolvedValueOnce(fresh)
        const { details, toggle } = await renderPreview()
        toggle()
        const [signal] = preview.mock.calls[0]
        expect(signal.aborted).toBe(false)
        toggle()
        expect(signal.aborted).toBe(true)
        toggle()
        await waitForCondition(() => !!details.querySelector('code'), 'fresh preview')
        await act(async () => { pending.resolve(payload) })
        expect(JSON.parse(details.querySelector('code')!.textContent!)).toEqual(fresh)
        expect(lastClient.getQueryData(queryKey)).toEqual(fresh)
    })
})
