import { expect, test } from '@playwright/test'
import type { MyCredentialsResponse } from '../src/types/api'
import { apiErrors, mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

test('a verified signup can reset by email, sign in and create a ZEV after a profile failure', async ({ page }) => {
  await mockApi(page, { role: 'manager' })
  const email = 'review@example.test'
  const password = 'synthetic river meadow'
  const writes: string[] = []
  let failNextProfile = false
  let signedIn = false
  let created = false
  await page.route('**/api/v1/**', route => {
    const request = route.request()
    const path = new URL(request.url()).pathname.slice('/api/v1'.length)
    if (request.method() === 'POST') writes.push(path)
    switch (path) {
      case '/auth/csrf/': return route.fulfill({ json: { csrfToken: 'masked' } })
      case '/auth/me/':
        if (created) return route.fallback()
        if (signedIn) return route.fulfill({ json: {
          id: 1, email, role: 'user', must_change_password: false, may_create_zev: true, memberships: [],
        } })
        if (failNextProfile) {
          failNextProfile = false
          return route.fulfill({ status: 503, json: {} })
        }
        return route.fulfill({ json: null })
      case '/auth/verify-email/':
        failNextProfile = true
        return route.fulfill({ json: { purpose: 'signup' } })
      case '/auth/password-reset/':
        expect(request.postDataJSON()).toEqual({ email })
        return route.fulfill({ status: 202, json: {} })
      case '/auth/password-reset/confirm/':
        expect(request.postDataJSON()).toEqual({ token: 'reset', new_password: password })
        return route.fulfill({ json: {} })
      case '/auth/registration-enabled/': return route.fulfill({ json: { enabled: true } })
      case '/auth/oauth/providers/': return route.fulfill({ json: [] })
      case '/auth/token/':
        expect(request.postDataJSON()).toEqual({ email, password })
        signedIn = true
        return route.fulfill({ json: {} })
      case '/zev/zevs/self-setup/':
        expect(request.postDataJSON().name).toBe('Riverside')
        created = true
        return route.fulfill({ status: 201, json: { zev: { id: '42' }, owner_participant_id: 'p42' } })
      default: return route.fallback()
    }
  })

  await page.goto('/verify-email#token=signup')
  await expect(page.getByRole('button', { name: 'Retry' })).toBeVisible()
  await page.getByRole('link', { name: 'Reset your password' }).click()
  await page.locator('input[type=email]').fill(email)
  await page.getByRole('button', { name: 'Send reset link' }).click()
  await expect(page.locator('form [role=status]')).toContainText('check your inbox in a few minutes')

  await page.goto('/reset-password#token=reset')
  await page.locator('[name=newPassword]').fill(password)
  await page.locator('[name=confirmPassword]').fill(password)
  await page.getByRole('button', { name: 'Set password' }).click()
  await page.getByRole('link', { name: 'Go to sign-in' }).click()
  await page.locator('[name=email]').fill(email)
  await page.locator('[name=password]').fill(password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await page.locator('input[name=name]').fill('Riverside')
  await page.getByRole('button', { name: 'Create ZEV & finish' }).click()
  await expect(page.locator('#app-sidebar')).toBeAttached()
  expect(writes).toEqual([
    '/auth/verify-email/', '/auth/password-reset/', '/auth/password-reset/confirm/', '/auth/token/', '/zev/zevs/self-setup/',
  ])
})

for (const width of [1280, 400]) {
  test(`password setup precedes the shell at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 850 })
    await mockApi(page, { role: 'manager' })
    let pending = true
    const beforeSetup: string[] = []
    await page.route('**/api/v1/**', async route => {
      const request = route.request()
      const path = new URL(request.url()).pathname
      if (!pending) {
        // The tokens tab can mount between the profile refresh and the redirect home.
        if (request.method() === 'GET' && path.endsWith('/auth/me/credentials/')) {
          const json: MyCredentialsResponse = {
            credentials: [],
            can_create: { api_key: true, analytics: true, price_feed: true },
          }
          return route.fulfill({ json })
        }
        return route.fallback()
      }
      if (path.endsWith('/auth/me/')) return route.fulfill({ json: {
        id: 1, username: 'review', email: 'review@example.test', role: 'user',
        must_change_password: true, has_usable_password: true, memberships: [],
      } })
      if (path.endsWith('/auth/me/set-initial-password/')) {
        expect(request.postDataJSON()).toEqual({ new_password: 'Personal-password42!' })
        pending = false
        return route.fulfill({ json: {} })
      }
      beforeSetup.push(path)
      return route.fallback()
    })
    await page.goto('/account?tab=tokens')
    await expect(page.getByRole('heading', { name: 'Set your password' })).toBeVisible()
    await expect(page.locator('#app-sidebar, [role="tab"]')).toHaveCount(0)
    await expect(page.getByRole('link', { name: 'Forgot your password?' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    for (const input of await page.locator('input[type=password]').all()) await input.fill('Personal-password42!')
    await page.locator('button[type=submit]').click()
    await expect(page).toHaveURL('/')
    await expect(page.locator('#app-sidebar')).toBeAttached()
    expect(beforeSetup).toEqual([])
    expect(apiErrors.get(page)).toEqual([])
  })
}
