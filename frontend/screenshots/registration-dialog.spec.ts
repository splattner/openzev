import { expect, test, type Page, type Route } from '@playwright/test'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

async function openLogin(page: Page, enabled: boolean, errors: string[]) {
  const publicResponses: Record<string, unknown> = {
    '/api/v1/auth/me/': null,
    '/api/v1/auth/oauth/providers/': [],
    '/api/v1/auth/registration-enabled/': { enabled },
  }
  await page.route(url => url.pathname.startsWith('/api/'), route => {
    const path = new URL(route.request().url()).pathname
    if (Object.hasOwn(publicResponses, path)) return route.fulfill({ json: publicResponses[path] })
    errors.push(`Unexpected API request: ${route.request().method()} ${path}`)
    return route.abort()
  })

  await page.goto('/login')
}

for (const enabled of [true, false]) {
  test(`tab order follows email, password and recovery with registration ${enabled ? 'on' : 'off'}`, async ({ page }) => {
    const errors: string[] = []
    await openLogin(page, enabled, errors)
    const email = page.getByLabel('Email address', { exact: true })
    const password = page.getByLabel('Password', { exact: true })
    const recovery = page.getByRole('link', { name: 'Forgot your password?' })
    const register = page.getByRole('button', { name: 'Create account', exact: true })
    for (const width of [1440, 721, 400, 320]) {
      await page.setViewportSize({ width, height: 800 })
      await email.focus()
      await page.keyboard.press('Tab')
      await expect(password).toBeFocused()
      await page.keyboard.press('Tab')
      await expect(recovery).toBeFocused()
      await expect(recovery).toBeInViewport({ ratio: 1 })
      await page.keyboard.press('Shift+Tab')
      await expect(password).toBeFocused()
      await page.keyboard.press('Shift+Tab')
      await expect(email).toBeFocused()
      await expect(register).toHaveCount(enabled ? 1 : 0)
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    }
    expect(errors).toEqual([])
  })
}

