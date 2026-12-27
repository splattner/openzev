import { expect, test } from '@playwright/test'
import { collectBrowserErrors } from './helpers'

test.use({ storageState: { cookies: [], origins: [] } })

for (const width of [1440, 400]) {
  test(`password sign-in bootstraps a fresh browser before MFA at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 })
    const errors = collectBrowserErrors(page)
    const posts: Record<string, string>[] = []
    await page.route('**/api/v1/**', async route => {
      const request = route.request()
      switch (new URL(request.url()).pathname) {
        case '/api/v1/auth/me/': return route.fulfill({ json: null })
        case '/api/v1/auth/registration-enabled/': return route.fulfill({ json: { enabled: false } })
        case '/api/v1/auth/oauth/providers/': return route.fulfill({ json: [] })
        case '/api/v1/auth/csrf/':
          return route.fulfill({
            headers: { 'Set-Cookie': 'csrftoken=secret; Path=/; SameSite=Lax' },
            json: { csrfToken: 'masked' },
          })
        case '/api/v1/auth/token/':
          posts.push(await request.allHeaders())
          return route.fulfill({ json: { mfa_required: true, mfa_token: 'challenge', methods: ['totp'] } })
        default: return route.abort()
      }
    })
    await page.goto('/login')
    await page.locator('input[name=email]').fill('user@example.com')
    await page.locator('input[name=password]').fill('password')
    await page.locator('form button[type=submit]').click()
    await expect(page.locator('[autocomplete=one-time-code]')).toBeVisible()
    expect(posts).toHaveLength(1)
    expect(posts[0]['x-csrftoken']).toBe('masked')
    expect(posts[0].cookie).toContain('csrftoken=secret')
    expect(posts[0].origin).toBe(new URL(page.url()).origin)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    expect(errors).toEqual([])
  })
}
