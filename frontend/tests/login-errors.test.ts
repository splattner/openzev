import { linkPage } from './helpers/link'
import MockAdapter from 'axios-mock-adapter'
import { act, createElement } from 'react'
import { Route, Routes } from 'react-router-dom'
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest'
import i18n, { i18nReady } from '../src/i18n'
import { api } from '../src/lib/api/client'
import { ProtectedRoute } from '../src/components/ProtectedRoute'
import { AuthProvider, useAuth } from '../src/lib/auth'
import { ToastProvider } from '../src/lib/toast'
import { ConfirmEmailChangePage } from '../src/pages/ConfirmEmailChangePage'
import { OAuthCallbackPage } from '../src/pages/OAuthCallbackPage'
import { LoginPage } from '../src/pages/LoginPage'
import { MagicSignInPage } from '../src/pages/MagicSignInPage'
import { ParticipantOnboardingPage } from '../src/pages/ParticipantOnboardingPage'
import { renderWithDataRouter, renderWithProviders, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

const cleanups: Array<() => void> = []

beforeAll(async () => {
    await i18nReady
})

beforeEach(async () => {
    await i18n.changeLanguage('de')
})

afterEach(async () => {
    cleanups.splice(0).reverse().forEach((cleanup) => cleanup())
    vi.unstubAllGlobals()
    localStorage.removeItem('openzev.sessionVersion')
    await i18n.changeLanguage('en')
})

function mockSignedOutSession() {
    const mock = new MockAdapter(api, { onNoMatch: 'throwException' })
    cleanups.push(() => mock.restore())
    mock.onGet('/auth/me/').reply(401)
    mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'masked' })
    mock.onPost('/auth/token/refresh/').reply(401)
    return mock
}

async function mountLogin(providers: { name: string; display_name: string }[] = []) {
    const mock = mockSignedOutSession()
    mock.onGet('/auth/registration-enabled/').reply(200, { enabled: false })
    mock.onGet('/auth/oauth/providers/').reply(200, providers)
    const { container } = await renderWithProviders(
        createElement(AuthProvider, null, createElement(ToastProvider, null, createElement(LoginPage))), cleanups,
    )
    return { container, mock }
}

it('offers retry when the sign-in providers fail to load and keeps the typed address', async () => {
    const mock = mockSignedOutSession()
    mock.onGet('/auth/registration-enabled/').reply(200, { enabled: false })
    mock.onGet('/auth/oauth/providers/').replyOnce(503)
    mock.onGet('/auth/oauth/providers/').reply(200, [{ id: 1, name: 'test', display_name: 'Test ID', enabled: true }])
    const { container } = await renderWithProviders(
        createElement(AuthProvider, null, createElement(ToastProvider, null, createElement(LoginPage))), cleanups,
    )
    await waitForCondition(() => !!container.querySelector('[role="alert"] button'), 'provider retry')
    const email = container.querySelector<HTMLInputElement>('input[name="email"]')!
    act(() => setInputValue(email, 'test@example.com'))
    await act(async () => container.querySelector<HTMLButtonElement>('[role="alert"] button')!.click())
    await waitForCondition(() => !!container.textContent?.includes('Test ID'), 'provider button')
    expect(email.value).toBe('test@example.com')
    expect(mock.history.post.some(request => request.url === '/auth/token/')).toBe(false)
})

async function submit(container: HTMLElement) {
    await act(async () => {
        container.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    })
}

async function submitPassword(container: HTMLElement) {
    act(() => {
        setInputValue(container.querySelector<HTMLInputElement>('input[name="email"]')!, 'user@example.com')
        setInputValue(container.querySelector<HTMLInputElement>('input[name="password"]')!, 'a-password')
    })
    await submit(container)
}

it('re-enables sign-in when Back restores the page from the OAuth provider', async () => {
    const { container, mock } = await mountLogin([{ name: 'example', display_name: 'Example' }])
    mock.onPost('/auth/oauth/login/example/').reply(200, { redirect_url: '#provider' })
    const originalUrl = window.location.href
    cleanups.push(() => window.history.replaceState(null, '', originalUrl))
    const providerButton = () => Array.from(container.querySelectorAll('button'))
        .find(button => button.textContent === i18n.t('auth.oauth.loginWith', { provider: 'Example' }))
    await waitForCondition(() => !!providerButton(), 'OAuth provider')
    const provider = providerButton()!
    const password = container.querySelector<HTMLButtonElement>('form button[type="submit"]')!
    await act(async () => provider.click())
    expect(provider.disabled).toBe(true)
    expect(password.disabled).toBe(true)
    act(() => { window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })) })
    expect(provider.disabled).toBe(false)
    expect(password.disabled).toBe(false)
})

