import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api } from '../src/lib/api/client'
import {
  login, oauthLoginInitiate, oauthTokenExchange, passkeyAuthenticateBegin,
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
  })
})

it('shares an in-flight bootstrap and never retries a failed sign-in', async () => {
  mock.onGet('/auth/csrf/').reply(200, { csrfToken: 'masked' })
  mock.onPost().reply(401)
  await Promise.allSettled([consumeMagicLink('one'), consumeOnboardingLink('two', 'secret')])
  expect(mock.history.get).toHaveLength(1)
  expect(mock.history.post.map(({ url }) => url)).toEqual(['/public/magic-link/consume/', '/public/onboarding/consume/'])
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
    remote.onGet('/auth/csrf/').replyOnce(200, { csrfToken: 'first' })
      .onGet('/auth/csrf/').reply(200, { csrfToken: 'rotated' })
    remote.onPost().reply(200)
    await split.post('/auth/token/', {}, { signIn: true })
    await split.post('/auth/token/refresh/', null)
    await split.post('https://other.example/elsewhere', {})
    await expect(split.post('//other.example/elsewhere', {}, { signIn: true })).rejects.toThrow()
    expect(remote.history.get).toHaveLength(2)
    expect(remote.history.post.map(request => request.headers?.['X-CSRFToken'])).toEqual(['first', 'rotated', undefined])
  } finally {
    remote.restore()
  }
})
