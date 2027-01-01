import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryRouter, RouterProvider, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { resolveAccountTab } from '../src/features/account/accountTabs'
import { queryKeys } from '../src/lib/api/queryKeys'
import { AccountProfilePage } from '../src/pages/AccountProfilePage'

const auth = vi.hoisted(() => ({ isImpersonating: false }))

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/auth', () => ({
    useAuth: () => ({ user: { must_change_password: false }, isImpersonating: auth.isImpersonating }),
}))
// SessionsCard owns its impersonation guard. Render it with cached MFA status.
vi.mock('../src/lib/appSettings', () => ({ useAppSettings: () => ({ settings: {} }) }))
vi.mock('../src/features/account/TeamsSection', () => ({ TeamsSection: () => createElement('div', null, 'teams-card') }))
vi.mock('../src/features/account/ProfileCard', () => ({ ProfileCard: () => createElement('div', null, 'profile-card') }))
vi.mock('../src/features/account/PasswordCard', () => ({ PasswordCard: () => createElement('button', null, 'password-card') }))
vi.mock('../src/features/account/LinkedAccountsCard', () => ({
    LinkedAccountsCard: ({ readOnly }: { readOnly: boolean }) => createElement('div', null,
        createElement('button', { disabled: readOnly }, 'linked-card'),
        createElement('button', null, 'retry')),
}))
vi.mock('../src/features/account/TwoFactorSection', () => ({ TwoFactorSection: ({ readOnly }: { readOnly: boolean }) => createElement('button', { disabled: readOnly }, 'two-factor-card') }))
vi.mock('../src/features/account/TokensSection', () => ({ TokensSection: () => createElement('div', null, 'tokens-card') }))

const params = (query: string) => new URLSearchParams(query)

describe('resolveAccountTab', () => {
    it('opens Profile by default', () => {
        expect(resolveAccountTab(params(''))).toBe('profile')
    })

    it('honours an explicit valid tab', () => {
        expect(resolveAccountTab(params('tab=tokens'))).toBe('tokens')
        expect(resolveAccountTab(params('tab=security'))).toBe('security')
    })

    it('still opens the tab that used to be called API keys', () => {
        expect(resolveAccountTab(params('tab=api-keys'))).toBe('tokens')
    })

    it('falls back for an unknown tab rather than showing an empty page', () => {
        expect(resolveAccountTab(params('tab=bogus'))).toBe('profile')
    })

    it('opens Security when returning from an OAuth link attempt', () => {
        expect(resolveAccountTab(params('oauth_linked=true'))).toBe('security')
        expect(resolveAccountTab(params('oauth_error=already_linked_other'))).toBe('security')
    })

    it('no longer has an Energy data tab: that link lands where an unknown tab does', () => {
        expect(resolveAccountTab(params('tab=energy-data'))).toBe('profile')
    })
})

function RoutedPage() {
    const location = useLocation()
    return createElement('div', null,
        createElement('output', null, location.pathname + location.search + location.hash),
        createElement(AccountProfilePage),
    )
}

const cleanups: (() => void)[] = []
afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => cleanup())
    auth.isImpersonating = false
})

async function render(url: string) {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    client.setQueryDefaults(queryKeys.auth.mfa(), { staleTime: Infinity })
    client.setQueryData(queryKeys.auth.mfa(), {
        passkeys: [], session_verification: { password: true, passkey: false },
    })
    cleanups.push(() => { act(() => root.unmount()); client.clear(); container.remove() })
    await act(async () => root.render(
        createElement(QueryClientProvider, { client },
            createElement(MantineProvider, null,
                createElement(RouterProvider, { router: createMemoryRouter([{ path: '*', Component: RoutedPage }], { initialEntries: [url] }) }))),
    ))
    return container
}

const tab = (container: Element, value: string) =>
    Array.from(container.querySelectorAll<HTMLButtonElement>('[role="tab"]'))
        .find((button) => button.textContent === `account.tabs.${value}`)!

/** Panels stay mounted but hidden; the visible one is the active tab's. */
function visibleText(container: Element) {
    const active = container.querySelector('[role="tab"][data-active]')!
    return container.ownerDocument.getElementById(active.getAttribute('aria-controls')!)!.textContent
}

describe('account page tabs', () => {
    it('opens team management without requiring a community', async () => {
        expect(visibleText(await render('/account?tab=teams'))).toContain('teams-card')
    })

    it.each([true, false])('restricts security only during impersonation (%s)', async (isImpersonating) => {
        auth.isImpersonating = isImpersonating
        const container = await render('/account?tab=security')

        const security = container.querySelector<HTMLFieldSetElement>('fieldset[aria-label="account.tabs.security"]')!
        const controls = Array.from(security.querySelectorAll('button'))
        const disabled = (label: string) => controls.find(button => button.textContent === label)?.matches(':disabled')
        expect(disabled('retry')).toBe(false)
        expect(security.textContent?.includes('account.sessions.title')).toBe(!isImpersonating)
        expect(disabled('account.sessions.inspect')).toBe(isImpersonating ? undefined : false)
        for (const card of ['password-card', 'linked-card', 'two-factor-card']) {
            expect(disabled(card)).toBe(isImpersonating)
        }
        expect(security.textContent).not.toContain('profile-card')
        expect(container.querySelector('[role="status"]')?.textContent ?? '').toBe(
            isImpersonating ? 'account.impersonationRestrictions' : '',
        )
    })

    it('renders the standard tab strip with four tabs', async () => {
        const container = await render('/account')

        expect(container.querySelector('.app-tabs')).not.toBeNull()
        expect(container.querySelectorAll('[role="tab"]')).toHaveLength(4)
        expect(tab(container, 'profile').hasAttribute('data-active')).toBe(true)
        expect(visibleText(container)).toContain('profile-card')
        expect(visibleText(container)).not.toContain('password-card')
    })

    it('groups the ways to sign in under Security', async () => {
        const container = await render('/account?tab=security')

        const text = visibleText(container)
        expect(text).toContain('password-card')
        expect(text).toContain('linked-card')
        expect(text).toContain('two-factor-card')
        expect(text).not.toContain('tokens-card')
    })

    it('shows tokens and keys on their own tab, also for the old ?tab=api-keys link', async () => {
        expect(visibleText(await render('/account?tab=tokens'))).toContain('tokens-card')
        expect(visibleText(await render('/account?tab=api-keys'))).toContain('tokens-card')
    })

    it('switches tabs and records the choice in the URL', async () => {
        const container = await render('/account?source=bookmark#security')

        await act(async () => { tab(container, 'security').click() })

        expect(container.querySelector('output')?.textContent).toBe('/account?source=bookmark&tab=security#security')
        expect(visibleText(container)).toContain('two-factor-card')
    })

    it('keeps every panel mounted, so one-time secrets survive a tab switch', async () => {
        // Recovery codes and a new token or key are shown once, in component state.
        const container = await render('/account?tab=security')

        expect(container.textContent).toContain('two-factor-card')
        expect(container.textContent).toContain('tokens-card')
    })
})