it('returns to a usable password form after another tab replaces a failed profile load', async () => {
    const { container, mock } = await mountLogin()
    mock.onPost('/auth/token/').reply(200, {})
    mock.onGet('/auth/me/').reply(503)
    await submitPassword(container)
    expect(container.textContent).toContain(i18n.t('apiErrors.profileAfterSignIn'))
    localStorage.setItem('openzev.sessionVersion', '2')
    await act(async () => container.querySelector<HTMLButtonElement>('[role="alert"] button')!.click())
    expect(container.textContent).toContain(i18n.t('auth.oauth.errors.invalid_state'))
    const back = Array.from(container.querySelectorAll('button')).find(b => b.textContent === i18n.t('auth.oauth.backToLogin'))!
    act(() => back.click())
    expect(container.querySelector<HTMLInputElement>('[name="password"]')?.value).toBe('')
    expect(container.querySelector<HTMLButtonElement>('form button[type="submit"]')?.disabled).toBe(false)
    expect(mock.history.post.filter(request => request.url === '/auth/token/')).toHaveLength(1)
})

it('displays a translated throttle notice after the MFA form receives a 429', async () => {
    const { container, mock } = await mountLogin()
    mock.onPost('/auth/token/').reply(200, { mfa_required: true, mfa_token: 'signed', methods: ['totp', 'recovery_code'] })
    mock.onPost('/auth/token/mfa/').reply(429, {
        code: 'throttled', detail: 'Request was throttled.', params: { wait_seconds: 30 },
    }, { 'Retry-After': '30' })
    await submitPassword(container)
    await waitForCondition(() => !!container.querySelector('[autocomplete="one-time-code"]'), 'MFA form')
    act(() => setInputValue(container.querySelector<HTMLInputElement>('[autocomplete="one-time-code"]')!, '123456'))
    await submit(container)
    await waitForCondition(() => !!container.querySelector('[role="alert"]'), 'MFA error')
    expect(container.querySelector('[role="alert"]')?.textContent)
        .toBe('Zu viele Anfragen. Versuchen Sie es in 30\u00a0s erneut.')
})

it('retries only the profile when password MFA succeeded before a network error', async () => {
    const { container, mock } = await mountLogin()
    mock.onPost('/auth/token/').reply(200, { mfa_required: true, mfa_token: 'signed', methods: ['totp'] })
    mock.onPost('/auth/token/mfa/').reply(200)
    await submitPassword(container)
    mock.onGet('/auth/me/').reply(503)
    act(() => setInputValue(container.querySelector<HTMLInputElement>('[autocomplete="one-time-code"]')!, '123456'))
    await submit(container)
    expect(container.querySelector('[autocomplete="one-time-code"]')).toBeNull()
    expect(container.textContent).toContain(i18n.t('apiErrors.profileAfterSignIn'))
    const profileRequests = () => mock.history.get.filter(request => request.url === '/auth/me/').length
    const beforeRetry = profileRequests()
    mock.onGet('/auth/me/').reply(200, { id: 1 })
    await act(async () => container.querySelector<HTMLButtonElement>('[role="alert"] button')!.click())
    expect(mock.history.post.filter(request => request.url === '/auth/token/mfa/')).toHaveLength(1)
    expect(profileRequests()).toBe(beforeRetry + 1)
})

const unreadable = { code: 'totp_unavailable', detail: 'Authenticator codes cannot be checked right now.' }

it('explains an unreadable authenticator and takes a recovery code on the same challenge', async () => {
    const { container, mock } = await mountLogin()
    mock.onPost('/auth/token/').reply(200, { mfa_required: true, mfa_token: 'signed', methods: ['totp', 'recovery_code'] })
    mock.onPost('/auth/token/mfa/').replyOnce(503, unreadable)
    mock.onPost('/auth/token/mfa/').reply(200, { detail: 'Login successful.' })
    await submitPassword(container)
    await waitForCondition(() => !!container.querySelector('[autocomplete="one-time-code"]'), 'MFA form')
    act(() => setInputValue(container.querySelector<HTMLInputElement>('[autocomplete="one-time-code"]')!, '123456'))
    await submit(container)
    await waitForCondition(() => !!container.querySelector('[role="alert"]'), 'unreadable authenticator')
    expect(container.querySelector('[role="alert"]')?.textContent).toBe(i18n.t('auth.mfa.totpUnavailable'))

    const useRecoveryCode = Array.from(container.querySelectorAll('button'))
        .find((button) => button.textContent === i18n.t('auth.mfa.useRecoveryCodeInstead'))!
    act(() => useRecoveryCode.click())
    expect(container.querySelector('[role="alert"]')).toBeNull()
    const recovery = container.querySelector<HTMLInputElement>('form input')!
    act(() => setInputValue(recovery, '01abc-12345-def67-89abc'))
    mock.onGet('/auth/me/').reply(200, { must_change_password: false })
    await submit(container)
    expect(mock.history.post.filter(({ url }) => url === '/auth/token/mfa/').map(({ data }) => JSON.parse(data)))
        .toEqual([{ mfa_token: 'signed', code: '123456' }, { mfa_token: 'signed', code: '01abc-12345-def67-89abc' }])
    expect(container.querySelector('[role="alert"]')).toBeNull()
})

