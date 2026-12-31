/** The image job supplies nginx. Browser CI uses the same policy with Vite preview. */
import { expect, test, type Page } from '@playwright/test'
import { fileURLToPath } from 'node:url'
import { contentSecurityPolicy } from '../scripts/browser-policy'
import type { Building } from '../src/types/api'
import { assertPdfLoaded } from './helpers'
import { mockApi } from './page-anatomy-fixtures'

const site = 'https://app.example.test'
test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

test.beforeEach(async ({ page, baseURL }) => {
  // A secure browser origin for WebAuthn and __Host- cookies. All resources
  // come from the local build, with API and third-party requests mocked.
  await page.route(site + '/**', async route => {
    const url = new URL(route.request().url())
    const response = await page.request.get(new URL(url.pathname + url.search, baseURL).href, {
      headers: { 'Accept-Encoding': 'identity' },
    })
    if (route.request().resourceType() !== 'document') return route.fulfill({ response })
    expect(response.headers()['content-security-policy']).toBe(contentSecurityPolicy())
    expect(response.headers()['referrer-policy']).toBe('no-referrer')
    expect(response.headers()['x-content-type-options']).toBe('nosniff')
    return route.fulfill({ response })
  })
})

test('native PDF viewer renders an authenticated document in a blob frame', async ({ page }) => {
  const errors = await mockApi(page, { role: 'participant' })
  await page.route('**/api/v1/inbox/documents/?*', route => route.fulfill({ json: {
    count: 1, next: null, previous: null, results: [{
      id: 'statement', kind: 'annual_statement', participant: 'p42', zev: '42',
      period_start: '2025-01-01', period_end: '2025-12-31', delivered_at: '2026-01-15T10:00:00Z',
      superseded_at: null, withdrawn_at: null, file_name: 'statement.pdf',
    }],
  } }))
  await page.route('**/api/v1/inbox/documents/statement/file/', route => route.fulfill({
    contentType: 'application/pdf', path: fileURLToPath(new URL('./fixtures/pdf-helper.pdf', import.meta.url)),
  }))
  await page.goto(site + '/me/statement?year=2025')
  await expect(page.locator('main iframe')).toHaveAttribute('src', /^blob:/)
  await assertPdfLoaded(page)
  const newTab = page.context().waitForEvent('page')
  await page.locator('.pdf-frame a[target="_blank"]').click()
  await assertPdfLoaded(await newTab)
  expect(errors).toEqual([])
})

