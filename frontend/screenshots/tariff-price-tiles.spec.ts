import { expect, test } from '@playwright/test'
import { apiErrors, mockApi } from './page-anatomy-fixtures'
import type { DynamicPriceHistory, DynamicTariffSource, TariffSeries, TariffVersion } from '../src/types/api'
import { en } from '../src/i18n/locales/en'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })
test.afterEach(({ page }) => expect(apiErrors.get(page) ?? []).toEqual([]))

const source: DynamicTariffSource = {
  id: 'source', label: 'Dynamic grid source', url: 'https://dynamic-tariffs.openzev.invalid/v2/tariffs',
  api_version: 'v2_0_0', tariff_type: 'grid', tariff_name: 'demo-grid', enabled: true,
  last_fetch_status: 'ok', last_fetch_at: '2026-10-02T09:00:00Z', last_success_at: '2026-10-02T09:00:00Z',
  last_fetch_error: '', last_fetch_diagnostics: [],
  covers_from: '2026-09-01', covers_to: '2026-10-02', point_count: 2, linked_tariff_count: 1, linked_zev_count: 1,
  supports_backfill: true, empty_on_not_found: false, aggregated_tariff_types: ['grid'],
  created_at: '2026-01-01T00:00:00Z', updated_at: '2026-10-02T09:00:00Z',
}
const version: TariffVersion = {
  id: 'dynamic', zev: '42', name: 'Dynamic grid', category: 'grid_fees', billing_mode: 'energy',
  energy_type: 'grid', valid_from: '2026-01-01', valid_to: null, fixed_price_chf: null,
  split_key: 'equal', notes: '', periods: [], dynamic_source: source.id,
}
const series: TariffSeries = {
  zev: '42', name: version.name, category: version.category, billing_mode: 'energy', energy_type: 'grid',
  version_count: 1, active_version_id: version.id, gaps: [], versions: [version],
}
const history: DynamicPriceHistory = {
  source: source.id, date_from: '2026-09-26', date_to: '2026-10-02', gaps: [],
  points: [
    { valid_from: '2026-10-01T00:00:00Z', valid_to: '2026-10-01T00:15:00Z', price_chf_per_kwh: '0.10000' },
    { valid_from: '2026-10-01T00:15:00Z', valid_to: '2026-10-01T00:30:00Z', price_chf_per_kwh: '-0.02000' },
  ],
  stats: { point_count: 2, minimum_chf_per_kwh: '-0.02000', maximum_chf_per_kwh: '0.10000',
    average_chf_per_kwh: '0.04000', negative_count: 1, gap_count: 0 },
}

// The fetched-price tiles are a fit row with no hero: on a phone none of them takes a row alone.
test('at 400px the fetched-price tiles form a 2×2 grid of equal tiles', async ({ page }) => {
  await mockApi(page, { language: 'en' })
  await page.route('**/api/v1/tariffs/tariffs/series/**', route => route.fulfill({ json: [series] }))
  await page.route('**/api/v1/tariffs/dynamic-sources/**', route => route.fulfill({
    json: new URL(route.request().url()).pathname.endsWith('/prices/') ? history : [source],
  }))
  await page.setViewportSize({ width: 400, height: 900 })
  await page.goto('/tariffs?tariff=42%3ADynamic+grid&version=dynamic')
  await page.locator('summary', { hasText: en.pages.dynamicSources.history.sectionTitle }).click()

  const tiles = page.locator('.kpi-row--fit > .stat-card')
  await expect(tiles).toHaveCount(4)
  const boxes = await tiles.evaluateAll(cards => cards.map(card => {
    const { x, y, width } = card.getBoundingClientRect()
    return { x: Math.round(x), y: Math.round(y), width: Math.round(width) }
  }))
  expect(new Set(boxes.map(box => box.y)).size).toBe(2)
  expect(new Set(boxes.map(box => box.x)).size).toBe(2)
  expect(new Set(boxes.map(box => box.width)).size).toBe(1)
})
