import { expect, test } from '@playwright/test'
import { mockApi } from './page-anatomy-fixtures'
import type { TariffProgression, TariffProgressionComponent, TariffProgressionSlot } from '../src/types/api'

test.use({ storageState: { cookies: [], origins: [] } })

test('progression errors show readable diagnostics without validation metadata', async ({ page }, testInfo) => {
  const errors = await mockApi(page)
  await page.route('**/api/v1/tariffs/tariffs/progression/**', route => route.fulfill({
    status: 400,
    json: {
      energy_type: ['Reworded server diagnostic.'],
      validation_errors: [{
        code: 'invalid_choice', field: 'energy_type', path: ['energy_type'], params: {},
        message: 'Reworded server diagnostic.',
      }],
    },
  }))
  await page.goto('/tariffs/progression')
  const notice = page.getByRole('alert')
  await expect(notice).toContainText('Energy type: Select a valid option.')
  await expect(notice).not.toContainText('validation_errors')
  await expect(notice).not.toContainText('invalid_choice')
  await expect(notice).not.toContainText('Reworded server diagnostic.')
  for (const width of [1440, 400]) {
    await page.setViewportSize({ width, height: 900 })
    if (width === 400) await expect(page.locator('#app-sidebar')).not.toBeInViewport()
    await expect(notice).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`progression-error-${width}.png`), fullPage: true })
  }
  expect(errors.filter(error => error !== 'Failed to load resource: the server responded with a status of 400 (Bad Request)')).toEqual([])
})

test('an unpriced progression shows the reason without a chart or a unit', async ({ page }) => {
  const errors = await mockApi(page, { role: 'viewer' })
  const from = '2026-10-01'
  const to = '2026-10-31'
  const progression: TariffProgression = {
    zev: '42', energy_type: 'feed_in', vat_mode: 'not_registered', from, to, expected_categories: ['energy'],
    lines: [], fixed_fees: [], intervals: [{
      from, to, vat_rate: null, missing_categories: [], slots: [],
      incomplete: [
        { tariff_id: 'export', name: 'Export', reason: 'missing_grid_base' },
        { tariff_id: 'hkn', name: 'HKN', reason: 'missing_band_price' },
      ],
    }],
  }
  await page.route('**/api/v1/tariffs/tariffs/progression/**', route => route.fulfill({ json: progression }))
  await page.goto('/tariffs/progression?energy=feed_in&date=2026-10-02')
  const card = page.getByRole('region', { name: 'Price per kWh over time' })
  await expect(card).toContainText('No grid price for Export')
  await expect(card).toContainText('HKN is omitted wherever a band lacks the required price or percentage.')
  await expect(card).not.toContainText('CHF/kWh')
  await expect(card.locator('svg')).toHaveCount(0)
  await expect(page.locator('.tariff-progression-composition table')).toHaveCount(0)
  expect(errors).toEqual([])
})

test('the last unpriced day has a visible width in the combined chart', async ({ page }) => {
  const errors = await mockApi(page, { role: 'viewer' })
  const from = '2026-10-01'
  const to = '2026-10-02'
  const net = '0.10000'
  const progression: TariffProgression = {
    zev: '42', energy_type: 'feed_in', vat_mode: 'not_registered', from, to, expected_categories: ['energy'],
    lines: [{ key: 'all', rules: [{
      months: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], weekdays: [0, 1, 2, 3, 4, 5, 6], windows: [{ from: '00:00', to: '24:00' }],
    }] }], fixed_fees: [], intervals: [{
      from, to: from, vat_rate: null, missing_categories: [], incomplete: [],
      slots: [{ line: 'all', net, gross: null, partial: false, categories: [{
        category: 'energy', net, gross: null, components: [{
          tariff_id: 'export', name: 'Export', billing_mode: 'percentage_of_energy', band_period_id: 'flat',
          net, gross: null, dynamic: false, coverage: null, percentage: '50.00', base_net: '0.20000',
        }],
      }] }],
    }, {
      from: to, to, vat_rate: null, missing_categories: [], slots: [],
      incomplete: [{ tariff_id: 'export', name: 'Export', reason: 'missing_grid_base' }],
    }],
  }
  await page.route('**/api/v1/tariffs/tariffs/progression/**', route => route.fulfill({ json: progression }))
  await page.goto('/tariffs/progression?energy=feed_in&date=2026-10-02')
  const shaded = page.locator('.tariff-progression-chart .recharts-reference-area path')
  await expect(shaded).toBeVisible()
  expect(await shaded.evaluate(el => el.getBoundingClientRect().width)).toBeGreaterThan(100)
  await expect(page.locator('.tariff-progression-composition table')).toHaveCount(0)
  expect(errors).toEqual([])
})

test('the phone picker keeps the whole night window and changes the partial total by band', async ({ page }) => {
  const errors = await mockApi(page, { role: 'viewer' })
  const months = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
  const weekdays = [0, 1, 2, 3, 4]
  const from = '2026-10-01'
  const to = '2026-10-31'
  const net = '0.02000'
  const supplement: TariffProgressionComponent = {
    tariff_id: 'hkn', name: 'HKN', billing_mode: 'energy', band_period_id: 'flat', net, gross: null,
    dynamic: false, coverage: null, percentage: null, base_net: null,
  }
  const zero: TariffProgressionComponent = {
    ...supplement, tariff_id: 'export', name: 'Export', billing_mode: 'percentage_of_energy',
    band_period_id: 'low', percentage: '0.00', net: '0.00000',
  }
  const progression: TariffProgression = {
    zev: '42', energy_type: 'feed_in', vat_mode: 'not_registered', from, to, expected_categories: ['energy'],
    lines: [
      { key: 'night', rules: [
        { months, weekdays: [5, 6], windows: [{ from: '00:00', to: '24:00' }] },
        { months, weekdays, windows: [{ from: '21:00', to: '07:00' }] },
      ] },
      { key: 'day', rules: [{ months, weekdays, windows: [{ from: '07:00', to: '21:00' }] }] },
    ],
    intervals: [{
      from, to, vat_rate: null, missing_categories: [],
      incomplete: [{ tariff_id: 'export', name: 'Export', reason: 'missing_grid_base' }],
      slots: ['night', 'day'].map((line): TariffProgressionSlot => ({
        line, net, gross: null, partial: line === 'day',
        categories: [{ category: 'energy', net, gross: null, components: line === 'night' ? [zero, supplement] : [supplement] }],
      })),
    }],
    fixed_fees: [],
  }
  await page.route('**/api/v1/tariffs/tariffs/progression/**', route => route.fulfill({ json: progression }))
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/tariffs/progression?energy=feed_in&date=2026-10-02')
  const picker = page.getByRole('combobox', { name: 'Time of use' })
  const total = page.locator('.tariff-progression-composition tfoot th')
  await expect(total).toHaveText('Total')
  await expect(page.getByText('0 % · no grid price needed')).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
  const desktopWidth = await picker.evaluate(el => el.clientWidth)
  await page.setViewportSize({ width: 400, height: 900 })
  await expect(picker).toBeVisible()
  expect(await picker.evaluate(el => el.clientWidth)).toBeGreaterThanOrEqual(desktopWidth)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await picker.selectOption('day')
  await expect(total).toHaveText('Partial total')
  await expect(page.getByText('0 % · no grid price needed')).toHaveCount(0)
  expect(errors).toEqual([])
})
