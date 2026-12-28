import { expect, test } from '@playwright/test'
import { mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

test('session review requires confirmation and signs out just the selected device', async ({ page }, testInfo) => {
  const errors = await mockApi(page, { role: 'manager', fakeTimers: true })
  const row = {
    id: 'local', device: 'Firefox', current: true, impersonation: false, started_at: '2026-10-02T11:30:00Z',
    last_active_at: '2026-10-02T11:59:00Z', expires_at: '2026-10-02T12:29:00Z',
  }
  const revocations: unknown[] = []
  await page.route('**/api/v1/auth/**', route => {
    const path = new URL(route.request().url()).pathname
    if (path.endsWith('/sessions/inspect/')) return route.fulfill({ json: {
      sessions: [row, { ...row, id: 'remote', device: 'Safari', current: false }], proof: 'approved',
    } })
    if (path.endsWith('/sessions/remote/revoke/')) {
      revocations.push(route.request().postDataJSON())
      return route.fulfill({ json: {} })
    }
    if (path.endsWith('/credentials/')) return route.fulfill({ json: { credentials: [] } })
    if (path.endsWith('/social-accounts/') || path.endsWith('/oauth/providers/')) return route.fulfill({ json: [] })
    return route.fallback()
  })
  await page.goto('/account?tab=security')
  const card = page.locator('.card').filter({ has: page.getByRole('heading', { name: 'Sessions', exact: true }) })
  await expect(card.getByText(/Safari/)).toHaveCount(0)
  await card.locator('input').fill('sample')
  await card.getByText('Review sessions').click()
  await expect(card.getByText(/This session/)).toBeVisible()
  for (const width of [1440, 400]) {
    await page.setViewportSize({ width, height: 940 })
    await card.scrollIntoViewIfNeeded()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`sessions-${width}.png`) })
  }
  await card.getByRole('button', { name: /Sign out Safari/ }).click()
  expect(revocations).toEqual([])
  await expect(page.locator('.confirm-dialog')).toBeVisible()
  await page.clock.fastForward(301_000)
  await expect(page.locator('.confirm-dialog')).toHaveCount(0)
  await expect(card.getByText(/Safari/)).toHaveCount(0)
  await card.locator('input').fill('sample')
  await card.getByText('Review sessions').click()
  await card.getByRole('button', { name: /Sign out Safari/ }).click()
  await page.locator('.confirm-dialog .button-danger').click()
  await expect(card.getByText('Review sessions')).toBeVisible()
  await expect.poll(() => revocations).toEqual([{ proof: 'approved' }])
  expect(errors).toEqual([])
})

test('a trusted interaction during a visibility check can dismiss the expiry warning', async ({ page }) => {
  const errors = await mockApi(page, { role: 'manager', impersonating: true, sessionSeconds: 90 })
  const checking = Promise.withResolvers<void>()
  const resume = Promise.withResolvers<void>()
  const calls: string[] = []
  await page.route('**/api/v1/auth/me/sessions/activity/', async route => {
    const method = route.request().method()
    calls.push(method)
    if (method === 'GET') {
      checking.resolve()
      await resume.promise
    }
    await route.fulfill({ json: { remaining_seconds: method === 'GET' ? 90 : 1800 } })
  })
  await page.goto('/')
  const warning = page.getByText(/Your session ends soon/)
  await expect(warning).toBeVisible()
  // Input on Stop must not extend the session about to be retired.
  await page.getByRole('button', { name: 'Stop', exact: true }).press('Shift')
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')))
  await checking.promise
  await page.locator('#main-content').press('Tab')
  resume.resolve()
  await expect(warning).toHaveCount(0)
  expect(calls).toEqual(['GET', 'POST'])
  expect(errors).toEqual([])
})

test('without Web Locks a new login waits for an older refresh response in another tab', async ({ context, page }) => {
  await context.addInitScript(() => {
    Object.defineProperty(navigator, 'locks', { value: undefined })
    const get = IDBObjectStore.prototype.get
    IDBObjectStore.prototype.get = function (key) {
      if (this.name === 'writers') document.documentElement.dataset.waiting = 'true'
      return get.call(this, key)
    }
  })
  const incoming = await context.newPage()
  const release = Promise.withResolvers<void>()
  const started = Promise.withResolvers<void>()
  const order: string[] = []
  await mockApi(page, { role: 'manager' })
  await mockApi(incoming, { role: 'manager' })
  await incoming.route('**/api/v1/auth/csrf/', route => route.fulfill({ json: { csrfToken: 'masked' } }))
  await page.route('**/api/v1/auth/me/', route => route.fulfill({ status: 401, json: {} }), { times: 1 })
  await page.route('**/api/v1/auth/token/refresh/', async route => {
    started.resolve()
    await release.promise
    order.push('refresh')
    await route.fulfill({ json: {} })
  })
  await incoming.route('**/api/v1/auth/verify-email/', route => {
    order.push('login')
    return route.fulfill({ json: { purpose: 'invitation' } })
  })
  await page.goto('/')
  await started.promise
  await incoming.goto('/verify-email?token=sample')
  try {
    await incoming.locator('html[data-waiting="true"]').waitFor({ state: 'attached' })
    expect(order).toEqual([])
  } finally {
    release.resolve()
  }
  await expect.poll(() => order).toEqual(['refresh', 'login'])
})
