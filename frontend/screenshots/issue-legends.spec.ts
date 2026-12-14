import { expect, test } from '@playwright/test'
import { apiErrors, mockApi, type ApiState } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })
test.afterEach(({ page }) => expect(apiErrors.get(page) ?? []).toEqual([]))

const invoice = {
  id: '1', invoice_number: 'R-1', zev: '42', zev_name: 'Review ZEV',
  participant: 'p42', participant_name: 'Participant A', status: 'sent', total_chf: '10.00',
}

const screens: [string, ApiState][] = [
  ['/me/metering-points', { role: 'participant', meterCount: 2 }],
  ['/zev-settings/energy', { role: 'viewer' }],
  ['/zev-settings/people', { role: 'manager' }],
  ['/me/documents', { role: 'participant', invoices: [{ ...invoice, open_data_impact_count: 1 }] }],
  ['/admin/accounts/users', { overdueMfa: true }],
  ['/admin/zevs', {}], // No IBAN on the fixture community.
  ['/metering/points', { role: 'viewer', qualityPeriod: ['2026-09-02', '2026-10-01'] }],
]

for (const [path, state] of screens) {
  test(`the warning key accompanies the affected rows on ${path}`, async ({ page }) => {
    await mockApi(page, { populated: true, ...state })
    if (path === '/me/metering-points' || path === '/zev-settings/energy') {
      const points = ['mp42', 'mp42-2'].map(id => ({
        metering_point: id, meter_id: id, zev: '42', zev_name: 'Review ZEV', participant: 'p42', source: id,
      }))
      const sources = points.map((point, index) => ({
        id: point.source, zev: '42', target: 'metering_point', held_by: 'participant',
        metering_point: point.metering_point, metering_point_meter_id: point.meter_id,
        participant: 'p42', participant_name: 'Participant A', provider: 'push', label: point.meter_id,
        enabled: true, provides_history: true, status: index === 0 ? 'error' : 'ok', reconciliation: {},
      }))
      await page.route('**/metering/supplementary/sources/eligible/', route => route.fulfill({
        json: state.role === 'participant' ? points : [],
      }))
      await page.route('**/metering/supplementary/sources/', route => route.fulfill({
        json: { count: sources.length, next: null, previous: null, results: sources },
      }))
    }
    if (path === '/zev-settings/people') {
      await page.route('**/zev/zevs/42/access/**', route => route.fulfill({ json: [{
        id: 'grant', zev: '42', role: 'viewer', source: 'grant', is_active: true, valid_from: '2026-01-01', valid_to: null,
        user: { id: 2, email: 'pending@example.test', first_name: '', last_name: '', pending_invitation: true },
      }] }))
    }
    await page.goto(path)
    const list = page.locator('main .issue-scope').filter({ has: page.locator('.issue-text') })
    for (const width of [1440, 400]) {
      await page.setViewportSize({ width, height: 900 })
      await expect(list.locator('.issue-text:visible').first()).toBeVisible()
      const key = list.locator('.issue-legend, .metering-warning-key')
      await expect(key).toBeVisible()
      await expect(key).toHaveText('Needs attention')
    }
  })
}

test('the delivery key follows the filter even while the failure count remains', async ({ page }) => {
  await mockApi(page, { populated: true, role: 'viewer', invoices: [
    { ...invoice, last_email_status: 'failed' },
    { ...invoice, id: '2', invoice_number: 'R-2', last_email_status: 'sent' },
  ] })
  await page.goto('/billing/emails')
  const filter = page.locator('main .filter-bar select')
  const key = page.locator('main .issue-legend')
  for (const width of [1440, 400]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(key).toBeVisible()
    await filter.selectOption('sent')
    await expect(key).toBeHidden()
    await filter.selectOption('all')
    await expect(key).toBeVisible()
  }
})
