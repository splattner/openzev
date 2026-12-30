import { expect, test, type Route } from '@playwright/test'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

const invoice = {
  invoice_number: 'SON-00014', zev_name: 'ZEV Sonnenhof', participant_name: 'Anna Muster',
  period_start: '2026-01-01', period_end: '2026-03-31', status: 'sent', is_paid: false,
  due_date: '2026-04-30', credit_applied_chf: '0.00', amount_due_chf: '238.87', total_chf: '238.87',
  currency: 'CHF', language: 'en', energy_summary: null, has_pdf: true,
  items: [{ category: 'energy', description: 'Solar power', quantity: '320.5', unit: 'kWh', total_chf: '72.11' },
    { category: 'grid_fees', description: 'Grid fees', quantity: '1', unit: 'flat', total_chf: '166.76' }],
}
const marker = 'private-link-marker'
const root = '/api/v1/public/invoices/example/'

for (const separator of ['#', '?']) {
  test(`invoice ${separator}s link is scrubbed and each attachment requires the bearer`, async ({ page }) => {
    const requests: string[] = []
    const reads: [string, string | undefined][] = []
    let revoked = false
    page.on('request', request => {
      if (!request.isNavigationRequest() || separator === '#') requests.push(request.url())
      requests.push(request.headers().referer ?? '')
    })
    await page.route('**/api/v1/**', route => {
      const request = route.request()
      const path = new URL(request.url()).pathname
      if (path.startsWith(root)) {
        reads.push([path, request.headers().authorization])
        if (revoked) return route.fulfill({ status: 404, json: {} })
        if (path.endsWith('/pdf/')) return route.fulfill({ contentType: 'application/pdf', body: '%PDF-1.7' })
        return route.fulfill({ json: path === root ? invoice : { charts: [] } })
      }
      if (path.endsWith('/privacy-notice/')) return route.fulfill({ json: { en: 'Privacy' } })
      return route.fulfill({ json: null })
    })

    await page.goto(`/i/example${separator}s=${marker}`)
    const pdf = page.getByRole('button', { name: 'Invoice as PDF' })
    await expect(pdf).toBeVisible()
    await expect(page).toHaveURL(/\/i\/example$/)
    expect(await page.evaluate(() => JSON.stringify([history.state, localStorage, sessionStorage]))).not.toContain(marker)
    await expect.poll(() => reads.length).toBe(2)
    const download = page.waitForEvent('download')
    await pdf.click()
    expect((await download).suggestedFilename()).toBe('SON-00014.pdf')
    revoked = true
    await pdf.click()
    await expect(page.getByRole('alert')).toBeVisible()
    expect(reads).toEqual(['', 'charts/', 'pdf/', 'pdf/'].map(suffix => [root + suffix, `Bearer ${marker}`]))
    expect(requests.join(' ')).not.toContain(marker)

    await page.reload()
    await expect(page.getByRole('heading', { name: 'Invoice link unavailable', exact: true })).toBeVisible()
    expect(reads).toHaveLength(4)
  })
}

for (const [entry, endpoint, body] of [
  [`/join/example#s=${marker}`, 'public/onboarding/consume/', { prefix: 'example', s: marker }],
  [`/signin/#token=${marker}`, 'public/magic-link/consume/', { token: marker }],
  [`/signin/${marker}`, 'public/magic-link/consume/', { token: marker }],
  [`/verify-email#token=${marker}`, 'auth/verify-email/', { token: marker }],
  [`/confirm-email-change#token=${marker}`, 'auth/confirm-email-change/', { token: marker }],
  [`/reset-password?token=${marker}`, 'auth/password-reset/confirm/', { token: marker, new_password: 'sample-Password-3' }],
  [`/reset-password#token=${marker}`, 'auth/password-reset/confirm/', { token: marker, new_password: 'sample-Password-3' }],
] as const) {
  test(`cleans ${entry} before exchange, including on refusal`, async ({ page }) => {
    const leaks: string[] = []
    const exchanges: unknown[] = []
    page.on('request', request => {
      if (!request.isNavigationRequest() && request.url().includes(marker)) leaks.push('URL')
      if (request.headers().referer?.includes(marker)) leaks.push('Referer')
    })
    await page.route('**/api/v1/**', route => {
      if (route.request().url().endsWith('/auth/csrf/')) return route.fulfill({ json: { csrfToken: 'masked' } })
      const request = route.request()
      if (request.url().endsWith('/api/v1/' + endpoint)) {
        if (page.url().includes(marker)) leaks.push('address bar')
        exchanges.push(request.postDataJSON())
        return route.fulfill({ status: 400, json: {} })
      }
      if (request.url().endsWith('/privacy-notice/')) return route.fulfill({ json: { en: 'Privacy' } })
      return route.fulfill({ json: null })
    })

    await page.goto(entry)
    if (entry.startsWith('/reset-password')) {
      const inputs = page.locator('input[type=password]')
      await inputs.first().fill('sample-Password-3')
      await inputs.last().fill('sample-Password-3')
      await page.locator('button[type=submit]').click()
    }
    await expect.poll(() => exchanges).toEqual([body])
    await expect(page.locator('h1')).toBeVisible()
    expect(await page.evaluate(() => JSON.stringify([location.href, history.state, localStorage, sessionStorage]))).not.toContain(marker)
    expect(leaks).toEqual([])
  })
}

