import { expect, test } from '@playwright/test'
import { apiErrors, mockApi } from './page-anatomy-fixtures'
import type { DemandInput, DemandResult } from '../src/types/api'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

for (const role of ['manager', 'viewer'] as const) {
  test(`monthly demand review as ${role}`, async ({ page }) => {
    await page.setViewportSize({ width: role === 'manager' ? 400 : 1360, height: 890 })
    await mockApi(page, { populated: true, role })
    const requests: DemandInput[] = []
    const tariff = {
      zev: '42', name: 'Monthly connection', category: 'grid_fees', billing_mode: 'demand', energy_type: null,
    }
    await page.route('**/api/v1/tariffs/tariffs/series/**', route => route.fulfill({ json: [{
      ...tariff, version_count: 1, active_version_id: 't1', gaps: [], versions: [{
        ...tariff, id: 't1', valid_from: '2025-01-01', valid_to: null, fixed_price_chf: null,
        price_chf_per_kw: '7.00000', split_key: 'equal', notes: '', periods: [], confirmed_months: [],
      }],
    }] }))
    await page.route('**/api/v1/tariffs/tariffs/t1/demand/', route => {
      const input = route.request().postDataJSON() as DemandInput
      requests.push(input)
      return route.fulfill({ json: {
        month: input.month, reference: 'Operator Jan', connection: 'Point A', peak_at: '', peak_kw: '18',
        minimum_kw: '30', net_chf: '210', vat_rate: '0', substitutes: 0, previous_digest: 'b'.repeat(64),
        source: 'statement', digest: 'a'.repeat(64), confirmed: input.operation === 'confirm',
        billable_kw: '30', price_chf_per_kw: '7.00000', total_chf: '210', grid_kwh: '600', vat_mode: 'not_registered',
        shares: [{ participant: '4fddfc95-267b-412c-8997-4fa7fd7b1783', name: 'Participant A', embedded_vat: '0.00', grid_kwh: '600', amount_chf: '210' }],
      } satisfies DemandResult })
    })
    await page.goto('/tariffs')
    await page.getByRole('button', { name: tariff.name, exact: true }).first().press('Enter')
    await expect(page.getByText(/Use whole Swiss months/).first()).toBeVisible()
    const review = page.getByRole('button', { name: 'Review monthly demand' })
    if (role === 'viewer') {
      await expect(review).toHaveCount(0)
    } else {
      await review.press('Enter')
      const dialog = page.getByRole('dialog', { name: 'Review monthly demand' })
      await dialog.getByLabel('Completed month').fill('2026-01')
      await dialog.getByLabel('Operator bill reference').fill('Operator Jan')
      await dialog.getByLabel('Connection ID').fill('Point A')
      await dialog.getByLabel('Minimum kW').fill('30')
      await dialog.getByLabel('Net demand charge').fill('210')
      await dialog.getByLabel('Measured peak').fill('18')
      await dialog.getByRole('button', { name: 'Preview allocation' }).press('Enter')
      await expect(dialog.getByText(/Participant A/)).toBeVisible()
      const confirm = dialog.getByRole('button', { name: 'Confirm month' })
      await expect(confirm).toBeDisabled()
      await dialog.getByRole('checkbox').press('Space')
      await confirm.press('Enter')
      await expect(dialog.getByRole('status').filter({ hasText: 'Month confirmed' })).toBeVisible()
      expect(requests.map(r => r.operation)).toEqual(['preview', 'confirm'])
      expect(requests[1]).toMatchObject({ verified: true, month: '2026-01-01', previous_digest: 'b'.repeat(64), digest: 'a'.repeat(64) })
      expect(requests[1]).not.toHaveProperty('shares')
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(400)
    }
    expect(apiErrors.get(page) ?? []).toEqual([])
  })
}
