// @vitest-environment node
import { describe, expect, it, vi } from 'vitest'
import { signInToDemo } from '../scripts/demo-session.mjs'
import type { Page } from '@playwright/test'

// Helpers use Playwright assertions; keep these request-level regressions in
// the unit suite without invoking the screenshot runner or a demo server.
vi.mock('@playwright/test', async () => ({ expect: (await import('vitest')).expect }))

import { accessCookie, API_BASE, DEMO_ZEV_NAME, USER, getAdminToken, pinDemoZev } from '../screenshots/helpers'

function mockPage(cookieValues: Array<string | undefined>, status = 200) {
  const cookies = vi.fn()
  for (const value of cookieValues) {
    cookies.mockResolvedValueOnce(value ? [{ name: 'openzev_access', value }] : [])
  }
  const post = vi.fn().mockResolvedValue({ ok: () => status === 200, status: () => status, json: async () => ({}) })
  const get = vi.fn()
    .mockResolvedValueOnce({ ok: () => true, json: async () => ({ csrfToken: 'masked' }) })
    .mockResolvedValue({ ok: () => true, json: async () => ({ email: USER, role: 'admin' }) })
  const page = {
    context: () => ({ cookies }),
    request: { post, get },
  } as unknown as Page
  return { page, cookies, post, get }
}

describe('screenshot authentication', () => {
  it.each(['base', 'api'])('refuses a non-loopback %s before sending credentials', async field => {
    const { page, post } = mockPage([])
    await expect(signInToDemo(page.request, {
      base: 'http://localhost', api: API_BASE, email: USER, role: 'admin', password: 'example',
      codeVariable: 'SCREENSHOT_MFA_CODE', [field]: 'https://other.example',
    })).rejects.toThrow('isolated loopback demo')
    expect(post).not.toHaveBeenCalled()
  })

  it('prefers a production session over a stale debug cookie', () => {
    expect(accessCookie([
      { name: 'openzev_access', value: 'old' }, { name: '__Host-openzev_access', value: 'current' },
    ])?.value).toBe('current')
  })

  it('reuses the saved API cookie without spending another login', async () => {
    const { page, cookies, post } = mockPage(['saved-access'])
    await expect(getAdminToken(page)).resolves.toBe('saved-access')
    expect(cookies).toHaveBeenCalledWith(API_BASE)
    expect(post).not.toHaveBeenCalled()
  })

  it('logs in exactly once when the context has no API access cookie', async () => {
    const { page, get, post } = mockPage([undefined, 'new-access'])
    await expect(getAdminToken(page)).resolves.toBe('new-access')
    expect(get).toHaveBeenCalledWith(`${API_BASE}/auth/csrf/`, { maxRedirects: 0 })
    expect(post).toHaveBeenCalledExactlyOnceWith(`${API_BASE}/auth/token/`, {
      data: { email: expect.any(String), password: expect.any(String) },
      headers: { Origin: new URL(API_BASE).origin, 'X-CSRFToken': 'masked' },
      maxRedirects: 0,
    })
  })

  it('finishes a demo MFA challenge and verifies the profile before using the cookie', async () => {
    const { page, post, get } = mockPage([undefined, 'verified'])
    post.mockResolvedValueOnce({
      ok: () => true, status: () => 200, json: async () => ({ mfa_required: true, mfa_token: 'pending' }),
    })
    vi.stubEnv('SCREENSHOT_MFA_CODE', 'example')
    try {
      await expect(getAdminToken(page)).resolves.toBe('verified')
      expect(post).toHaveBeenLastCalledWith(`${API_BASE}/auth/token/mfa/`, {
        maxRedirects: 0,
        headers: { Origin: new URL(API_BASE).origin, 'X-CSRFToken': 'masked' },
        data: { mfa_token: 'pending', code: 'example' },
      })
      expect(get).toHaveBeenCalledWith(`${API_BASE}/auth/me/`, { maxRedirects: 0 })
    } finally {
      vi.unstubAllEnvs()
    }
  })

  it('refuses a different administrator account', async () => {
    const { page, get } = mockPage([undefined, 'other'])
    get.mockResolvedValueOnce({ ok: () => true, json: async () => ({ email: 'other@example.test', role: 'admin' }) })
    await expect(getAdminToken(page)).rejects.toThrow('complete password and MFA setup')
  })

  it('refuses a setup-only administrator cookie', async () => {
    const { page, get } = mockPage([undefined, 'restricted'])
    get.mockResolvedValueOnce({ ok: () => true, json: async () => ({ email: USER, role: 'admin', privileged_mfa: 'enrol' }) })
    await expect(getAdminToken(page)).rejects.toThrow('complete password and MFA setup')
  })

  it('reports a throttled login without retrying it', async () => {
    const { page, post } = mockPage([undefined], 429)
    await expect(getAdminToken(page)).rejects.toThrow('Demo login failed (429)')
    expect(post).toHaveBeenCalledTimes(1)
  })

  it('fails if a successful login does not set the access cookie', async () => {
    const { page, post } = mockPage([undefined, undefined])
    await expect(getAdminToken(page)).rejects.toThrow('Access cookie missing after login')
    expect(post).toHaveBeenCalledTimes(1)
  })
})

describe('screenshot demo ZEV pinning', () => {
  function mockPinPage(zevName: string | null) {
    const cookies = vi.fn().mockResolvedValue([{ name: 'openzev_access', value: 'saved-access' }])
    const get = vi.fn().mockResolvedValue({
      ok: () => true,
      status: () => 200,
      json: async () => (zevName === null ? { results: [] } : { results: [{ id: 'zev-1', name: zevName }] }),
    })
    const patch = vi.fn().mockResolvedValue({ ok: () => true, status: () => 200 })
    const addInitScript = vi.fn()
    const page = {
      context: () => ({ cookies }),
      request: { get, patch },
      addInitScript,
    } as unknown as Page
    return { page, get, patch, addInitScript }
  }

  it('persists the demo ZEV via the server-side preference, not browser storage', async () => {
    const { page, patch, addInitScript } = mockPinPage(DEMO_ZEV_NAME)
    await expect(pinDemoZev(page)).resolves.toBe(true)
    expect(patch).toHaveBeenCalledExactlyOnceWith(`${API_BASE}/auth/me/`, {
      headers: { Authorization: 'Bearer saved-access' },
      data: { preferred_zev: 'zev-1' },
    })
    expect(addInitScript).not.toHaveBeenCalled()
  })

  it('returns false without persisting when the demo ZEV is missing', async () => {
    const { page, patch } = mockPinPage(null)
    await expect(pinDemoZev(page)).resolves.toBe(false)
    expect(patch).not.toHaveBeenCalled()
  })
})