it.each(['active', 'expired', 'switch'])('checks an unconfirmed logout on the sign-in route (%s)', async outcome => {
    const mock = new MockAdapter(api, { onNoMatch: 'throwException' })
    cleanups.push(() => mock.restore())
    mock.onGet('/auth/me/').reply(200, { id: 1, session_context: 'original' })
    mock.onGet('/auth/registration-enabled/').reply(200, { enabled: false })
    mock.onGet('/auth/oauth/providers/').reply(200, [])
    mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'fresh' })
    const exiting = Promise.withResolvers<void>()
    const entering = Promise.withResolvers<void>()
    mock.onPost('/auth/logout/').reply(async () => {
        await exiting.promise
        return [503]
    })
    mock.onPost('/auth/token/').reply(async () => {
        await entering.promise
        return [200, {}]
    })
    function Account() {
        const { logout } = useAuth()
        return createElement('button', { onClick: logout }, 'Exit')
    }
    const routes = createElement(Routes, null,
        createElement(Route, { path: '/', element: createElement(ProtectedRoute, {
            allowUnlinked: true, children: createElement(Account),
        }) }),
        createElement(Route, { path: '/login', element: createElement(LoginPage) }),
    )
    const { container, router } = await renderWithDataRouter(
        createElement(AuthProvider, null, createElement(ToastProvider, null, routes)), cleanups,
    )
    await waitForCondition(() => container.querySelector('button')?.textContent === 'Exit', 'active session')
    await act(async () => container.querySelector('button')!.click())
    expect(container.querySelector('[role="status"]')?.textContent).toBe(i18n.t('nav.signingOut'))
    await act(async () => exiting.resolve())
    expect(container.querySelector('[role="alert"]')?.textContent).toContain(i18n.t('apiErrors.logoutUnconfirmed'))
    expect(router.state.location.pathname).toBe('/login')
    const check = () => container.querySelector<HTMLButtonElement>('[role="alert"] button')!
    if (outcome === 'switch') {
        await submitPassword(container)
        expect(check().disabled).toBe(true)
        await act(async () => entering.resolve())
    } else {
        if (outcome === 'expired') {
            mock.onGet('/auth/me/').reply(401)
            mock.onPost('/auth/token/refresh/').networkErrorOnce().onPost('/auth/token/refresh/').reply(401)
            await act(async () => check().click())
            expect(check().textContent).toBe(i18n.t('nav.checkLogout'))
        }
        await act(async () => check().click())
    }
    expect(container.querySelector('[role="alert"]')).toBeNull()
    expect(mock.history.post.filter(request => request.url === '/auth/logout/')).toHaveLength(1)
    if (outcome === 'expired') {
        expect(container.querySelector('[role="status"]')?.textContent).toBe(i18n.t('nav.signedOut'))
    } else {
        expect(router.state.location.pathname).toBe('/')
        expect(container.querySelector('button')?.textContent).toBe('Exit')
    }
})

it('keeps the password form available after a malformed bootstrap or a CSRF refusal', async () => {
    const { container, mock } = await mountLogin()
    mock.onGet('/auth/csrf/').reply(200, {})
    await submitPassword(container)
    expect(container.querySelector('[role="alert"]')?.textContent).toBe(i18n.t('apiErrors.requestFailed'))
    expect(mock.history.post.some(request => request.url === '/auth/token/')).toBe(false)
    mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'fresh' })
    mock.onPost('/auth/token/').reply(403, { code: 'csrf_failed', detail: 'CSRF check failed.' })
    await submit(container)
    expect(container.querySelector('[role="alert"]')?.textContent).toBe(i18n.t('apiErrors.csrfFailed'))
    expect(container.querySelector<HTMLButtonElement>('button[type="submit"]')?.disabled).toBe(false)
})

