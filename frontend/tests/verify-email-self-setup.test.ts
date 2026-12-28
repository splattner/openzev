import { linkPage } from './helpers/link'
import { afterEach, describe, it, expect, vi } from 'vitest'
import { act, createElement, StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Link, MemoryRouter, Route, Routes } from 'react-router-dom'
import { MantineProvider } from '@mantine/core'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MfaEnrolmentGate } from '../src/components/MfaEnrolmentGate'
import { InitialCommunityPage } from '../src/pages/InitialCommunityPage'
import { VerifyEmailPage } from '../src/pages/VerifyEmailPage'
import { ResetPasswordPage } from '../src/pages/ResetPasswordPage'
import { confirmPasswordReset, fetchMe, fetchMfaStatus, setInitialPassword, submitMfaChallenge, verifyEmail } from '../src/lib/api/auth'
import { AuthProvider } from '../src/lib/auth'
import type { User } from '../src/types/api'
import { setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, options?: { step: number }) => options?.step ? `Step ${options.step} of 2` : key,
        i18n: { language: 'en', changeLanguage: vi.fn() },
    }),
}))

vi.mock('../src/lib/appSettings', () => ({ useAppSettings: () => ({ settings: {} }) }))

vi.mock('../src/lib/api/auth', () => ({
    confirmPasswordReset: vi.fn().mockResolvedValue({ detail: 'ok' }),
    fetchMe: vi.fn().mockResolvedValue({ id: 1, email: 'test@example.test', must_change_password: true, session_context: 'verified' }),
    fetchMfaStatus: vi.fn().mockResolvedValue({ required: false, passkeys: [] }),
    verifyEmail: vi.fn().mockResolvedValue({ purpose: 'signup', mfaRequired: false }),
    submitMfaChallenge: vi.fn().mockResolvedValue(undefined),
    setInitialPassword: vi.fn().mockResolvedValue(undefined),
}))

const createSelfSetupZevMock = vi.fn()
vi.mock('../src/lib/api/zev', async (importOriginal) => ({
    ...(await importOriginal<Record<string, unknown>>()),
    createSelfSetupZev: (...args: unknown[]) => createSelfSetupZevMock(...args),
    fetchGridOperators: () => Promise.resolve({ operators: [], source: '', cube: '', licence: '', period: '', fetched_on: '' }),
}))

const cleanups: (() => void)[] = []
afterEach(() => {
    cleanups.splice(0).forEach(cleanup => cleanup())
    vi.clearAllMocks()
    localStorage.removeItem('openzev.sessionVersion')
})

async function renderVerification(url = '/verify-email#token=tok', signup = true, bootUser = Promise.resolve({ id: 2 } as User)) {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    cleanups.push(() => {
        act(() => root.unmount())
        client.clear()
        container.remove()
    })
    const routes = createElement(Routes, null,
        createElement(Route, { path: '/verify-email', element: linkPage(VerifyEmailPage, 'token') }),
        createElement(Route, { path: '/reset-password', element: linkPage(ResetPasswordPage, 'token') }),
        createElement(Route, { path: '/account', element: createElement(Link, {
            to: '/', onClick: () => client.clear(),
        }, 'Finish enrolment') }),
        createElement(Route, { path: '/', element: signup
            ? createElement(MfaEnrolmentGate, { waitForStatus: true, children: createElement(InitialCommunityPage) })
            : createElement('main', null, 'Home') }),
    )
    await act(async () => root.render(
        createElement(StrictMode, null,
            createElement(MemoryRouter, { initialEntries: [url] },
                createElement(MantineProvider, null, createElement(QueryClientProvider, {
                    client, children: createElement(AuthProvider, { bootUser, children: routes }),
                })))),
    ))
    return container
}

async function submitPassword(container: HTMLElement) {
    const inputs = container.querySelectorAll<HTMLInputElement>('input[type="password"]')
    expect(inputs).toHaveLength(2)
    act(() => {
        for (const input of inputs) setInputValue(input, 'Str0ngPassphrase!')
    })
    await act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click())
    expect(setInitialPassword).toHaveBeenCalledTimes(1)
}