for (const status of [200, 401]) {
  test(`onboarding waits for a startup cookie refresh returning ${status}`, async ({ page }) => {
    const refresh = Promise.withResolvers<Route>()
    let boot = true
    let exchanges = 0
    await page.route('**/api/v1/**', async route => {
      if (route.request().url().endsWith('/auth/csrf/')) return route.fulfill({ json: { csrfToken: 'masked' } })
      const path = new URL(route.request().url()).pathname
      if (path.endsWith('/auth/me/') && boot) {
        boot = false
        return route.fulfill({ status: 401, json: {} })
      }
      if (path.endsWith('/auth/me/')) {
        const participant = (await route.request().headerValue('cookie'))?.includes('session=participant')
        return route.fulfill({ json: {
          id: participant ? 2 : 1, username: participant ? 'participant' : 'previous', role: 'user',
          email: participant ? 'participant@example.test' : 'previous@example.test', must_change_password: !!participant,
        } })
      }
      if (path.endsWith('/auth/token/refresh/')) return refresh.resolve(route)
      if (path.endsWith('/public/onboarding/consume/')) {
        exchanges++
        return route.fulfill({
          headers: { 'Set-Cookie': 'session=participant; Path=/; HttpOnly' },
          json: { zev_name: invoice.zev_name, participant_name: invoice.participant_name },
        })
      }
      if (path.endsWith('/privacy-notice/')) return route.fulfill({ json: { en: 'Privacy' } })
      return route.fulfill({ json: null })
    })
    await page.goto('/join/example#s=invitation')
    const request = await refresh.promise
    await expect(page).toHaveURL(/\/join\/example$/)
    await expect(page.locator('.verify-card [role=status]')).toBeVisible()
    expect(exchanges).toBe(0)
    await request.fulfill({
      status, json: {},
      headers: { 'Set-Cookie': status === 200 ? 'session=old; Path=/; HttpOnly' : 'session=; Path=/; Max-Age=0' },
    })
    await expect(page.getByRole('heading', { name: 'Welcome to ZEV Sonnenhof' })).toBeVisible()
    expect(exchanges).toBe(1)
    expect((await page.context().cookies()).find(cookie => cookie.name === 'session')?.value).toBe('participant')
    await page.getByRole('link', { name: 'Open my account' }).click()
    // Only the participant identity requires a password change.
    await expect(page).toHaveURL(/\/account$/)
  })
}

test('a later sign-in waits for the old response without inheriting its redirect or MFA state on Back', async ({ page }) => {
  const pending = Promise.withResolvers<Route>()
  const attempts: string[] = []
  let identityReads = 0
  await page.route('**/api/v1/**', route => {
    if (route.request().url().endsWith('/auth/csrf/')) return route.fulfill({ json: { csrfToken: 'masked' } })
    const request = route.request()
    if (request.url().endsWith('/auth/me/')) identityReads++
    if (request.url().endsWith('/public/magic-link/consume/')) {
      const { token } = request.postDataJSON()
      attempts.push(token)
      if (token === 'first') return pending.resolve(route)
      return route.fulfill({ json: { mfa_required: true, mfa_token: 'challenge', methods: ['totp'] } })
    }
    return route.fulfill({ json: null })
  })
  await page.clock.install()
  await page.goto('/signin/#token=first')
  const first = await pending.promise
  // Show the slow-link advice while the first exchange is still within its 15-second timeout.
  await page.clock.fastForward(11_000)
  await expect(page.getByRole('status')).toContainText('Check your connection')
  const visit = await page.evaluate(() => history.state.usr.linkVisit)
  await page.evaluate(() => { location.hash = 'token=second' })
  await page.waitForFunction(previous => history.state?.usr?.linkVisit && history.state.usr.linkVisit !== previous, visit)
  expect(attempts).toEqual(['first'])
  await first.fulfill({ json: { detail: 'Signed in.' } })
  const code = page.locator('input[autocomplete="one-time-code"]')
  await expect(code).toBeVisible()
  expect(attempts).toEqual(['first', 'second'])
  expect(identityReads).toBe(2) // Boot and the account for the first response's cookies.
  await page.goBack()
  await expect(code).toHaveCount(0)
  await expect(page.locator('h1')).toHaveText('Sign-in link unavailable')
  await page.goForward()
  await expect(page.locator('h1')).toHaveText('Sign-in link unavailable')
  expect(attempts).toEqual(['first', 'second'])
})

test('two reset links in the same tab do not share a password or replay on Back', async ({ page }) => {
  await page.route('**/api/v1/**', route => route.fulfill({ json: null }))
  await page.goto('/reset-password#token=one')
  const field = page.locator('input[type=password]').first()
  await field.fill('first-value')
  await page.evaluate(() => { location.hash = 'token=two' })
  await expect(field).toHaveValue('')
  await page.goBack()
  await expect(page.getByRole('alert')).toBeVisible()
  await expect(field).toHaveCount(0)
})