test('password limits preserve retry guidance and access to recovery', async ({ page }, testInfo) => {
  const errors: string[] = []
  const login = '/api/v1/auth/token/'
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => {
    if (message.type() === 'error' && !message.location().url.endsWith(login)) errors.push(message.text())
  })
  await openLogin(page, false, errors)
  await page.route('/api/v1/auth/csrf/', route => route.fulfill({
    headers: { 'Set-Cookie': 'csrftoken=secret; Path=/; SameSite=Lax' },
    json: { csrfToken: 'masked' },
  }))
  await page.getByLabel('Email address', { exact: true }).fill('login@example.test')
  const password = page.getByLabel('Password', { exact: true })
  await password.fill('example-only')
  const cases = [
    {
      status: 401, code: 'invalid_credentials',
      message: 'Sign-in failed. Check your email address and password. After several attempts, wait 30 seconds before trying again.',
    },
    { status: 429, code: 'throttled', message: 'Too many requests. Try again in 16 s.' },
    { status: 503, code: 'login_unavailable', message: 'Sign-in is temporarily unavailable. Try again later.' },
  ]
  for (const width of [1440, 400]) {
    await page.setViewportSize({ width, height: 900 })
    for (const { status, code, message } of cases) {
      await page.route(login, route => route.fulfill({
        status,
        headers: status === 429 ? { 'Retry-After': '16' } : undefined,
        json: { code, detail: 'Server error.', params: status === 429 ? { wait_seconds: 16 } : undefined },
      }), { times: 1 })
      await password.press('Enter')
      await expect(page.getByRole('alert')).toHaveText(message)
      await expect(password).toBeEditable()
      await expect(page.getByRole('link', { name: 'Forgot your password?' })).toBeInViewport({ ratio: 1 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
      await page.screenshot({ path: testInfo.outputPath(`login-${status}-${width}.png`) })
    }
  }
  expect(errors).toEqual([])
})

test('password reset gives inbox guidance without claiming delivery', async ({ page }) => {
  const errors: string[] = []
  await openLogin(page, false, errors)
  await page.route('**/api/v1/auth/password-reset/', route => route.fulfill({ status: 202, json: { detail: 'Accepted' } }))
  await page.getByRole('link', { name: 'Forgot your password?' }).click()
  await expect(page.getByRole('heading', { name: 'Reset your password' })).toBeVisible()
  await page.getByRole('textbox', { name: 'Email address' }).fill('recovery@example.test')
  await page.getByRole('button', { name: 'Send reset link' }).click()
  await expect(page.locator('form [role="status"]')).toHaveText(
    'If you can reset your password by email, check your inbox in a few minutes. The link works for one hour. Wait 15 minutes before requesting another.',
  )
  expect(errors).toEqual([])
})

test('public registration retains a pending request across dismissal', async ({ page }, testInfo) => {
  const registrationPath = '/api/v1/auth/register/'
  const address = 'signup@example.test'
  const requests: (string | null)[][] = []
  const errors: string[] = []
  page.on('pageerror', error => errors.push(error.message))
  page.on('console', message => {
    if (message.type() === 'error' && !message.location().url.endsWith(registrationPath)) errors.push(message.text())
  })
  page.on('request', request => {
    if (new URL(request.url()).pathname === registrationPath) requests.push([request.method(), request.postData()])
  })
  await openLogin(page, true, errors)
  const opener = page.getByRole('button', { name: 'Create account', exact: true })
  const dialog = page.getByRole('dialog', { name: 'Create your account' })
  const discard = page.getByRole('dialog', { name: 'Discard changes?' })
  const email = dialog.getByRole('textbox', { name: 'Email address' })
  const submit = dialog.getByRole('button', { name: 'Request verification link' })
  const status = dialog.getByRole('status')
  // The header ✕ comes first; the footer action is the last "Close".
  const close = dialog.getByRole('button', { name: 'Close', exact: true })
  const focusInside = () => dialog.evaluate(node => node.contains(document.activeElement))

  await opener.hover()
  await expect(opener).toHaveCSS('background-color', 'rgb(31, 92, 58)')
  await expect(opener).toHaveCSS('color', 'rgb(255, 255, 255)')
  await opener.click()
  await expect.poll(focusInside).toBe(true)
  await page.screenshot({ path: testInfo.outputPath('registration-1440.png') })
  for (const width of [400, 320]) {
    await page.setViewportSize({ width, height: 800 })
    await expect(email).toBeInViewport({ ratio: 1 })
    await expect(submit).toBeInViewport({ ratio: 1 })
    expect(await dialog.evaluate(node => node.scrollWidth <= node.clientWidth)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`registration-${width}.png`) })
  }
  await page.setViewportSize({ width: 1440, height: 900 })

  await email.fill('\u00a0')
  await page.keyboard.press('Escape')
  await expect(opener).toBeFocused()

  await opener.click()
  await email.fill(address)
  await page.keyboard.press('Escape')
  await discard.getByRole('button', { name: 'Keep editing' }).click()
  await expect(email).toHaveValue(address)
  await page.keyboard.press('Escape')
  await discard.getByRole('button', { name: 'Discard', exact: true }).click()
  await expect(opener).toBeFocused()

  await opener.click()
  await expect(email).toBeEmpty()
  expect(requests).toHaveLength(0)
  const first = Promise.withResolvers<Route>()
  await page.route(registrationPath, first.resolve, { times: 1 })
  await email.fill(address)
  await email.press('Enter')
  const failing = await first.promise
  await expect(dialog.getByRole('button', { name: 'Cancel' })).toHaveCount(0)
  await expect(close).toHaveCount(2)
  await close.last().click()
  await expect(opener).toBeFocused()
  await failing.abort('internetdisconnected')
  await expect(page.locator('.toast-error')).toHaveText('Request failed. Try again.')
  await opener.click()
  await expect(dialog.getByRole('alert')).toHaveText('Request failed. Try again.')
  await expect(email).toHaveValue(address)
  await expect(email).toBeEditable()

  const pending = Promise.withResolvers<Route>()
  await page.route(registrationPath, pending.resolve, { times: 1 })
  await submit.evaluate(button => {
    const form = (button as HTMLButtonElement).form!
    form.requestSubmit()
    form.requestSubmit()
  })
  const retry = await pending.promise
  await expect(status).toHaveText('Closing this dialog does not stop the action.')
  await page.keyboard.press('Escape')
  await expect(opener).toBeFocused()
  await opener.click()
  await expect(email).toHaveValue(address)
  await expect(email).not.toBeEditable()
  await expect(dialog.getByRole('button', { name: 'Loading...' })).toBeDisabled()
  await email.press('Enter')

  await retry.fulfill({ status: 201, json: { detail: 'server-response-marker' } })
  await expect(status).toHaveText('If this address can be used, check your inbox.')
  await expect.poll(focusInside).toBe(true)
  await page.screenshot({ path: testInfo.outputPath('registration-success-1440.png') })
  await expect(close).toHaveCount(2)
  await close.last().click()
  await expect(opener).toBeFocused()
  expect(requests).toEqual(Array(2).fill(['POST', JSON.stringify({ email: address })]))
  expect(errors).toEqual([])
})
