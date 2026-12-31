import { expect, test } from '@playwright/test'
import { mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] } })

test('the ElCom warning follows the standard selection without changing the import', async ({ page }) => {
  const errors = await mockApi(page)
  const url = 'https://operator.example/tariffs.json'
  const rate = (key: string, name: string, category: string, price: string) => ({
    key, name, category, billing_mode: 'energy', billing_mode_options: [], unrestricted_rate: true,
    energy_type: 'grid', fixed_price_chf: null, valid_from: '2027-01-01', valid_to: '2027-12-31',
    periods: [{ period_type: 'flat', price_chf_per_kwh: price, time_from: null, time_to: null, weekdays: '', months: '' }],
    standard_basegroup: category !== 'levies', series_name: name, status: 'new', warnings: [], recommended: category !== 'levies',
  })
  const grid = rate('grid', 'Grid usage', 'grid_fees', '0.11150')
  await page.route('**/api/v1/tariffs/imports/vse/preview/', route => route.fulfill({ json: {
    dso_name: 'Example Utility', source_url: url, document_digest: 'digest', errors: [],
    elcom_references: [{ year: 2027, category: 'H4', annual_kwh: 4500,
      reference_rp_per_kwh: '28.617', aidfee_rp_per_kwh: '2.300', charge_rp_per_kwh: '1.500' }],
    candidates: [
      { ...grid, key: 'capped', name: 'Earlier price', series_name: 'Earlier price', status: 'new_version',
        valid_from: '2026-01-01', effective_valid_to: '2026-12-31' },
      rate('energy', 'Electricity', 'energy', '0.11800'), grid,
      { ...grid, key: 'fee', name: 'Base fee', series_name: 'Base fee', billing_mode: 'shared_monthly_fee',
        energy_type: null, fixed_price_chf: '7.00', periods: [] },
      rate('local', 'Municipal fee', 'levies', '0.01500'),
    ],
  } }))
  const applyUrl = '**/api/v1/tariffs/imports/vse/apply/'
  await page.route(applyUrl, route => route.fulfill({ json: { created: [], skipped: [], errors: [] } }))
  await page.goto('/tariffs')
  await page.getByRole('button', { name: 'Import from grid operator' }).click()
  const modal = page.getByRole('dialog')
  await modal.locator('input[type="url"]').fill(url)
  await modal.getByRole('button', { name: 'Read document' }).click()
  const earlier = modal.getByRole('checkbox', { name: 'Earlier price' })
  await expect(earlier).toBeChecked()
  await modal.getByRole('combobox', { name: 'Filter by year' }).selectOption('2027')
  await expect(earlier).toHaveCount(0)
  await expect(modal.getByRole('button', { name: 'Import 3 tariffs' })).toBeEnabled()
  const warning = modal.getByText(/federal grid surcharge/)
  await expect(modal).toContainText('24.817 Rp./kWh')
  await expect(modal).toContainText('28.617 Rp./kWh')
  await expect(warning).toContainText('2.3 Rp./kWh')
  await page.setViewportSize({ width: 400, height: 900 })
  await expect(warning).toBeInViewport()
  await expect.poll(() => modal.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  await modal.getByRole('checkbox', { name: 'Municipal fee' }).check()
  await expect(modal).toContainText('26.317 Rp./kWh')
  await expect(warning).toBeVisible()
  await modal.getByRole('checkbox', { name: 'Electricity' }).uncheck()
  await expect(warning).toHaveCount(0)
  await expect(modal).toContainText('Only the selected rows')
  await modal.getByRole('button', { name: 'Select standard tariffs' }).click()
  await expect(warning).toBeVisible()
  const request = page.waitForRequest(applyUrl)
  await modal.getByRole('button', { name: 'Import 3 tariffs' }).click()
  expect((await request).postDataJSON()).toEqual({
    zev: '42', url, selections: [{ key: 'energy' }, { key: 'grid' }, { key: 'fee' }],
    document_digest: 'digest', remember_url: true,
  })
  expect(errors).toEqual([])
})
