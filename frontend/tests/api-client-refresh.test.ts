import i18next from 'i18next'
import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, bindPageSession } from '../src/lib/api/client'
import { logout, oauthTokenExchange, verifyEmail } from '../src/lib/api/auth'

describe('api refresh interceptor', () => {
  let apiMock: MockAdapter

  beforeEach(() => {
    apiMock = new MockAdapter(api)
    apiMock.onGet('/auth/csrf/').reply(200, { csrfToken: 'masked' })
  })

  afterEach(() => {
    bindPageSession()
    apiMock.restore()
  })

  it('uses the selected language for mail without overriding an explicit request header', async () => {
    const previous = i18next.language
    try {
      i18next.language = 'it'
      apiMock.onPost('/auth/register/').reply(201)
      await api.post('/auth/register/')
      await api.post('/auth/register/', {}, { headers: { 'Accept-Language': 'de' } })
      expect(apiMock.history.post.map((request) => request.headers?.['Accept-Language'])).toEqual(['it', 'de'])
    } finally {
      i18next.language = previous
    }
  })

  it('refreshes the session on 401 and retries the original request', async () => {
    apiMock
      .onGet('/protected')
      .replyOnce(401)
      .onGet('/protected')
      .reply(200, { ok: true })

    apiMock.onPost('/auth/token/refresh/').reply(200)

    const response = await api.get('/protected')

    expect(response.data.ok).toBe(true)
    // The refresh endpoint is called exactly once, with no body (the httpOnly cookie carries the token).
    expect(apiMock.history.post).toHaveLength(1)
    expect(apiMock.history.post[0].url).toBe('/auth/token/refresh/')
  })

  it('propagates the error when the refresh request fails', async () => {
    apiMock.onGet('/protected').replyOnce(401)
    apiMock.onPost('/auth/token/refresh/').reply(401)

    await expect(api.get('/protected')).rejects.toBeDefined()
  })

  it('does not attempt to refresh when the failing request targets an auth/token endpoint', async () => {
    apiMock.onPost('/auth/token/refresh/').reply(401)

    await expect(api.post('/auth/token/refresh/', null)).rejects.toBeDefined()
    // No recursive refresh call should be made — only the initial request.
    expect(apiMock.history.post).toHaveLength(1)
  })

  it('checks the winning cookies before replaying after a tab conflict', async () => {
    bindPageSession('same-login')
    apiMock.onGet('/protected').replyOnce(401).onGet('/protected').reply(200)
    apiMock.onPost('/auth/token/refresh/').reply(409, { code: 'refresh_conflict' })
    apiMock.onGet('/auth/me/sessions/activity/').reply(200)
    await api.get('/protected')
    expect(apiMock.history.get.map(config => config.url)).toEqual(['/protected', '/auth/me/sessions/activity/', '/protected'])
    expect(apiMock.history.post[0].headers?.['X-OpenZEV-Session']).toBe('same-login')
  })

  it('ends the outgoing page if a refresh collision resolves to another login', async () => {
    bindPageSession('outgoing')
    const ended = vi.fn()
    window.addEventListener('openzev:session-ended', ended, { once: true })
    apiMock.onPost('/protected').reply(401)
    apiMock.onPost('/auth/token/refresh/').reply(409, { code: 'refresh_conflict' })
    apiMock.onGet('/auth/me/sessions/activity/').reply(401, { code: 'session_changed' })
    await expect(api.post('/protected')).rejects.toBeDefined()
    expect(ended).toHaveBeenCalledWith(expect.objectContaining({ detail: 'changed' }))
    expect(apiMock.history.get).toHaveLength(1)
    expect(apiMock.history.post).toHaveLength(2)
  })

  it('drops a stale page locally without logging out the new account or replaying its write', async () => {
    bindPageSession('previous')
    let ended = false
    window.addEventListener('openzev:session-ended', () => { ended = true }, { once: true })
    apiMock.onPost('/protected').reply(401, { code: 'session_changed' })
    await expect(api.post('/protected')).rejects.toBeDefined()
    expect(ended).toBe(true)
    expect(apiMock.history.post).toHaveLength(1)
  })

  it('pins the identity read after completing verification to the response handle', async () => {
    bindPageSession('older')
    apiMock.onPost('/auth/verify-email/').reply(200, {}, { 'x-openzev-session': 'verified' })
    apiMock.onGet('/auth/me/').reply(200)
    await verifyEmail('signed')
    await api.get('/auth/me/')
    expect(apiMock.history.get.at(-1)?.headers?.['X-OpenZEV-Session']).toBe('verified')
  })

  it('never replays a pending anonymous boot request after a successful identity switch', async () => {
    let release!: () => void
    const pending = new Promise<[number]>(resolve => { release = () => resolve([401]) })
    apiMock.onGet('/auth/me/').reply(() => pending)
    apiMock.onPost('/auth/oauth/token-exchange/').reply(200)
    const boot = api.get('/auth/me/')
    await oauthTokenExchange('code')
    release()
    await expect(boot).rejects.toBeDefined()
    expect(apiMock.history.post).toHaveLength(1)
  })

  it('bounds waiting for a stalled cookie writer before attempting logout', async () => {
    vi.useFakeTimers()
    const previous = Object.getOwnPropertyDescriptor(navigator, 'locks')
    Object.defineProperty(navigator, 'locks', { configurable: true, value: {
      request: (_name: string, { signal }: { signal: AbortSignal }) =>
        new Promise((_, reject) => signal.addEventListener('abort', () => reject(signal.reason))),
    } })
    try {
      const result = expect(logout('original')).rejects.toBeDefined()
      await vi.advanceTimersByTimeAsync(15_000)
      await result
      expect(apiMock.history.post).toHaveLength(0)
    } finally {
      if (previous) Object.defineProperty(navigator, 'locks', previous)
      else Reflect.deleteProperty(navigator, 'locks')
      vi.useRealTimers()
    }
  })

  it('reuses one refresh request for concurrent 401 responses', async () => {
    apiMock.onGet('/protected-a').replyOnce(401).onGet('/protected-a').reply(200, { ok: 'a' })
    apiMock.onGet('/protected-b').replyOnce(401).onGet('/protected-b').reply(200, { ok: 'b' })
    apiMock.onPost('/auth/token/refresh/').reply(200)

    const [responseA, responseB] = await Promise.all([api.get('/protected-a'), api.get('/protected-b')])

    expect(responseA.data.ok).toBe('a')
    expect(responseB.data.ok).toBe('b')
    // A single shared refresh request should serve both concurrent failures.
    expect(apiMock.history.post).toHaveLength(1)
  })
})
