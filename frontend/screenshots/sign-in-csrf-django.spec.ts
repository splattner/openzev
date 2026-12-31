import { expect, test } from '@playwright/test'
import { API_BASE, BASE, PASS, USER } from './helpers'

test.use({ storageState: { cookies: [], origins: [] } })

// Set the two screenshot URLs to the Vite and Django dev ports to exercise
// both origins. The compose stack exposes just the one public origin.
for (const origin of new Set([new URL(API_BASE).origin, new URL(BASE).origin])) {
  test(`Django rotates a fresh browser's CSRF cookie from ${origin}`, async ({ page, context }) => {
    // Supply only a blank document. All API traffic uses real browser fetch,
    // including CORS preflight, cookie storage and the browser's own Origin.
    const documentUrl = `${origin}/csrf-test-document`
    await page.route(documentUrl, route => route.fulfill({ contentType: 'text/html', body: '<!doctype html>' }))
    await page.goto(documentUrl)
    expect(await context.cookies(API_BASE)).toHaveLength(0)
    const results = await page.evaluate(async ({ api, email, password }) => {
      const bootstrap = async () => {
        const response = await fetch(`${api}/auth/csrf/`, { credentials: 'include' })
        return (await response.json()).csrfToken as string
      }
      const write = async (path: string, body: object, token?: string) => {
        const response = await fetch(api + path, {
          method: path === '/auth/me/' ? 'PATCH' : 'POST',
          credentials: 'include',
          redirect: 'error',
          headers: { 'Content-Type': 'application/json', ...(token && { 'X-CSRFToken': token }) },
          body: JSON.stringify(body),
        })
        return response.status
      }
      const rejected = await write('/auth/token/', {})
      const initial = await bootstrap()
      const signedIn = await write('/auth/token/', { email, password }, initial)
      // An empty profile patch updates no fields.
      const stale = await write('/auth/me/', {}, initial)
      const current = await write('/auth/me/', {}, await bootstrap())
      return { rejected, signedIn, stale, current }
    }, { api: API_BASE, email: USER, password: PASS })
    expect(results).toEqual({ rejected: 403, signedIn: 200, stale: 403, current: 200 })
    const cookies = await context.cookies(API_BASE)
    expect(cookies.some(cookie => cookie.name === 'openzev_access' && cookie.httpOnly)).toBe(true)
  })
}
