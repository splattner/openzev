import { expect, test } from '@playwright/test'
import type { MyCredentialsResponse } from '../src/types/api'
import { apiErrors, mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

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