describe('VerifyEmailPage', () => {
    it('rejects line breaks before password controls would silently strip them', async () => {
        const container = await renderVerification()
        const input = container.querySelector<HTMLInputElement>('input[name="newPassword"]')!
        input.value = 'existing passphrase'
        for (const value of ['two lines\r\nin this paste', ' one whole line ']) {
            const event = new Event('paste', { bubbles: true, cancelable: true })
            Object.defineProperty(event, 'clipboardData', { value: { getData: () => value } })
            act(() => { input.dispatchEvent(event) })
            expect(event.defaultPrevented).toBe(value.includes('\n'))
            expect(input.value).toBe('existing passphrase')
        }
        expect(container.querySelector('.field-error')?.textContent).toBe('account.passwordInvalid')
    })

    it('ignores a drop while the password is being saved', async () => {
        const pending = Promise.withResolvers<void>()
        vi.mocked(setInitialPassword).mockReturnValueOnce(pending.promise)
        const container = await renderVerification()
        await submitPassword(container)
        const input = container.querySelector<HTMLInputElement>('[name="confirmPassword"]')!
        expect(input.readOnly).toBe(true)
        const drop = new Event('drop', { bubbles: true, cancelable: true })
        Object.defineProperty(drop, 'dataTransfer', { value: { getData: () => 'unexpected\n' } })
        act(() => { input.dispatchEvent(drop) })
        expect(drop.defaultPrevented).toBe(true)
        expect(input.value).toBe('Str0ngPassphrase!')
        expect(container.querySelector('.field-error')).toBeNull()
        await act(async () => pending.resolve())
    })

    it.each(['/verify-email', '/reset-password'])('checks Unicode length and exact confirmation on %s', async path => {
        const container = await renderVerification(path + '#token=tok')
        const inputs = container.querySelectorAll<HTMLInputElement>('input[type="password"]')
        expect([...inputs].map(field => field.autocomplete)).toEqual(['new-password', 'new-password'])
        const submit = async (value: string, confirmation = value) => {
            inputs[0].value = value
            inputs[1].value = confirmation
            await act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click())
        }
        for (const invalid of ['💧'.repeat(14), 'a'.repeat(1025)]) {
            await submit(invalid)
            expect(container.querySelector('.field-error')?.textContent).toBe('account.passwordLength')
            expect(document.activeElement).toBe(inputs[0])
        }
        const phrase = ' ' + '💧'.repeat(13) + ' '
        await submit(phrase, phrase.trim())
        expect(document.activeElement).toBe(inputs[1])
        expect(confirmPasswordReset).not.toHaveBeenCalled()
        expect(setInitialPassword).not.toHaveBeenCalled()
        await submit(phrase)
        if (path === '/verify-email') expect(setInitialPassword).toHaveBeenCalledWith(phrase)
        else expect(confirmPasswordReset).toHaveBeenCalledWith('tok', phrase)
    })

    it.each(['/verify-email', '/verify-email?token='])('explains incomplete links without verifying %s', async url => {
        const container = await renderVerification(url)
        expect(verifyEmail).not.toHaveBeenCalled()
        expect(container.querySelector('[role="alert"]')?.textContent).toBe('auth.verify.missingToken')
        expect(container.querySelector('a[href="/forgot-password"]')).not.toBeNull()
    })

    it.each(['success', 'failure'])('waits for delayed boot %s before spending the link', async outcome => {
        const boot = Promise.withResolvers<User>()
        const container = await renderVerification(undefined, true, boot.promise)
        expect(verifyEmail).not.toHaveBeenCalled()
        await act(async () => {
            if (outcome === 'success') boot.resolve({ id: 2 } as User)
            else boot.reject(new Error('signed out'))
        })
        expect(verifyEmail).toHaveBeenCalledOnce()
        expect(container.querySelector<HTMLInputElement>('[autocomplete="username"]')?.value).toBe('test@example.test')
    })

    it('offers recovery without replaying verification after a reload', async () => {
        const boot = Promise.resolve({ id: 2, has_usable_password: false } as User)
        const container = await renderVerification('/verify-email', true, boot)
        expect(verifyEmail).not.toHaveBeenCalled()
        expect(container.querySelector('[role=alert]')).toBeNull()
        expect(container.querySelector('a[href="/account"]')).not.toBeNull()
        expect(container.querySelector('a[href="/forgot-password"]')).not.toBeNull()
    })

    it.each([403, 415])('translates an uncoded %s sign-in refusal', async status => {
        vi.mocked(verifyEmail).mockRejectedValueOnce({
            isAxiosError: true, config: { sessionPost: true }, response: { status, data: { detail: 'Server detail' } },
        })
        const container = await renderVerification()
        expect(container.querySelector('[role="alert"]')?.textContent).toBe('apiErrors.requestFailed')
    })

    it.each(['before retry', 'during retry'])('stops setup if another tab signs in %s', async when => {
        vi.mocked(verifyEmail).mockResolvedValueOnce({ purpose: 'invitation', mfaRequired: false })
        vi.mocked(fetchMe).mockRejectedValueOnce(new Error('offline'))
        const container = await renderVerification(undefined, false)
        if (when === 'before retry') localStorage.setItem('openzev.sessionVersion', '1')
        else vi.mocked(fetchMe).mockImplementationOnce(async () => {
            localStorage.setItem('openzev.sessionVersion', '1')
            return { id: 2 } as User
        })
        await act(async () => container.querySelector<HTMLButtonElement>('[role="alert"] button')!.click())
        expect(fetchMe).toHaveBeenCalledTimes(when === 'before retry' ? 1 : 2)
        expect(container.querySelector('[role="alert"]')?.textContent).toBe('auth.oauth.errors.invalid_state')
        expect(container.querySelector('input[type="password"]')).toBeNull()
        expect(verifyEmail).toHaveBeenCalledOnce()
    })

    it('does not set an initial password after another tab replaces the session', async () => {
        const container = await renderVerification(undefined, false)
        localStorage.setItem('openzev.sessionVersion', '1')
        await act(async () => {
            container.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
        })
        expect(setInitialPassword).not.toHaveBeenCalled()
        expect(container.querySelector('[role="alert"]')?.textContent).toBe('auth.oauth.errors.invalid_state')
    })

    it('preserves an invitation when the first profile load fails without MFA', async () => {
        vi.mocked(verifyEmail).mockResolvedValueOnce({ purpose: 'invitation', mfaRequired: false })
        vi.mocked(fetchMe).mockRejectedValueOnce(new Error('offline'))
        const container = await renderVerification(undefined, false)
        expect(container.querySelector('a[href="/forgot-password"]')).not.toBeNull()
        await act(async () => container.querySelector<HTMLButtonElement>('[role="alert"] button')!.click())
        expect(verifyEmail).toHaveBeenCalledOnce()
        expect(fetchMe).toHaveBeenCalledTimes(2)
        await submitPassword(container)
        expect(container.querySelector('main')?.textContent).toBe('Home')
    })

    it('retries only the profile after an accepted invitation recovery code', async () => {
        vi.mocked(verifyEmail).mockResolvedValueOnce({
            purpose: 'invitation', mfaRequired: true, mfaToken: 'pending', methods: ['recovery_code'],
        })
        vi.mocked(fetchMe).mockRejectedValueOnce(new Error('offline'))
        const container = await renderVerification(undefined, false)
        act(() => setInputValue(container.querySelector<HTMLInputElement>('form input')!, 'a1b2c-3d4e5'))
        await act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click())
        expect(container.querySelector('input')).toBeNull()
        expect(container.querySelector('[role="alert"]')?.textContent).toContain('apiErrors.profileAfterSignIn')
        await act(async () => container.querySelector<HTMLButtonElement>('[role="alert"] button')!.click())
        expect(fetchMe).toHaveBeenCalledTimes(2)
        expect(verifyEmail).toHaveBeenCalledOnce()
        expect(submitMfaChallenge).toHaveBeenCalledOnce()
        expect(container.textContent).not.toContain('Step 1 of 2')
        await submitPassword(container)
        expect(container.querySelector('main')?.textContent).toBe('Home')
    })

    it('verifies once under Strict Mode and focuses both signup steps', async () => {
        const pending = Promise.withResolvers<{ purpose: 'signup', mfaRequired: false }>()
        vi.mocked(verifyEmail).mockReturnValueOnce(pending.promise)
        const container = await renderVerification()
        expect(verifyEmail).toHaveBeenCalledTimes(1)
        expect(verifyEmail).toHaveBeenCalledWith('tok')
        expect(container.querySelector('main [role="status"]')?.textContent).toBe('auth.verify.verifying')
        await act(async () => pending.resolve({ purpose: 'signup', mfaRequired: false }))
        expect(container.querySelector('main h1')?.textContent).toBe('auth.verify.passwordTitle')
        expect(document.activeElement).toBe(container.querySelector('h1'))
        expect(container.textContent).toContain('Step 1 of 2')
        expect(container.querySelector<HTMLInputElement>('[autocomplete="username"]')?.value).toBe('test@example.test')
        await submitPassword(container)
        await waitForCondition(() => !!container.querySelector('input[name="name"]'), 'community setup')
        expect(container.querySelector('main h1')?.textContent).toBe('auth.verify.zevTitle')
        expect(container.querySelector('a')?.getAttribute('href')).toBe('/account')
        expect(document.activeElement).toBe(container.querySelector('h1'))
        expect(container.textContent).toContain('Step 2 of 2')
    })

    it('routes an overdue signup to MFA enrolment before community setup', async () => {
        const status = Promise.withResolvers<Awaited<ReturnType<typeof fetchMfaStatus>>>()
        vi.mocked(fetchMfaStatus).mockReturnValueOnce(status.promise)
        const container = await renderVerification()
        await submitPassword(container)
        expect(container.querySelector('input[name="name"]')).toBeNull()
        await act(async () => status.resolve({
            required: true, grace_until: null, passkeys: [], totp: null, recovery_codes_remaining: 0,
        }))
        await waitForCondition(() => !!container.querySelector('[role="alertdialog"]'), 'MFA enrolment')
        expect(container.querySelector('a')?.getAttribute('href')).toBe('/account?tab=security')
        expect(container.querySelector('input[name="bank_iban"]')).toBeNull()
        expect(createSelfSetupZevMock).not.toHaveBeenCalled()
        await act(async () => container.querySelector('a')!.click())
        expect(container.textContent).toContain('Finish enrolment')
        await act(async () => container.querySelector('a')!.click())
        expect(verifyEmail).toHaveBeenCalledTimes(1)
        await waitForCondition(() => !!container.querySelector('input[name="name"]'), 'community setup')
        expect(container.textContent).not.toContain('Step 2 of 2')
        createSelfSetupZevMock.mockResolvedValueOnce({ zev: { id: 'z1' }, owner_participant_id: 'p1' })
        act(() => setInputValue(container.querySelector<HTMLInputElement>('input[name="name"]')!, 'My ZEV'))
        await act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click())
        expect(createSelfSetupZevMock).toHaveBeenCalledOnce()
    })

    it('retries only the profile read after consuming the verification link', async () => {
        vi.mocked(fetchMe).mockRejectedValueOnce(new Error())
        const container = await renderVerification()
        expect(container.querySelector('a[href="/forgot-password"]')?.textContent).toBe('auth.forgot.title')
        expect(container.querySelector('input[type="password"]')).toBeNull()
        await act(async () => container.querySelector('button')!.click())
        expect(verifyEmail).toHaveBeenCalledOnce()
        expect(container.querySelectorAll('input[type="password"]')).toHaveLength(2)
    })

    it('retries only the profile read after an accepted MFA challenge', async () => {
        vi.mocked(verifyEmail).mockResolvedValueOnce({
            purpose: 'invitation', mfaRequired: true, mfaToken: 'challenge', methods: ['totp'],
        })
        vi.mocked(fetchMe).mockRejectedValueOnce(new Error())
        const container = await renderVerification()
        expect(container.querySelector('a[href="/forgot-password"]')).toBeNull()
        act(() => setInputValue(container.querySelector<HTMLInputElement>('input[autocomplete="one-time-code"]')!, '123456'))
        await act(async () => container.querySelector('button')!.click())
        expect(container.querySelector('input')).toBeNull()
        expect(container.querySelector('a[href="/forgot-password"]')?.textContent).toBe('auth.forgot.title')
        await act(async () => container.querySelector('button')!.click())
        expect(submitMfaChallenge).toHaveBeenCalledOnce()
        expect(container.querySelectorAll('input[type="password"]')).toHaveLength(2)
    })

    it.each(['signup', 'invitation'] as const)('retries only the profile after saving the %s password', async purpose => {
        vi.mocked(verifyEmail).mockResolvedValueOnce({ purpose, mfaRequired: false })
        const container = await renderVerification(undefined, purpose === 'signup')
        vi.mocked(fetchMe).mockRejectedValueOnce(new Error('offline'))
        await submitPassword(container)
        expect(container.querySelector('input[type="password"]')).toBeNull()
        expect(container.textContent).toContain('account.passwordChangedSuccess')
        await act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click())
        await waitForCondition(() => container.textContent?.includes(purpose === 'signup' ? 'auth.verify.zevTitle' : 'Home'),
            'continue after profile retry')
        expect(setInitialPassword).toHaveBeenCalledOnce()
        expect(verifyEmail).toHaveBeenCalledOnce()
        expect(fetchMe).toHaveBeenCalledTimes(3)
    })

    it('never resubmits a created community after a failed profile read', async () => {
        const container = await renderVerification()
        await submitPassword(container)
        await waitForCondition(() => !!container.querySelector('input[name="name"]'), 'community setup')
        vi.mocked(fetchMe).mockRejectedValueOnce(new Error())
        act(() => setInputValue(container.querySelector<HTMLInputElement>('input[name="name"]')!, 'My ZEV'))
        await act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click())
        expect(container.textContent).toContain('auth.verify.zevCreated')
        await act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click())
        expect(createSelfSetupZevMock).toHaveBeenCalledOnce()
    })

    it('requires a challenged invitee to finish MFA before showing setup', async () => {
        vi.mocked(verifyEmail).mockResolvedValueOnce({
            purpose: 'invitation', mfaRequired: true, mfaToken: 'challenge', methods: ['totp'],
        })
        const container = await renderVerification(undefined, false)
        expect(container.querySelector('input[type="password"]')).toBeNull()
        act(() => setInputValue(container.querySelector<HTMLInputElement>('input[autocomplete="one-time-code"]')!, '123456'))
        await act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click())
        expect(submitMfaChallenge).toHaveBeenCalledWith('challenge', '123456')
        expect(fetchMe).toHaveBeenCalledOnce()
        await submitPassword(container)
        expect(container.querySelector('main')?.textContent).toBe('Home')
    })

    it('takes invitees directly to the app after setting a password', async () => {
        vi.mocked(verifyEmail).mockResolvedValueOnce({ purpose: 'invitation', mfaRequired: false })
        const container = await renderVerification(undefined, false)
        expect(container.querySelector('main h1')?.textContent).toBe('auth.verify.passwordTitle')
        expect(container.textContent).not.toContain('Step 1 of 2')
        expect(fetchMe).toHaveBeenCalledOnce()
        await submitPassword(container)
        expect(container.querySelector('main')?.textContent).toBe('Home')
        expect(createSelfSetupZevMock).not.toHaveBeenCalled()
    })
})