test('the buildings map loads configured HTTPS tiles with only the origin as referrer', async ({ page }) => {
  const errors = await mockApi(page)
  await page.route('**/api/v1/zev/participants/geocoding-enabled/', route => route.fulfill({ json: {
    enabled: true, tiles: { url: 'https://tiles.example.test/{z}/{x}/{y}.png', attribution: 'Tiles' },
  } }))
  await page.route('**/api/v1/zev/buildings/?*', route => route.fulfill({ json: {
    count: 1, next: null, previous: null, results: [{
      id: 'building', zev: '42', name: 'House', address_line1: 'Street 1', address_line2: '', city: 'Bern', postal_code: '3000',
      egid: null, notes: '', latitude: null, longitude: null, metering_point_count: 1, created_at: '', updated_at: '',
      current_participants: [], building_footprint: { type: 'Polygon', coordinates: [
        [[7.4, 46.9], [7.401, 46.9], [7.401, 46.901], [7.4, 46.9]],
      ] },
    } satisfies Building],
  } }))
  const referrers = new Set<string>()
  await page.route('https://tiles.example.test/**', route => {
    referrers.add(route.request().headers().referer)
    return route.fulfill({ contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>' })
  })
  await page.goto(site + '/participants?scope=example')
  await expect(page.locator('.leaflet-tile-loaded').first()).toBeVisible()
  expect([...referrers]).toEqual([site + '/'])
  expect(errors).toEqual([])
})

async function openLogin(page: Page) {
  const errors = await mockApi(page, { role: 'participant', requireAccessCookie: true })
  await page.context().addCookies(['openzev_access', 'openzev_refresh'].map(name => ({
    url: site, name, value: 'legacy', httpOnly: true, secure: true,
  })))
  await page.route('**/api/v1/auth/csrf/', route => route.fulfill({ json: { csrfToken: 'masked' } }))
  await page.route('**/api/v1/auth/registration-enabled/', route => route.fulfill({ json: { enabled: false } }))
  await page.route('**/api/v1/auth/oauth/providers/', route => route.fulfill({ json: [{ name: 'example', display_name: 'Example IdP' }] }))
  const signedOut = page.waitForResponse('**/auth/token/refresh/')
  await page.goto(site + '/login')
  expect((await signedOut).status()).toBe(401)
  return errors
}

const signedIn = {
  headers: { 'Set-Cookie': '__Host-openzev_access=test; Secure; HttpOnly; SameSite=Lax; Path=/' }, json: {},
}

test('a refresh cookie restores the session after the access cookie expires', async ({ page }) => {
  const errors = await mockApi(page, { role: 'participant', requireAccessCookie: true })
  await page.context().addCookies([
    { url: site, name: '__Host-openzev_refresh', value: 'valid', httpOnly: true, secure: true },
    { url: site, name: '__Host-csrftoken', value: 'current', secure: true },
  ])
  const refresh = page.waitForRequest('**/auth/token/refresh/')
  const identities: number[] = []
  page.on('response', response => {
    if (response.url() === site + '/api/v1/auth/me/') identities.push(response.status())
  })
  await page.goto(site + '/')
  expect((await refresh).headers()['x-csrftoken']).toBe('current')
  await expect(page.locator('main .stat-grid--wide')).toBeVisible()
  expect(identities).toEqual([401, 200])
  expect(errors).toEqual([])
})

test('passkey sign-in uses the current CSRF cookie', async ({ page }) => {
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('WebAuthn.enable')
  await cdp.send('WebAuthn.addVirtualAuthenticator', { options: {
    protocol: 'ctap2', transport: 'internal', hasResidentKey: true, hasUserVerification: true, isUserVerified: true,
  } })
  const errors = await openLogin(page)
  await page.route('**/api/v1/auth/passkeys/authenticate/complete/', route => route.fulfill(signedIn))
  const passkey = page.getByRole('button', { name: 'Sign in with a passkey' })
  for (const width of [1440, 400]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(passkey).toBeVisible()
  }
  const credentialId = await page.evaluate(async () => {
    document.cookie = 'csrftoken=legacy; Path=/'
    document.cookie = '__Host-csrftoken=current; Secure; Path=/'
    const credential = await navigator.credentials.create({ publicKey: {
      challenge: new Uint8Array(32), rp: { name: 'Test' },
      user: { id: new Uint8Array([1]), name: 'user', displayName: 'User' },
      pubKeyCredParams: [{ type: 'public-key', alg: -7 }],
      authenticatorSelection: { residentKey: 'required', userVerification: 'required' },
    } })
    return credential!.id
  })
  await page.route('**/api/v1/auth/passkeys/authenticate/begin/', route => route.fulfill({ json: {
    challenge: 'dGVzdA', userVerification: 'required', allowCredentials: [{ id: credentialId, type: 'public-key' }],
  } }))
  const completed = page.waitForRequest('**/auth/passkeys/authenticate/complete/')
  await passkey.click()
  expect((await completed).headers()['x-csrftoken']).toBe('masked')
  await expect(page).toHaveURL(site + '/')
  await expect(page.locator('main .stat-grid--wide')).toBeVisible()
  expect(errors).toEqual([])
})

test('OAuth navigation and code exchange establish a new session', async ({ page }) => {
  const errors = await openLogin(page)
  await page.route('**/auth/oauth/login/example/', route => route.fulfill({ json: { redirect_url: 'https://idp.example.test/authorize' } }))
  await page.route('https://idp.example.test/authorize', route => route.fulfill({
    contentType: 'text/html', body: `<a href="${site}/oauth/callback?code=one-use">Continue</a>`,
  }))
  await page.getByRole('button', { name: /Example IdP/ }).click()
  await expect(page.getByRole('link', { name: 'Continue' })).toBeVisible()
  const signedOut = page.waitForResponse('**/auth/token/refresh/')
  await page.route('**/auth/oauth/token-exchange/', async route => {
    await (await signedOut).finished()
    await route.fulfill(signedIn)
  })
  const exchange = page.waitForRequest('**/auth/oauth/token-exchange/')
  await page.getByRole('link', { name: 'Continue' }).click()
  expect((await exchange).postDataJSON()).toEqual({ code: 'one-use' })
  expect((await exchange).headers().referer).toBeUndefined()
  await expect(page).toHaveURL(site + '/')
  await expect(page.locator('main .stat-grid--wide')).toBeVisible()
  expect(errors).toEqual([])
})
