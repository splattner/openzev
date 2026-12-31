import MockAdapter from 'axios-mock-adapter'
import { act, createElement, StrictMode } from 'react'
import { useLocation } from 'react-router-dom'
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest'
import { AppRoutes } from '../src/components/AppRoutes'
import i18n, { i18nReady } from '../src/i18n'
import { api } from '../src/lib/api/client'
import { queryKeys } from '../src/lib/api/queryKeys'
import { AppSettingsProvider } from '../src/lib/appSettings'
import { AuthProvider, useAuth } from '../src/lib/auth'
import { useManagedZev } from '../src/lib/managedZev'
import { rememberOAuthDestination } from '../src/lib/signInDestination'
import { ToastProvider } from '../src/lib/toast'
import { renderWithDataRouter, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('../src/lib/webauthn', async importOriginal => ({
    ...await importOriginal<typeof import('../src/lib/webauthn')>(),
    isPasskeySupported: () => true,
    getPasskey: async () => ({}),
}))
vi.mock('../src/pages/HomePage', () => ({ HomePage: Destination }))
vi.mock('../src/components/Layout', async () => ({ Layout: (await import('react-router-dom')).Outlet }))
function Destination() {
    const { pathname, search } = useLocation()
    const { logout } = useAuth()
    return createElement('output', { onClick: logout }, pathname + search)
}
vi.mock('../src/pages/DocumentsPage', () => ({ DocumentsPage: Destination }))
vi.mock('../src/pages/AccountProfilePage', () => ({ AccountProfilePage: Destination }))
vi.mock('../src/pages/MeteringChartPage', () => ({
    MeteringChartPage: () => {
        const { selectedZevId } = useManagedZev()
        const { pathname, search } = useLocation()
        return createElement('output', null, `${selectedZevId} ${pathname}${search}`)
    },
}))

const dates = 'period_start=2026-03-22&period_end=2026-04-04'
const cleanups: Array<() => void> = []
let mock: MockAdapter

beforeAll(async () => {
    await i18nReady
    await i18n.changeLanguage('en')
})

beforeEach(() => {
    // Any other request, such as saving community B as the preference, fails the test.
    mock = new MockAdapter(api, { onNoMatch: 'throwException' })
    cleanups.push(() => mock.restore())
    mock.onGet('/auth/me/').reply(401)
    mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'masked' })
    mock.onPost('/auth/token/refresh/').reply(401)
    mock.onGet('/auth/registration-enabled/').reply(200, { enabled: false })
    mock.onGet('/auth/oauth/providers/').reply(200, [])
    mock.onGet('/auth/me/mfa/').reply(200, { totp: null, passkeys: [], recovery_codes_remaining: 0, required: false, grace_until: null })
    mock.onGet('/zev/zevs/').reply(200, { count: 2, next: null, previous: null, results: [{ id: 'a', name: 'A' }, { id: 'b', name: 'B' }] })
})

afterEach(() => cleanups.splice(0).reverse().forEach(cleanup => cleanup()))

function signIn(id = 1) {
    mock.onGet('/auth/me/').reply(200, {
        id, role: 'user', email: 'manager@example.com', must_change_password: false, preferred_zev: 'a',
        memberships: ['a', 'b'].map(zev => ({ zev, zev_name: zev.toUpperCase(), access: 'manager', participants: [] })),
    })
}

const open = (path: string) => renderWithDataRouter(
    createElement(AuthProvider, null, createElement(ToastProvider, null, createElement(AppRoutes))), cleanups, [path],
)

async function expectCommunityB(container: HTMLElement) {
    await waitForCondition(() => !!container.querySelector('output'), 'Data Quality', 5000)
    expect(container.querySelector('output')?.textContent).toBe(`b /metering/quality?${dates}`)
    expect(mock.history.patch).toHaveLength(0)
}

async function submitPassword(container: HTMLElement) {
    await waitForCondition(() => !!container.querySelector('input[name="password"]'), 'sign-in form')
    act(() => {
        setInputValue(container.querySelector<HTMLInputElement>('input[name="email"]')!, 'manager@example.com')
        setInputValue(container.querySelector<HTMLInputElement>('input[name="password"]')!, 'a-password')
    })
    await act(async () => {
        container.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    })
}

it.each([
    `/metering/quality?zev=b&${dates}`,
    `/metering/quality?${dates}&zev=b`,
    '/me/documents',
    '/account?tab=teams',
])('opens %s after a password sign-in', async link => {
    const { container } = await open(link)
    mock.onPost('/auth/token/').reply(() => {
        signIn()
        return [200, {}]
    })
    await submitPassword(container)
    if (link.startsWith('/metering')) await expectCommunityB(container)
    else await waitForCondition(() => container.querySelector('output')?.textContent === link, 'email destination')
})