async function createCommunity(fields: Record<string, string>) {
    createSelfSetupZevMock.mockResolvedValue({ zev: { id: 'z1' }, owner_participant_id: 'p1' })
    const container = await renderVerification()
    await submitPassword(container)
    await waitForCondition(() => !!container.querySelector('input[name="bank_iban"]'), 'community setup')
    act(() => {
        for (const [name, value] of Object.entries(fields)) {
            setInputValue(container.querySelector<HTMLInputElement>(`input[name="${name}"]`)!, value)
        }
    })
    const iban = container.querySelector<HTMLInputElement>('input[name="bank_iban"]')!
    const address = container.querySelector<HTMLInputElement>('input[name="owner_address_line1"]')!
    expect(iban.compareDocumentPosition(address) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    for (const name of ['owner_address_line1', 'owner_postal_code', 'owner_city']) {
        const input = container.querySelector<HTMLInputElement>(`input[name="${name}"]`)!
        expect(input.required).toBe(Boolean(fields.bank_iban))
        expect(input.closest('label')?.textContent?.includes('common.required')).toBe(input.required)
    }
    expect(container.querySelector<HTMLInputElement>('input[name="owner_address_line2"]')!.required).toBe(false)
    await act(async () => container.querySelector<HTMLButtonElement>('button[type="submit"]')!.click())
    expect(createSelfSetupZevMock).toHaveBeenCalledTimes(1)
    return createSelfSetupZevMock.mock.calls[0][0]
}

describe('VerifyEmailPage self-setup — bank fields', () => {
    it('sends bank_iban and bank_name with the self-setup payload', async () => {
        const fields = {
            bank_name: 'Demo Bank',
            owner_address_line1: 'Example 1',
            owner_postal_code: '8000',
            owner_city: 'Zurich',
        }
        const payload = await createCommunity({ name: 'Self ZEV', ...fields, bank_iban: 'CH93 0076 2011 6238 5295 7' })
        expect(payload).toMatchObject({ ...fields, bank_iban: 'CH9300762011623852957' })
    })

    it('sends empty bank fields when left blank — no client-side required', async () => {
        const payload = await createCommunity({ name: 'Blank ZEV' })
        expect(payload).toMatchObject({ bank_iban: '', bank_name: '' })
    })
})
