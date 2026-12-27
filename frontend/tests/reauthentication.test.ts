import MockAdapter from 'axios-mock-adapter'
import { act, createElement } from 'react'
import { afterEach, beforeAll, expect, it, vi } from 'vitest'
import { ReauthenticationDialog } from '../src/components/ReauthenticationDialog'
import i18n, { i18nReady } from '../src/i18n'
import { api } from '../src/lib/api/client'
import { onAuthError, translateApiError } from '../src/lib/api/errors'
import { queryKeys } from '../src/lib/api/queryKeys'
import { AuthProvider } from '../src/lib/auth'
import { renderWithDataRouter, setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('../src/lib/webauthn', async importOriginal => ({
    ...(await importOriginal<typeof import('../src/lib/webauthn')>()),
    isPasskeySupported: () => true,
    getPasskey: async () => ({ id: 'verified' }),
}))

const cleanups: Array<() => void> = []
const keys = '/auth/me/api-keys/'
const verify = '/auth/me/reauth/'
const required = {
    code: 'reauth_required', detail: 'Confirm.',
    params: { user_id: '17', challenge: 'nonce', methods: ['password', 'totp', 'recovery_code', 'passkey'] },
}

beforeAll(async () => {
    await i18nReady
    await i18n.changeLanguage('en')
})

afterEach(() => cleanups.splice(0).reverse().forEach(cleanup => cleanup()))

async function mount(path = keys, methods = required.params.methods) {
    const mock = new MockAdapter(api, { onNoMatch: 'throwException' })
    cleanups.push(() => mock.restore())
    mock.onGet('/auth/me/').reply(200, { id: 17 })
    mock.onPost(path).replyOnce(403, { ...required, params: { ...required.params, methods } })
    const { container, client, router } = await renderWithDataRouter(
        createElement(AuthProvider, null, createElement(ReauthenticationDialog)), cleanups,
    )
    client.setQueryData(queryKeys.auth.mfa(), { recovery_codes_remaining: 3 })
    return { container, mock, client, router }
}

it.each([keys, '/zev/zevs/create-with-owner/'])('keeps %s pending on rejection, then sends its proof once', async path => {
    const { container, mock, client } = await mount(path)
    mock.onPost(verify).replyOnce(400, { code: 'reauth_failed', detail: 'Rejected.' })
    mock.onPost(verify).replyOnce(200, { proof: 'ephemeral' })
    mock.onPost(path).reply(201)
    const request = api.post(path, { name: 'Automation' })
    await waitForCondition(() => !!container.querySelector('form'), 'confirmation')
    const form = container.querySelector('form')!
    await act(async () => {
        setInputValue(form.querySelector('input[name=password]')!, 'password')
        setInputValue(form.querySelector('input[name=code]')!, 'first')
        form.requestSubmit()
    })
    await waitForCondition(() => !!form.querySelector('[role=alert]'), 'verification error')
    expect(mock.history.post).toHaveLength(2)
    expect(client.getQueryState(queryKeys.auth.mfa())?.isInvalidated).toBe(false)
    await act(async () => {
        setInputValue(form.querySelector('input[name=code]')!, 'recovery-code')
        form.requestSubmit()
        expect((await request).status).toBe(201)
    })
    expect(mock.history.post.map(write => write.headers?.['X-Reauth-Token'])).toEqual([undefined, undefined, undefined, 'ephemeral'])
    expect(JSON.parse(mock.history.post[2].data)).toEqual({
        challenge: 'nonce', method: 'password', password: 'password', code: 'recovery-code',
    })
    expect(JSON.parse(mock.history.post[3].data)).toEqual({ name: 'Automation' })
    expect(client.getQueryState(queryKeys.auth.mfa())?.isInvalidated).toBe(true)
    expect(container.querySelector('form')).toBeNull()
})

it.each([
    ['/auth/me/change-password/', 'old_password', 'password'],
    ['/auth/me/email-change/', 'current_password', 'password'],
    ['/auth/me/change-password/', 'old_password', 'passkey'],
    ['/auth/me/email-change/', 'current_password', 'passkey'],
])('allows correction on %s of %s before verification by %s', async (path, field, method) => {
    const { container, mock } = await mount(path)
    mock.onPost(verify).replyOnce(400, { code: 'reauth_failed', detail: 'Rejected.' })
    if (method === 'passkey') mock.onPost(verify).replyOnce(200, { challenge: 'webauthn' })
    mock.onPost(verify).replyOnce(200, { proof: 'ephemeral' })
    mock.onPost(path).reply(200)
    const request = api.post(path, { [field]: 'mistyped' })
    await waitForCondition(() => !!container.querySelector('form'), 'confirmation')
    const form = container.querySelector('form')!
    expect(form.querySelector('input[name=password]')).toBeNull()
    await act(async () => {
        setInputValue(form.querySelector('input[name=code]')!, 'code')
        form.requestSubmit()
    })
    await waitForCondition(() => !!form.querySelector('input[name=password]'), 'password correction')
    await act(async () => {
        setInputValue(form.querySelector('input[name=password]')!, 'corrected')
        if (method === 'passkey') form.querySelector<HTMLButtonElement>('button[type=button]')!.click()
        else form.requestSubmit()
        expect((await request).status).toBe(200)
    })
    expect(JSON.parse(mock.history.post[1].data).password).toBe('mistyped')
    const verification = JSON.parse(mock.history.post.at(-2)!.data)
    if (method === 'passkey') {
        expect(verification).toEqual({ challenge: 'nonce', method, credential: { id: 'verified' } })
    } else {
        expect(verification.password).toBe('corrected')
    }
    expect(JSON.parse(mock.history.post.at(-1)!.data)[field]).toBe('corrected')
})

it('refreshes the remaining codes even when the verified action fails', async () => {
    const { container, mock, client } = await mount()
    mock.onPost(verify).replyOnce(200, { proof: 'ephemeral' })
    mock.onPost(keys).reply(403, { code: 'reauth_expired', detail: 'Expired.' })
    const request = api.post(keys).catch(error => error.response.data.code)
    await waitForCondition(() => !!container.querySelector('form'), 'confirmation')
    const form = container.querySelector('form')!
    await act(async () => {
        setInputValue(form.querySelector('input[name=password]')!, 'password')
        setInputValue(form.querySelector('input[name=code]')!, 'recovery-code')
        form.requestSubmit()
        expect(await request).toBe('reauth_expired')
    })
    expect(client.getQueryState(queryKeys.auth.mfa())?.isInvalidated).toBe(true)
    expect(mock.history.post).toHaveLength(3)
})

it('cancels without retrying and never prompts for a different account', async () => {
    const { container, mock } = await mount()
    const request = api.post(keys).catch(error => error.response.data.code)
    await waitForCondition(() => !!container.querySelector('form'), 'confirmation')
    await act(async () => { container.querySelector<HTMLButtonElement>('.form-modal-close')!.click() })
    expect(await request).toBe('reauth_cancelled')
    mock.onPost(keys).reply(403, { ...required, params: { ...required.params, user_id: '18' } })
    await expect(api.post(keys)).rejects.toMatchObject({ response: { status: 403 } })
    expect(container.querySelector('form')).toBeNull()
    expect(mock.history.post).toHaveLength(2)
})

it.each([401, 403])('ends the original request when verification expires with %s', async status => {
    const { container, mock } = await mount()
    mock.onPost(verify).reply(status, status === 401 ? {} : { code: 'reauth_expired', detail: 'Expired.' })
    mock.onPost('/auth/token/refresh/').reply(200)
    const request = api.post(keys).catch(error => error.response.data.code)
    await waitForCondition(() => !!container.querySelector('form'), 'confirmation')
    const form = container.querySelector('form')!
    await act(async () => {
        setInputValue(form.querySelector('input[name=password]')!, 'password')
        setInputValue(form.querySelector('input[name=code]')!, 'code')
        form.requestSubmit()
        expect(await request).toBe('reauth_expired')
    })
    expect(container.querySelector('form')).toBeNull()
    expect(mock.history.post.map(call => call.url)).toEqual(status === 401 ? [keys, verify, '/auth/token/refresh/'] : [keys, verify])
})

it('silently cancels a pending confirmation on navigation', async () => {
    const { container, mock, router } = await mount()
    const report = vi.fn()
    const request = api.post(keys).catch(onAuthError(report))
    await waitForCondition(() => !!container.querySelector('form'), 'confirmation')
    await act(async () => { await router.navigate('/account?tab=security') })
    await request
    expect(container.querySelector('form')).toBeNull()
    expect(report).not.toHaveBeenCalled()
    expect(mock.history.post).toHaveLength(1)
})

it('ignores a delayed challenge after leaving the original page', async () => {
    const { container, mock, router } = await mount()
    mock.resetHandlers()
    const waiting = Promise.withResolvers<[number, typeof required]>()
    mock.onPost(keys).reply(() => waiting.promise)
    const request = api.post(keys).catch(error => error.response.data.code)
    await waitForCondition(() => mock.history.post.length === 1, 'original request')
    await act(async () => { await router.navigate('/account?tab=security') })
    waiting.resolve([403, required])
    expect(await request).toBe('reauth_required')
    expect(container.querySelector('form')).toBeNull()
})

it('keeps a mistyped email code editable, allows resending and freezes submissions', async () => {
    const path = '/auth/me/set-initial-password/'
    const { container, mock } = await mount(path, ['email'])
    const waiting = Promise.withResolvers<[number, object]>()
    mock.onPost(verify).replyOnce(202)
    mock.onPost(verify).replyOnce(() => waiting.promise)
    mock.onPost(verify).replyOnce(202)
    mock.onPost(verify).replyOnce(200, { proof: 'ok' })
    mock.onPost(path).reply(200)
    const request = api.post(path, { new_password: 'new' })
    await waitForCondition(() => !!container.querySelector('form'), 'confirmation')
    const form = container.querySelector('form')!
    await act(async () => { form.requestSubmit() })
    const code = form.querySelector<HTMLInputElement>('input[name=emailCode]')!
    await act(async () => {
        setInputValue(code, 'mistyped')
        form.requestSubmit()
    })
    expect(code.disabled).toBe(true)
    await act(async () => { waiting.resolve([400, { code: 'reauth_failed', detail: 'Retry.' }]) })
    expect(form.textContent).toContain(i18n.t('reauth.failed'))
    expect(form.querySelector('input[name=emailCode]')).toBe(code)
    expect(code.disabled).toBe(false)
    await act(async () => { form.querySelector<HTMLButtonElement>('button[type=button]')!.click() })
    expect(code.value).toBe('')
    await act(async () => {
        setInputValue(code, 'correct')
        form.requestSubmit()
        expect((await request).status).toBe(200)
    })
    expect(mock.history.post.slice(1, -1).map(call => JSON.parse(call.data).method)).toEqual(['send_email', 'email', 'send_email', 'email'])
})

it.each([
    ['reauth_setup_expired', 'reauth.setupExpired'],
    ['reauth_link_expired', 'reauth.linkExpired'],
    ['last_login_method', 'reauth.lastMethod'],
    ['reauth_expired', 'reauth.expired'],
])('shows the applicable next step for %s', (code, key) => {
    const message = translateApiError({ code, detail: 'Server fallback' }, i18n.t)
    expect(message).toBe(i18n.t(key))
    expect(message).not.toBe(key)
})
