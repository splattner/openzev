import { expect, test, type Page } from '@playwright/test'
import { apiErrors, mockApi, type ApiState } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH', hasTouch: true })
test.afterEach(({ page }) => expect(apiErrors.get(page)).toEqual([]))

const zevs = [{ id: '42', name: 'Review ZEV' }, { id: '43', name: 'Bergblick' }]

const overview = (page: Page) => page.waitForResponse(response =>
  new URL(response.url()).pathname.endsWith('/invoices/invoices/period-overview/') && response.ok())

test('an invoice notification takes keyboard focus to the source community and period', async ({ page }) => {
  const state: ApiState = { role: 'manager', zevs, preferred: '42', invoicePeriod: ['2026-02-01', '2026-02-28'] }
  await mockApi(page, state)
  await page.route('**/api/v1/notifications/', route => route.fulfill({ json: {
    count: 1, next: null, previous: null, results: [{
      id: 'n1', type: 'invoices.generated', audience: 'manager', zev: '43', zev_name: 'Bergblick',
      target_type: 'period', target_id: '2026-02-01:2026-02-28',
      payload: { period_start: '2026-02-01', period_end: '2026-02-28', created: 10, failed: 0 },
      created_at: '2026-10-02T10:00:00Z', read_at: '2026-10-02T10:10:00Z',
    }],
  } }))
  await page.goto('/participants')
  await page.locator('.notification-bell-trigger').press('Enter')
  await expect(page.locator('.notification-item')).toContainText('Bergblick')
  state.expectedScope = '43'
  const [opened] = await Promise.all([overview(page), page.locator('.notification-item').press('Enter')])
  await opened.finished()
  await expect(page).toHaveURL(/\/billing\/invoices\?period_start=2026-02-01&period_end=2026-02-28$/)
  await expect(page.locator('main h1')).toBeFocused()
  await expect(page.locator('.community-switch')).toContainText('Bergblick')
  const [reloaded] = await Promise.all([overview(page), page.reload()])
  await reloaded.finished()
  await expect(page.locator('.community-switch')).toContainText('Bergblick')
  expect(state.preferred).toBe('42')
})

test('retrying a direct notification link focuses the destination after recovery', async ({ page }) => {
  const expectedFailures = new Set<string>()
  await mockApi(page, {
    role: 'manager', zevs, preferred: '42', expectedScope: '43', invoicePeriod: ['2026-01-01', '2026-01-31'],
    expectedFailures,
  })
  let reads = 0
  await page.route('**/api/v1/auth/me/', route => {
    if (++reads !== 2) return route.fallback()
    expectedFailures.add(route.request().url())
    return route.fulfill({ status: 503, json: {} })
  })
  await page.goto('/billing/invoices?zev=43&period_start=2026-01-01&period_end=2026-01-31')
  await expect(page.getByRole('button', { name: 'Retry' })).toBeFocused()
  const [retried] = await Promise.all([overview(page), page.keyboard.press('Enter')])
  await retried.finished()
  await expect(page.locator('main h1')).toBeFocused()
  await expect(page.locator('.community-switch')).toContainText('Bergblick')
})

test('opening a new delivery refreshes and focuses an already open inbox', async ({ page }) => {
  const state: ApiState = { role: 'participant', preferred: '42', zevs, populated: true, invoices: [] }
  await mockApi(page, state)
  await page.route('**/api/v1/notifications/', route => route.fulfill({ json: {
    count: 1, next: null, previous: null, results: [{
      id: 'n1', type: 'invoice.sent', audience: 'participant', zev: '42', zev_name: 'Review ZEV',
      target_type: 'invoice', target_id: 'i1', payload: { invoice_number: 'INV-100' },
      created_at: '2026-10-02T10:00:00Z', read_at: '2026-10-02T10:10:00Z',
    }],
  } }))
  await page.goto('/me/documents')
  await page.locator('.notification-bell-trigger').press('Enter')
  await expect(page.locator('.notification-item')).toBeVisible()
  state.invoices = [{
    id: 'i1', invoice_number: 'INV-100', zev: '42', zev_name: 'Review ZEV', participant: 'p42',
    participant_name: 'Review User', status: 'sent', total_chf: '50.00',
  }]
  await page.locator('.notification-item').press('Enter')
  await expect(page.locator('main h1')).toBeFocused()
  await expect(page.locator('main table')).toContainText('INV-100')
})
