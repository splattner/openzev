import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api, sessionTimeout } from '../src/lib/api/client'
import {
  login, logout, oauthLoginInitiate, oauthTokenExchange, passkeyAuthenticateBegin,
  passkeyAuthenticateComplete, submitMfaChallenge, verifyEmail,
} from '../src/lib/api/auth'
import { consumeMagicLink, consumeOnboardingLink } from '../src/lib/api/public'

let mock: MockAdapter

beforeEach(() => {
  mock = new MockAdapter(api, { onNoMatch: 'throwException' })
})

afterEach(() => {
  mock.restore()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  localStorage.removeItem('openzev.sessionVersion')
})

it('bootstraps each sign-in POST without sending credentials on the GET', async () => {
  const attempts = [
    () => login('user@example.com', 'password'),
    () => submitMfaChallenge('challenge', '123456'),
    () => verifyEmail('verification'),
    () => passkeyAuthenticateBegin(),
    () => passkeyAuthenticateComplete({ id: 'assertion' }),
    () => oauthLoginInitiate('provider'),
    () => oauthTokenExchange('code'),
    () => consumeMagicLink('token'),
    () => consumeOnboardingLink('prefix', 'secret'),
  ]
  let sequence = 0
  mock.onGet('/auth/csrf/').reply(() => [200, { csrfToken: `masked-${++sequence}` }])
  mock.onPost().reply(200, {})
  for (const attempt of attempts) await attempt()
  expect(mock.history.get).toHaveLength(attempts.length)
  for (const request of mock.history.get) {
    expect(request.withCredentials).toBe(true)
    expect(request.params).toBeUndefined()
    expect(request.data).toBeUndefined()
  }
  expect(mock.history.post).toHaveLength(attempts.length)
  mock.history.post.forEach((request, index) => {
    expect(request.headers?.['X-CSRFToken']).toBe(`masked-${index + 1}`)
    expect(request.headers?.['Content-Type']).toBe('application/json')
    expect(request.withXSRFToken).toBe(false)
    expect(request.timeout).toBe(sessionTimeout)
  })
})

it('preserves invitation purpose and the pending second factor without replaying the link', async () => {
  mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'fresh' })
  mock.onPost('/auth/verify-email/').reply(200, {
    purpose: 'invitation', mfa_required: true, mfa_token: 'pending', methods: ['recovery_code'],
  })
  await expect(verifyEmail('verification')).resolves.toEqual({
    purpose: 'invitation', mfaRequired: true, mfaToken: 'pending', methods: ['recovery_code'],
  })
  expect(mock.history.post).toHaveLength(1)
})

it('holds the same browser lock through refresh and sign-in cookie updates', async () => {
  const lock = vi.fn(async (_name: string, _options: LockOptions, send: () => Promise<unknown>) => send())
  vi.stubGlobal('navigator', { locks: { request: lock } })
  mock.onGet('/auth/me/').replyOnce(401).onGet('/auth/me/').reply(200)
  mock.onPost('/auth/token/refresh/').reply(200)
  mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'fresh' })
  mock.onPost('/auth/token/').reply(200, {})
  await api.get('/auth/me/')
  const version = localStorage.getItem('openzev.sessionVersion')
  await login('user@example.com', 'password')
  expect(localStorage.getItem('openzev.sessionVersion')).not.toBe(version)
  expect(lock.mock.calls[0][1].signal).toBeDefined()
  expect(lock.mock.calls.map(([name]) => name)).toEqual(['openzev-session', 'openzev-session'])
})

it('keeps logout available after passkey options, OAuth initiation and a pending MFA challenge', async () => {
  mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'fresh' })
  mock.onPost('/auth/token/').reply(200, { mfa_required: true, mfa_token: 'pending', methods: ['totp'] })
  mock.onPost().reply(200, {})
  const preparations = [passkeyAuthenticateBegin(), oauthLoginInitiate('provider'), login('user@example.com', 'password')]
  const exiting = logout('original')
  await Promise.all([...preparations, exiting])
  expect(mock.history.post.at(-1)?.url).toBe('/auth/logout/')
  expect(localStorage.getItem('openzev.sessionVersion')).toBe('1')
})