it('keeps Teams through the second factor', async () => {
    const { container } = await open('/account?tab=teams')
    mock.onPost('/auth/token/').reply(200, { mfa_required: true, mfa_token: 'challenge', methods: ['totp'] })
    mock.onPost('/auth/token/mfa/').reply(() => {
        signIn()
        return [200, {}]
    })
    await submitPassword(container)
    await waitForCondition(() => !!container.querySelector('[autocomplete="one-time-code"]'), 'MFA form')
    act(() => setInputValue(container.querySelector<HTMLInputElement>('[autocomplete="one-time-code"]')!, '123456'))
    await act(async () => {
        container.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    })
    await waitForCondition(() => container.querySelector('output')?.textContent === '/account?tab=teams', 'Teams')
})

it.each([`/metering/quality?zev=b&${dates}`, '/me/documents', '/account?tab=teams'])('opens %s after OAuth', async link => {
    rememberOAuthDestination(link)
    mock.onPost('/auth/oauth/token-exchange/').reply(() => {
        signIn()
        return [200, {}]
    })
    const { container } = await open('/oauth/callback?code=once')
    if (link.startsWith('/metering')) await expectCommunityB(container)
    else await waitForCondition(() => container.querySelector('output')?.textContent === link, 'email destination')
})

it.each(['password', 'OAuth'])('requires first password setup before opening Teams after %s sign-in', async method => {
    const link = '/account?tab=teams'
    const oauth = method === 'OAuth'
    if (oauth) rememberOAuthDestination(link)
    mock.onPost(oauth ? '/auth/oauth/token-exchange/' : '/auth/token/').reply(() => {
        mock.onGet('/auth/me/').reply(200, { id: 1, role: 'user', must_change_password: true })
        return [200, {}]
    })
    const { container, router } = await open(oauth ? '/oauth/callback?code=once' : link)
    if (!oauth) await submitPassword(container)
    await waitForCondition(() => !!container.querySelector('input[autocomplete="new-password"]'), 'initial password')
    expect(router.state.location.pathname).toBe('/account')
    expect(router.state.location.search).toBe('')
    expect(container.querySelector('output')).toBeNull()
    expect(mock.history.get.some(request => request.url === '/zev/zevs/')).toBe(false)
})

it('settles the outgoing session before exchanging an OAuth code for the Teams link', async () => {
    const boot = Promise.withResolvers<[number, object]>()
    mock.onGet('/auth/me/').reply(() => boot.promise)
    mock.onPost('/auth/oauth/token-exchange/').reply(() => {
        signIn()
        return [200, {}]
    })
    rememberOAuthDestination('/account?tab=teams')
    const { container } = await open('/oauth/callback?code=once')
    await waitForCondition(() => !!container.querySelector('[role=status]'), 'OAuth callback')
    expect(mock.history.post).toHaveLength(0)
    await act(async () => boot.resolve([401, {}]))
    await waitForCondition(() => container.querySelector('output')?.textContent === '/account?tab=teams', 'Teams')
    expect(mock.history.post.map(request => request.url)).toEqual(['/auth/token/refresh/', '/auth/oauth/token-exchange/'])
})

it('discards pending admin settings when OAuth changes accounts', async () => {
    const exchange = Promise.withResolvers<[number, object]>()
    const outgoing = Promise.withResolvers<[number, object]>()
    const incoming = { date_format_short: 'dd.MM.yyyy' }
    mock.onGet('/auth/me/').reply(200, { id: 9, role: 'admin', must_change_password: false })
    mock.onGet('/auth/app-settings/').replyOnce(() => outgoing.promise)
    mock.onGet('/auth/app-settings/').reply(200, incoming)
    mock.onPost('/auth/oauth/token-exchange/').reply(() => exchange.promise)
    rememberOAuthDestination('/me/documents')
    const app = createElement(ToastProvider, null, createElement(AppRoutes))
    const { container, client } = await renderWithDataRouter(
        createElement(AuthProvider, null, createElement(AppSettingsProvider, null, app)), cleanups, ['/oauth/callback?code=once'],
    )
    const key = queryKeys.auth.appSettings()
    const settingsRequests = () => mock.history.get.filter(request => request.url === '/auth/app-settings/')
    await waitForCondition(() => settingsRequests().length === 1 && mock.history.post.length === 1, 'admin settings')
    signIn(2)
    await act(async () => exchange.resolve([200, {}]))
    await waitForCondition(() => container.querySelector('output')?.textContent === '/me/documents', 'Documents')
    await waitForCondition(() => !!client.getQueryData(key), 'incoming settings')
    await act(async () => outgoing.resolve([200, { ...incoming, mfa_required: true }]))
    expect(settingsRequests()).toHaveLength(2)
    expect(client.getQueryData(key)).toEqual(incoming)
})

