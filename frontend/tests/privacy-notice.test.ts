import { linkPage } from './helpers/link'
import { act, createElement } from 'react'
import { Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppFooter } from '../src/components/AppFooter'
import { PrivacyNotice } from '../src/components/PrivacyNotice'
import { ParticipantOnboardingPage } from '../src/pages/ParticipantOnboardingPage'
import { renderWithDataRouter, renderWithProviders, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

const consume = vi.hoisted(() => vi.fn())
const challenge = vi.hoisted(() => vi.fn())
const completeLinkSignIn = vi.hoisted(() => vi.fn().mockResolvedValue({ session_context: 'invited' }))
vi.mock('../src/lib/api/auth', () => ({ submitMfaChallenge: challenge }))
vi.mock('../src/lib/api/public', async importOriginal => ({ ...await importOriginal(), consumeOnboardingLink: consume }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ completeLinkSignIn }) }))
vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (key: string) => key, i18n: { language: 'fr-CH' } }),
}))

const cleanups: (() => void)[] = []
afterEach(() => {
    cleanups.splice(0).forEach(cleanup => cleanup())
    vi.unstubAllGlobals()
    vi.clearAllMocks()
})

function publish(texts = {}) {
    const request = vi.fn().mockResolvedValue({
        ok: true, json: async () => ({ en: '', fr: '', de: '', it: '', ...texts }),
    })
    vi.stubGlobal('fetch', request)
    return request
}

function invitation() {
    return renderWithDataRouter(
        createElement(Routes, null,
            createElement(Route, { path: '/join/:prefix', element: linkPage(ParticipantOnboardingPage, 's') }),
            createElement(Route, { path: '/', element: createElement('main') }),
            createElement(Route, { path: '/start', element: createElement('main') })),
        cleanups, ['/start', '/join/abc?s=bearer'],
    )
}

describe('public privacy notice', () => {
    it('links from the footer and shows the localized placeholder when nothing is published', async () => {
        publish()
        const { container } = await renderWithProviders(
            createElement('div', null, createElement(AppFooter), createElement(PrivacyNotice)), cleanups,
        )
        expect(container.querySelector('a[href="/privacy"]')?.textContent).toBe('privacyNotice.title')
        await waitForCondition(() => !!container.textContent?.includes('privacyNotice.empty'), 'notice placeholder')
    })

    it('uses another published translation before showing a placeholder', async () => {
        publish({ fr: '  ', de: 'Hinweis' })
        const { container } = await renderWithProviders(createElement(PrivacyNotice), cleanups)
        await waitForCondition(() => !!container.querySelector('p[lang="de"]'), 'German translation')
        expect(container.textContent).toContain('Hinweis')
    })

    it.each(['welcome', 'mfa', 'invalid'])('renders plain text on the %s invitation screen without sending the secret', async step => {
        const text = 'Exploitant\n<img src="bad">'
        const request = publish({ en: 'English', fr: text })
        if (step === 'invalid') consume.mockRejectedValueOnce(new Error('invalid'))
        else consume.mockResolvedValueOnce({ mfaRequired: step === 'mfa', methods: ['totp'], zev_name: 'Community' })
        const { container, router } = await invitation()
        await waitForCondition(() => !!container.querySelector('.privacy-notice p[lang="fr"]'), 'invitation notice')
        expect(container.querySelectorAll('main h1')).toHaveLength(1)
        expect(document.activeElement).toBe(container.querySelector(step === 'mfa' ? 'input' : 'main h1'))
        expect(container.textContent).toContain(text)
        expect(container.querySelector('img')).toBeNull()
        expect(consume).toHaveBeenCalledTimes(1)
        expect(consume).toHaveBeenCalledWith('abc', 'bearer')
        expect(JSON.stringify(router.state.location)).not.toContain('bearer')
        expect(request).toHaveBeenCalledWith('/api/v1/auth/privacy-notice/', { credentials: 'omit', referrerPolicy: 'no-referrer' })
        if (step === 'welcome') {
            expect(container.querySelector('a[href="/"]')?.textContent).toBe('pages.onboarding.openAccount')
            const welcome = router.state.location
            expect(welcome.search).toBe('')
            // Remount with only the completed history entry, as on a refresh.
            await act(async () => { await router.navigate('/') })
            await act(async () => { await router.navigate(welcome.pathname, { state: welcome.state }) })
            await waitForCondition(() => router.state.location.pathname === '/', 'return to account')
            expect(consume).toHaveBeenCalledTimes(1)
        } else if (step === 'mfa') {
            expect(container.querySelector('input[autocomplete="one-time-code"]')).not.toBeNull()
        } else {
            expect(container.textContent).toContain('pages.onboarding.errorTitle')
            expect(container.querySelector('a[href="/login"]')?.textContent).toBe('auth.oauth.backToLogin')
        }
    })

    it.each([false, true])('does not enter another account if the invitation loses its login (MFA %s)', async mfaRequired => {
        publish()
        consume.mockResolvedValueOnce({ mfaRequired, mfaToken: 'token', methods: ['totp'], zev_name: 'Community' })
        completeLinkSignIn.mockResolvedValueOnce(undefined)
        const { container, router } = await invitation()
        if (mfaRequired) {
            await waitForCondition(() => !!container.querySelector('input'), 'challenge')
            act(() => setInputValue(container.querySelector('input')!, '123456'))
            await act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click())
        }
        await waitForCondition(() => !!container.textContent?.includes('account.sessions.ended'), 'lost login')
        expect(completeLinkSignIn).toHaveBeenCalledOnce()
        expect(container.querySelector('a[href="/"]')).toBeNull()
        expect(router.state.location.pathname).toBe('/join/abc')
    })

    it.each([false, true])('allows sign-in and removes the secret from history if the notice fails (MFA %s)', async mfaRequired => {
        vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Unavailable')))
        consume.mockResolvedValueOnce({ mfaRequired, mfaToken: 'token', methods: ['totp'], zev_name: 'Community' })
        const { container, router } = await invitation()
        await waitForCondition(() => !!container.textContent?.includes('privacyNotice.loadError'), 'notice error')
        if (mfaRequired) {
            act(() => setInputValue(container.querySelector('input')!, '123456'))
            await act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click())
            expect(challenge).toHaveBeenCalledWith('token', '123456')
        } else {
            await act(async () => container.querySelector<HTMLAnchorElement>('a[href="/"]')!.click())
        }
        await waitForCondition(() => router.state.location.pathname === '/', 'account')
        await act(async () => { await router.navigate(-1) })
        expect(router.state.location.pathname).toBe('/start')
        expect(consume).toHaveBeenCalledTimes(1)
    })
})