it.each(['refresh', 'logout'])('drops a queued %s when another tab changes accounts inside the lock', async operation => {
  const release = Promise.withResolvers<void>()
  const lock = vi.fn(async (_name: string, _options: LockOptions, send: () => Promise<unknown>) => {
    await release.promise
    return send()
  })
  vi.stubGlobal('navigator', { locks: { request: lock } })
  mock.onPatch('/auth/me/').reply(401)
  const attempt = operation === 'logout' ? logout('original') : api.patch('/auth/me/', { first_name: 'Test' })
  await vi.waitFor(() => expect(lock).toHaveBeenCalledOnce())
  localStorage.setItem('openzev.sessionVersion', '1')
  release.resolve()
  await expect(attempt).rejects.toThrow()
  expect(mock.history.post).toHaveLength(0)
  expect(mock.history.patch).toHaveLength(operation === 'logout' ? 0 : 1)
})

it('rechecks the shared session before replaying a write after refresh', async () => {
  mock.onPatch('/auth/me/').replyOnce(401).onPatch('/auth/me/').reply(200)
  mock.onPost('/auth/token/refresh/').reply(() => {
    localStorage.setItem('openzev.sessionVersion', '1')
    return [200]
  })
  await expect(api.patch('/auth/me/', { first_name: 'Test' })).rejects.toThrow()
  expect(mock.history.patch).toHaveLength(1)
})

it('preserves a profile write rejection when token refresh is offline', async () => {
  mock.onPatch('/auth/me/').reply(401)
  mock.onPost('/auth/token/refresh/').networkError()
  await expect(api.patch('/auth/me/', { first_name: 'Test' })).rejects.toMatchObject({ response: { status: 401 } })
  expect(mock.history.patch).toHaveLength(1)
  expect(mock.history.post).toHaveLength(1)
})

it('releases the queue after a sign-in timeout and bootstraps logout even without a local cookie', async () => {
  mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'fresh' })
  mock.onPost('/auth/token/').timeout()
  mock.onPost('/auth/logout/').reply(200)
  const attempt = login('user@example.com', 'password')
  const exiting = logout('original')
  await expect(attempt).rejects.toThrow()
  await exiting
  expect(mock.history.get).toHaveLength(2)
  expect(mock.history.post[1].headers?.['X-CSRFToken']).toBe('fresh')
  expect(mock.history.post[1].timeout).toBe(sessionTimeout)
})

it('serializes competing sign-ins with fresh masks and never retries them', async () => {
  mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'masked' })
  mock.onPost().reply(401)
  await Promise.allSettled([consumeMagicLink('one'), consumeOnboardingLink('two', 'secret')])
  expect(mock.history.get).toHaveLength(2)
  expect(mock.history.post.map(({ url }) => url)).toEqual(['/public/magic-link/consume/', '/public/onboarding/consume/'])
})

it.each([200, 401])('waits for a pending refresh (%s) and discards the old identity request', async status => {
  const pending = Promise.withResolvers<void>()
  mock.onGet('/auth/me/').reply(401)
  mock.onPost('/auth/token/refresh/').reply(async () => {
    await pending.promise
    return [status]
  })
  mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'fresh' })
  mock.onPost('/auth/oauth/token-exchange/').reply(200, {})
  const identity = api.get('/auth/me/').catch(() => null)
  await vi.waitFor(() => expect(mock.history.post).toHaveLength(1))
  const exchange = oauthTokenExchange('code')
  await new Promise(resolve => setTimeout(resolve, 0))
  expect(mock.history.get.map(request => request.url)).toEqual(['/auth/me/'])
  pending.resolve()
  await exchange
  expect(await identity).toBeNull()
  expect(mock.history.get.map(request => request.url)).toEqual(['/auth/me/', '/auth/csrf/'])
  expect(mock.history.post.map(request => request.url)).toEqual(['/auth/token/refresh/', '/auth/oauth/token-exchange/'])
})

it('ignores a late 401 from before a link replaced the session', async () => {
  const pending = Promise.withResolvers<void>()
  mock.onGet('/auth/me/').reply(async () => {
    await pending.promise
    return [401]
  })
  mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'fresh' })
  mock.onPost('/public/magic-link/consume/').reply(200, {})
  const identity = api.get('/auth/me/').catch(() => null)
  await consumeMagicLink('link')
  pending.resolve()
  expect(await identity).toBeNull()
  expect(mock.history.post.map(request => request.url)).toEqual(['/public/magic-link/consume/'])
})

