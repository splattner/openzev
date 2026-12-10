import MockAdapter from 'axios-mock-adapter'
import { act, createElement } from 'react'
import { Route, Routes } from 'react-router-dom'
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest'
import i18n, { i18nReady } from '../src/i18n'
import { api } from '../src/lib/api/client'
import { AuthProvider } from '../src/lib/auth'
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
    await i18n.changeLanguage('en')
})

function mockSignedOutSession() {
    const mock = new MockAdapter(api, { onNoMatch: 'throwException' })
    cleanups.push(() => mock.restore())
    mock.onGet('/auth/me/').reply(401)
    mock.onPost('/auth/token/refresh/').reply(401)
    return mock
}

async function mountLogin() {
    const mock = mockSignedOutSession()
    mock.onGet('/auth/registration-enabled/').reply(200, { enabled: false })
    mock.onGet('/auth/oauth/providers/').reply(200, [])
    const { container } = await renderWithProviders(
        createElement(AuthProvider, null, createElement(ToastProvider, null, createElement(LoginPage))), cleanups,
    )
    return { container, mock }
}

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
    ['/signin/:token', '/signin/example', '/public/magic-link/consume/', MagicSignInPage],
    ['/join/:prefix', '/join/example?s=secret', '/public/onboarding/consume/', ParticipantOnboardingPage],
] as const

const throttle = { code: 'throttled', detail: 'Throttled.', params: { wait_seconds: 45 } }

async function mountPublicPage(path: string, entry: string, Page: typeof MagicSignInPage) {
    if (Page === ParticipantOnboardingPage) vi.stubGlobal('fetch', async () => Response.json({ de: 'Datenschutz' }))
    const { container } = await renderWithDataRouter(
        createElement(AuthProvider, null, createElement(Routes, null,
            createElement(Route, { path, element: createElement(Page) }))),
        cleanups,
        [entry],
    )
    return container
}

it.each([
    ...links,
    ['/oauth/callback', '/oauth/callback?code=example', '/auth/oauth/token-exchange/', OAuthCallbackPage],
    ['/confirm-email-change', '/confirm-email-change?token=example', '/auth/confirm-email-change/', ConfirmEmailChangePage],
] as const)('shows a retry delay and a way back to sign-in on %s', async (path, entry, endpoint, Page) => {
    const mock = mockSignedOutSession()
    mock.onPost(endpoint).reply(429, throttle)
    const container = await mountPublicPage(path, entry, Page)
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
    const container = await mountPublicPage(path, entry, Page)
    await waitForCondition(() => !!container.querySelector('form input'), 'recovery form')
    act(() => setInputValue(container.querySelector<HTMLInputElement>('form input')!, 'example'))
    await submit(container)
    expect(container.querySelector('[role="alert"]')?.textContent).toBe(i18n.t('auth.mfa.invalidRecoveryCode'))
    await submit(container)
    expect(container.querySelector('[role="alert"]')?.textContent)
        .toBe(i18n.t('apiErrors.throttledWithWait', { seconds: 45 }))
})
