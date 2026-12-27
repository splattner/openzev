import MockAdapter from 'axios-mock-adapter'
import { afterEach, expect, it, vi } from 'vitest'
import { contentSecurityPolicy } from '../scripts/browser-policy'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllEnvs()
  vi.resetModules()
})

it('only adds the configured API origin to connect-src', () => {
  const policy = contentSecurityPolicy()
  expect(policy).toContain("connect-src 'self'")
  expect(contentSecurityPolicy('https://api.example.test:8443/api/v1')).toBe(
    policy.replace("connect-src 'self'", "connect-src 'self' https://api.example.test:8443"),
  )
  expect(contentSecurityPolicy('http://localhost:8001/api/v1')).toContain("connect-src 'self' http://localhost:8001")
  for (const base of ['', 'https://[::1]/api/v1', '//api.example.test', 'http://api.example.test', 'https://*.example.test',
    'https://user@api.example.test', 'https://api.example.test;test', 'https://$host']) {
    expect(() => contentSecurityPolicy(base)).toThrow()
  }
})

it('selects the live CSRF name on each request, including refresh and a mixed-cookie upgrade', async () => {
  const cookie = vi.spyOn(document, 'cookie', 'get').mockReturnValue('csrftoken=dev; \u2000__Host-csrftoken=invalid')
  const { api } = await import('../src/lib/api/client')
  const mock = new MockAdapter(api)
  mock.onAny().reply(200)
  await api.post('/auth/token/')
  cookie.mockReturnValue('csrftoken=old; __Host-csrftoken=new')
  await api.post('/auth/token/refresh/')
  cookie.mockReturnValue('__Host-csrftoken=rotated')
  await api.post('/auth/logout/')
  expect(mock.history.post.map(request => request.xsrfCookieName)).toEqual([
    'csrftoken', '__Host-csrftoken', '__Host-csrftoken',
  ])
})

it('only opts in to cross-port CSRF for the configured API on the same host', async () => {
  const origin = `${location.protocol}//${location.hostname}:8001`
  vi.stubEnv('VITE_API_BASE_URL', origin + '/api/v1')
  const { api } = await import('../src/lib/api/client')
  const mock = new MockAdapter(api)
  mock.onAny().reply(200)
  await api.post('/auth/token/refresh/')
  await api.post('https://other.example.test/api/')
  await api.post(origin + '/api/', null, { withXSRFToken: false })
  expect(mock.history.post.map(request => request.withXSRFToken)).toEqual([true, false, false])
})