it('consumes the destination even when the next account uses Back after logout', async () => {
    const { container, router } = await open('/me/documents')
    mock.onPost('/auth/token/').reply(() => {
        signIn()
        return [200, {}]
    })
    await submitPassword(container)
    mock.onPost('/auth/logout/').reply(200)
    await waitForCondition(() => container.querySelector('output')?.textContent === '/me/documents', 'Documents')
    rememberOAuthDestination(`/metering/quality?zev=b&${dates}`)
    await act(async () => container.querySelector('output')!.click())
    await waitForCondition(() => router.state.location.pathname === '/login', 'logout')
    expect(sessionStorage.getItem('openzev.oauth.destination')).toBeNull()
    expect(router.state.location.state?.destination).toBeUndefined()
    await act(async () => { await router.navigate(-1) })
    expect(router.state.location.state?.destination).toBeUndefined()
    mock.onPost('/auth/token/').reply(() => {
        signIn(2)
        return [200, {}]
    })
    await submitPassword(container)
    await waitForCondition(() => container.querySelector('output')?.textContent === '/', 'home')
})

it('returns from Forgot password and signs in with a passkey for Teams', async () => {
    const { container } = await open('/account?tab=teams')
    await waitForCondition(() => !!container.querySelector('a[href="/forgot-password"]'), 'Forgot password')
    await act(async () => container.querySelector<HTMLAnchorElement>('a[href="/forgot-password"]')!.click())
    await waitForCondition(() => !!container.querySelector('a[href="/login"]'), 'Back to sign-in')
    await act(async () => container.querySelector<HTMLAnchorElement>('a[href="/login"]')!.click())
    mock.onPost('/auth/passkeys/authenticate/begin/').reply(200, {})
    mock.onPost('/auth/passkeys/authenticate/complete/').reply(() => {
        signIn()
        return [200, {}]
    })
    const passkey = () => Array.from(container.querySelectorAll('button')).find(button => button.textContent === i18n.t('auth.passkey.signIn'))
    await waitForCondition(() => !!passkey(), 'passkey')
    await act(async () => passkey()!.click())
    await waitForCondition(() => container.querySelector('output')?.textContent === '/account?tab=teams', 'Teams')
})

it.each([true, false])('keeps the destination on OAuth error in StrictMode (stored: %s)', async stored => {
    const link = '/me/documents'
    if (stored) rememberOAuthDestination(link)
    const { container, router } = await renderWithDataRouter(createElement(StrictMode, null,
        createElement(AuthProvider, null, createElement(ToastProvider, null, createElement(AppRoutes)))), cleanups, ['/login'])
    await waitForCondition(() => !!container.querySelector('form'), 'login')
    await act(async () => { await router.navigate('/login?oauth_error=invalid_state', { state: stored ? null : { destination: link } }) })
    await waitForCondition(() => !router.state.location.search, 'OAuth error cleanup')
    expect(router.state.location.state).toEqual({ destination: link })
    expect(sessionStorage.getItem('openzev.oauth.destination')).toBeNull()
})

it('allows a return to login if the boot identity check stalls', async () => {
    const boot = Promise.withResolvers<[number, object]>()
    mock.onGet('/auth/me/').reply(() => boot.promise)
    rememberOAuthDestination('/me/documents')
    vi.useFakeTimers()
    try {
        const { container, router } = await open('/oauth/callback?code=once')
        await act(async () => { await vi.advanceTimersByTimeAsync(15_000) })
        await act(async () => container.querySelector<HTMLAnchorElement>('a[href="/login"]')!.click())
        expect(router.state.location.state).toEqual({ destination: '/me/documents' })
        vi.useRealTimers()
        mock.onPost('/auth/token/').reply(() => {
            signIn()
            return [200, {}]
        })
        await submitPassword(container)
        await waitForCondition(() => container.querySelector('output')?.textContent === '/me/documents', 'Documents')
        await act(async () => boot.resolve([200, { id: 2 }]))
        expect(container.querySelector('output')?.textContent).toBe('/me/documents')
        expect(mock.history.post.some(request => request.url === '/auth/oauth/token-exchange/')).toBe(false)
    } finally {
        vi.useRealTimers()
    }
})