it.each(['before', 'after'])('never refreshes a concurrent settings request that fails %s sign-in completes', async timing => {
  const settings = Promise.withResolvers<void>()
  const exchange = Promise.withResolvers<void>()
  mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'masked' })
  mock.onPost('/auth/oauth/token-exchange/').reply(async () => {
    await exchange.promise
    return [200]
  })
  mock.onGet('/auth/app-settings/').reply(async () => {
    await settings.promise
    return [401]
  })
  mock.onPost('/auth/token/refresh/').reply(200)
  const login = oauthTokenExchange('code')
  await vi.waitFor(() => expect(mock.history.post).toHaveLength(1))
  const stale = api.get('/auth/app-settings/').catch(error => error.response.status)
  await vi.waitFor(() => expect(mock.history.get).toHaveLength(2))
  if (timing === 'after') {
    exchange.resolve()
    await login
  }
  settings.resolve()
  expect(await stale).toBe(401)
  exchange.resolve()
  await login
  expect(mock.history.post).toHaveLength(1)
  expect(mock.history.get).toHaveLength(2)
})

it('waits for logout before starting a new login and restores refresh after a failed login', async () => {
  const pending = Promise.withResolvers<void>()
  mock.onPost('/auth/logout/').reply(async () => {
    await pending.promise
    return [200]
  })
  mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'fresh' })
  mock.onPost('/auth/token/').reply(401)
  const exiting = logout('original')
  const attempt = login('user@example.com', 'incorrect').catch(error => error.response.status)
  await vi.waitFor(() => expect(mock.history.post).toHaveLength(1))
  expect(mock.history.get).toHaveLength(1)
  pending.resolve()
  await exiting
  expect(await attempt).toBe(401)
  mock.onGet('/auth/me/').replyOnce(401).onGet('/auth/me/').reply(200)
  mock.onPost('/auth/token/refresh/').reply(200)
  expect((await api.get('/auth/me/')).status).toBe(200)
  expect(mock.history.post.map(request => request.url)).toEqual(['/auth/logout/', '/auth/token/', '/auth/token/refresh/'])
})

it('sends no password or refresh request on bootstrap failure and allows a fresh attempt', async () => {
  mock.onGet('/auth/csrf/').replyOnce(401).onGet('/auth/csrf/').replyOnce(200, {})
    .onGet('/auth/csrf/').reply(200, { csrfToken: 'new' })
  mock.onPost('/auth/token/').reply(200, {})
  await expect(login('user@example.com', 'password')).rejects.toBeDefined()
  await expect(login('user@example.com', 'password')).rejects.toBeDefined()
  expect(mock.history.post).toHaveLength(0)
  await login('user@example.com', 'password')
  expect(mock.history.post[0].headers?.['X-CSRFToken']).toBe('new')
})

it('uses a fresh mask for cross-origin writes only at the configured API origin', async () => {
  vi.stubEnv('VITE_API_BASE_URL', 'https://api.example/api/v1')
  vi.resetModules()
  const { api: split } = await import('../src/lib/api/client')
  const remote = new MockAdapter(split, { onNoMatch: 'throwException' })
  try {
    remote.onGet('/auth/csrf/').replyOnce(503).onGet('/auth/csrf/').replyOnce(200, { csrfToken: 'first' })
      .onGet('/auth/csrf/').reply(200, { csrfToken: 'rotated' })
    remote.onPost().reply(200)
    const { postSession } = await import('../src/lib/api/client')
    await expect(postSession('/auth/logout/')).rejects.toThrow()
    expect(remote.history.post).toHaveLength(0)
    await postSession('/auth/logout/')
    await Promise.all([split.post('/auth/token/refresh/', null), split.post('/auth/logout/')])
    await split.post('https://other.example/elsewhere', {})
    await expect(split.post('//other.example/elsewhere', {}, { sessionPost: true })).rejects.toThrow()
    expect(remote.history.get).toHaveLength(3)
    expect(remote.history.post.map(request => request.headers?.['X-CSRFToken'])).toEqual(['first', 'rotated', 'rotated', undefined])
  } finally {
    remote.restore()
  }
})