it.each(['offline', 'gateway'])('shows a request failure for %s errors', async (failure) => {
    const { container, mock } = await mountLogin()
    const login = mock.onPost('/auth/token/')
    if (failure === 'offline') login.networkError()
    else login.reply(502, '<html>Bad Gateway</html>')
    await submitPassword(container)
    await waitForCondition(() => !!container.querySelector('[role="alert"]'), 'connection error')
    expect(container.querySelector('[role="alert"]')?.textContent)
        .toBe('Die Anfrage ist fehlgeschlagen. Bitte versuchen Sie es erneut.')
})

it.each([
    [400, { non_field_errors: ['Unknown email.'] }],
    [401, { code: 'invalid_credentials', detail: 'Invalid password.' }],
] as const)('keeps password rejection generic on HTTP %s', async (status, data) => {
    const { container, mock } = await mountLogin()
    mock.onPost('/auth/token/').reply(status, data)
    await submitPassword(container)
    await waitForCondition(() => !!container.querySelector('[role="alert"]'), 'password error')
    expect(container.querySelector('[role="alert"]')?.textContent).toBe(i18n.t('auth.invalid'))
})

const links = [
    ['/oauth/callback', '/oauth/callback?code=example', '/auth/oauth/token-exchange/', OAuthCallbackPage],
    ['/signin/:token?', '/signin/example', '/public/magic-link/consume/', MagicSignInPage],
    ['/join/:prefix', '/join/example#s=secret', '/public/onboarding/consume/', ParticipantOnboardingPage],
] as const

const throttle = { code: 'throttled', detail: 'Throttled.', params: { wait_seconds: 45 } }

async function mountPublicPage(path: string, entry: string, Page: typeof MagicSignInPage) {
    if (Page === ParticipantOnboardingPage) vi.stubGlobal('fetch', async () => Response.json({ de: 'Datenschutz' }))
    const { container, router } = await renderWithDataRouter(
        createElement(AuthProvider, null, createElement(Routes, null,
            createElement(Route, {
                path,
                element: Page === OAuthCallbackPage ? createElement(Page) : linkPage(Page, Page === ParticipantOnboardingPage ? 's' : 'token'),
            }),
            createElement(Route, { path: '*', element: null }))),
        cleanups,
        ['/before', entry],
    )
    return { container, router }
}

it.each([
    ...links,
    ['/confirm-email-change', '/confirm-email-change?token=example', '/auth/confirm-email-change/', ConfirmEmailChangePage],
] as const)('shows a retry delay and a way back to sign-in on %s', async (path, entry, endpoint, Page) => {
    const mock = mockSignedOutSession()
    mock.onPost(endpoint).reply(429, throttle)
    const { container } = await mountPublicPage(path, entry, Page)
    await waitForCondition(() => !!container.querySelector('[role="alert"]'), 'link error')
    expect(container.querySelector('[role="alert"]')?.textContent)
        .toBe(i18n.t('apiErrors.throttledWithWait', { seconds: 45 }))
    expect(mock.history.post.filter(({ url }) => url === endpoint)).toHaveLength(1)
    expect(container.querySelector('a[href="/login"]')).not.toBeNull()
    const heading = container.querySelector('main h1')
    expect(heading?.textContent).toBe(i18n.t(Page === ConfirmEmailChangePage ? 'account.emailChange.button' : 'auth.pageTitle'))
    expect(document.activeElement).toBe(heading)
    if (Page === ParticipantOnboardingPage) {
        await waitForCondition(() => !!container.querySelector('.privacy-notice p[lang="de"]'), 'privacy notice')
    }
})

it.each(links)('replaces a rejected recovery code with the throttle on %s', async (path, entry, endpoint, Page) => {
    const mock = mockSignedOutSession()
    mock.onPost(endpoint).reply(200, { mfa_required: true, mfa_token: 'signed', methods: ['recovery_code'] })
    mock.onPost('/auth/token/mfa/').replyOnce(400, { detail: 'Invalid code.' })
    mock.onPost('/auth/token/mfa/').reply(429, throttle)
    const { container } = await mountPublicPage(path, entry, Page)
    await waitForCondition(() => !!container.querySelector('form input'), 'recovery form')
    const recovery = container.querySelector<HTMLInputElement>('form input')!
    act(() => setInputValue(recovery, '01abc-12345-def67-89abc'))
    await submit(container)
    const payload = mock.history.post.find(({ url }) => url === '/auth/token/mfa/')!.data
    expect(JSON.parse(payload).code).toBe('01abc-12345-def67-89abc')
    expect(container.querySelector('[role="alert"]')?.textContent).toBe(i18n.t('auth.mfa.invalidRecoveryCode'))
    await submit(container)
    expect(container.querySelector('[role="alert"]')?.textContent)
        .toBe(i18n.t('apiErrors.throttledWithWait', { seconds: 45 }))
})

it.each(links)('explains an unreadable authenticator and keeps the form open on %s', async (path, entry, endpoint, Page) => {
    const mock = mockSignedOutSession()
    mock.onPost(endpoint).reply(200, { mfa_required: true, mfa_token: 'signed', methods: ['totp', 'recovery_code'] })
    mock.onPost('/auth/token/mfa/').reply(503, unreadable)
    const { container } = await mountPublicPage(path, entry, Page)
    await waitForCondition(() => !!container.querySelector('form input'), 'second-factor form')
    act(() => setInputValue(container.querySelector<HTMLInputElement>('form input')!, '123456'))
    await submit(container)
    expect(container.querySelector('[role="alert"]')?.textContent).toBe(i18n.t('auth.mfa.totpUnavailable'))
    expect(container.querySelector<HTMLButtonElement>('form button[type="submit"]')?.disabled).toBe(false)
    expect(container.querySelector('form a[href="/login"]')?.textContent).toBe(i18n.t('auth.oauth.backToLogin'))
})

it.each(links)('leads a passkey owner from the code form on %s to sign-in', async (path, entry, endpoint, Page) => {
    const mock = mockSignedOutSession()
    mock.onPost(endpoint).reply(200, { mfa_required: true, mfa_token: 'signed', methods: ['recovery_code'] })
    const { container, router } = await mountPublicPage(path, entry, Page)
    await waitForCondition(() => !!container.querySelector('form input'), 'recovery form')
    const back = container.querySelector<HTMLAnchorElement>('form a[href="/login"]')!
    expect(back.textContent).toBe(i18n.t('auth.oauth.backToLogin'))
    await act(async () => back.click())
    expect(router.state.location.pathname).toBe('/login')
    // The emailed link must not stay in the history: `/join` links can be reused.
    await act(async () => router.navigate(-1))
    expect(router.state.location.pathname).toBe('/before')
})

it('reconciles late link MFA before a new password login without redirecting the abandoned form', async () => {
    const mock = mockSignedOutSession()
    const mfa = Promise.withResolvers<[number, object]>()
    mock.onPost('/public/magic-link/consume/').reply(200, { mfa_required: true, mfa_token: 'first', methods: ['totp'] })
    mock.onPost('/auth/token/mfa/').reply(() => mfa.promise)
    let account = 'participant'
    mock.onPost('/auth/token/').reply(() => {
        account = 'manager'
        return [200, {}]
    })

    function OtherLogin() {
        const { user, login } = useAuth()
        return createElement('button', { onClick: () => void login('other@example.test', 'password') }, user?.username)
    }
    const { container, router, client } = await renderWithDataRouter(
        createElement(AuthProvider, null, createElement(Routes, null,
            createElement(Route, { path: '/signin/', element: linkPage(MagicSignInPage, 'token') }),
            createElement(Route, { path: '/login', element: createElement(OtherLogin) }))),
        cleanups, ['/signin/#token=first'],
    )
    await waitForCondition(() => !!container.querySelector('form input'), 'MFA challenge')
    const identities: string[] = []
    mock.onGet('/auth/me/').reply(() => {
        identities.push(account)
        return [200, { username: account }]
    })
    act(() => setInputValue(container.querySelector('form input')!, '123456'))
    await submit(container)
    expect(mock.history.post.at(-1)?.url).toBe('/auth/token/mfa/')
    await act(async () => container.querySelector<HTMLAnchorElement>('a[href="/login"]')!.click())
    client.setQueryData(['invoices'], ['old'])
    await act(async () => container.querySelector('button')!.click())
    expect(mock.history.post.some(request => request.url === '/auth/token/')).toBe(false)
    await act(async () => mfa.resolve([200, {}]))
    await waitForCondition(() => container.querySelector('button')?.textContent === 'manager', 'new account')
    expect(router.state.location.pathname).toBe('/login')
    expect(client.getQueryData(['invoices'])).toBeUndefined()
    expect(identities).toEqual(['participant', 'manager'])
})

it('directs a spent magic link to a fresh request', async () => {
    const mock = mockSignedOutSession()
    mock.onPost('/public/magic-link/consume/').reply(400, {})
    const { container } = await mountPublicPage('/signin/:token?', '/signin/#token=spent', MagicSignInPage)
    await waitForCondition(() => !!container.querySelector('h1'), 'rejected magic link')
    expect(container.textContent).toContain(i18n.t('pages.magicSignIn.errorBody'))
    expect(container.textContent).not.toContain(i18n.t('pages.magicSignIn.missingLink'))
})
