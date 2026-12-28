import { expect, test, type Page } from '@playwright/test'
import { apiErrors, mockApi, refetchOnFocus, type ApiState } from './page-anatomy-fixtures'
import type { BoundaryInventory, GridBalance, ReadinessPeriod } from '../src/types/api'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })
test.afterEach(({ page }) => expect(apiErrors.get(page) ?? []).toEqual([]))

const boundary = '**/api/v1/metering/zevs/42/boundary/**'
const report = '/dashboard?tab=grid-balance&period_start=2026-09-01&period_end=2026-09-01'
const meter = { id: 'point', meter_id: 'HOUSE', meter_type: 'bidirectional', valid_from: null, valid_to: null, signed: false } as const
const batch = { batch_id: 'batch', filename: 'grid.csv', count: 1, created_at: '2026-10-01T00:00:00Z', meter_id: 'GRID' }

async function periods(page: Page) {
  const open: ReadinessPeriod = {
    period: { start: '2026-09-01', end: '2026-09-01', interval: null, source: 'invoice', ended: true },
    next_action: 'approve', steps: [{ key: 'approved', status: 'todo', count: 1, link: '/billing/invoices' }],
  }
  const completed: ReadinessPeriod = {
    period: { ...open.period, start: '2026-03-29', end: '2026-03-29' }, next_action: 'none', steps: [],
  }
  const current: ReadinessPeriod = {
    period: { ...open.period, start: '2026-10-01', end: '2026-10-31', ended: false }, next_action: 'none', steps: [],
  }
  const full: GridBalance = {
    expected: 96, matched: 96, missing_boundary: 0, missing_internal: 0, invalid: 0, estimated: 1,
    import_kwh: '6.0000', export_kwh: '0.0000', consumption_kwh: '10.0000', production_kwh: '6.0000',
    residual_kwh: '2.0000', absolute_residual_kwh: '3.0000', deviation_pct: '33.3333', warning: true,
  }
  const missing: GridBalance = {
    expected: 92, matched: 0, missing_boundary: 92, missing_internal: 92, invalid: 0, estimated: 0,
    import_kwh: null, export_kwh: null, consumption_kwh: null, production_kwh: null, residual_kwh: null,
    absolute_residual_kwh: null, deviation_pct: null, warning: false,
  }
  const longOpen = { ...open, period: { ...open.period, start: '2024-01-01', end: '2025-01-01' } } // 367 days
  const requests: Record<string, string>[] = []
  await page.route('**/api/v1/invoices/invoices/readiness/**', route =>
    route.fulfill({ json: { zev_id: '42', ...open, periods: [longOpen, open, completed, current] } }))
  await page.route('**/api/v1/metering/zevs/*/grid-balance/**', route => {
    const params = Object.fromEntries(new URL(route.request().url()).searchParams)
    requests.push(params)
    const total = params.period_start === open.period.start ? full : missing
    const days = [{ ...total, date: params.period_start, meter_ids: total.matched ? ['GRID'] : [],
      missing_meter_ids: total.matched ? [] : ['HOUSE'], invalid_meter_ids: [], missing_directions: {} }]
    return route.fulfill({ json: { total, days, threshold_pct: '2', minimum_kwh: '1',
      internal: total.matched ? { consumption_kwh: '10', production_kwh: '6' } : null } })
  })
  return requests
}

test('viewer opens ended periods on demand and sees unknown coverage separately from zero', async ({ page }) => {
  await mockApi(page, { role: 'viewer', populated: true })
  const requests = await periods(page)
  await page.route(boundary, route => route.fulfill({ json: { meters: [meter], batches: [batch] } }))
  await page.setViewportSize({ width: 400, height: 900 })
  await page.goto('/')
  const links = page.getByRole('link', { name: 'Grid meter check', exact: true })
  await expect(links).toHaveCount(1)
  expect(requests).toEqual([])
  await page.locator('a[href*="grid-balance&period_start=2026-09-01"]').click()
  await expect(page.getByRole('tab', { name: 'Grid meter check' })).toHaveAttribute('aria-selected', 'true')
  await expect(page.getByText('Warns when the difference exceeds both 2 % and 1 kWh.')).toBeVisible()
  const coverage = page.getByText('1 compared quarter-hour uses replacement values')
  await expect(coverage).toBeVisible()
  const [table, note] = await Promise.all([page.locator('.grid-flows').first().boundingBox(), coverage.boundingBox()])
  expect(note!.y - table!.y - table!.height).toBeLessThan(40)
  await expect(page.getByRole('row', { name: 'Import / consumption 6 10' })).toBeVisible()
  await expect(page.getByRole('row', { name: 'Net 6 4' })).toBeVisible()
  await expect(page.getByText(/Without offsetting, they differ by 3 kWh/)).toBeVisible()
  await page.locator('.grid-day summary').click()
  await expect(page.getByText('Grid meter: GRID')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
  await page.goto('/dashboard?tab=grid-balance&period_start=2026-03-29&period_end=2026-03-29')
  await expect(page.getByText(/No grid readings for this period/)).toBeVisible()
  await expect(page.getByText('92 quarter-hours with missing internal readings')).toBeVisible()
  await page.locator('.grid-day summary').click()
  await expect(page.getByText('Missing readings: HOUSE')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Open Data Quality' })).toHaveAttribute(
    'href', '/metering/quality?period_start=2026-03-29&period_end=2026-03-29')
  expect(requests).toEqual(['2026-09-01', '2026-03-29'].map(date => ({
    period_start: date, period_end: date,
  })))
  await page.getByText('Internal meters in this check').click()
  await expect(page.getByText('HOUSE', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: /Import grid readings|Remove readings|Edit: HOUSE/ })).toHaveCount(0)
})

test('manager previews, confirms replacement, sets coverage and withdraws the active batch', async ({ page }) => {
  await mockApi(page, { role: 'manager', populated: true })
  await periods(page)
  const inventory: BoundaryInventory = { meters: [meter], batches: [], page: 1, batch_count: 0 }
  const posts: string[] = []
  let profile
  let removed
  await page.route(boundary, route => {
    const request = route.request()
    if (request.method() === 'POST') {
      const body = request.postDataBuffer()!.toString()
      posts.push(body)
      const commit = body.includes('name="preview_token"')
      if (commit) inventory.batches.push({ ...batch })
      return route.fulfill({ json: {
        meter_id: 'GRID', first: '2026-10-25T00:45:00Z', last: '2026-10-25T01:00:00Z',
        added: 0, changed: 1, unchanged: 1, estimated: 0, preview_token: commit ? '' : 'token-42',
      } })
    }
    if (request.method() === 'PUT') {
      profile = request.postDataJSON()
      inventory.meters[0].signed = profile.signed
      return route.fulfill({ status: 204 })
    }
    if (request.method() === 'DELETE') {
      removed = Object.fromEntries(new URL(request.url()).searchParams)
      inventory.batches[0].count = 0
      return route.fulfill({ status: 204 })
    }
    return route.fulfill({ json: inventory })
  })
  await page.goto(report)
  await page.getByText('Grid imports', { exact: true }).click()
  await page.getByRole('button', { name: 'Import grid readings' }).click()
  const upload = page.getByRole('dialog', { name: 'Import grid readings' })
  await expect(upload.getByRole('button', { name: 'Download CSV template' })).toBeVisible()
  await upload.getByLabel('CSV file').setInputFiles({
    name: 'grid.csv', mimeType: 'text/csv',
    buffer: Buffer.from('meter_id,start,import_kwh,export_kwh,quality\nGRID,2026-10-25T00:45:00Z,1,0,W\nGRID,2026-10-25T01:00:00Z,1,0,W'),
  })
  await expect(upload.getByText(/New 0 · Replaced 1/)).toBeVisible()
  await expect(upload.getByText(/02:45 GMT\+02:00.*02:00 GMT\+01:00/)).toBeVisible()
  await upload.getByRole('button', { name: 'Import grid readings' }).click()
  const replace = page.getByRole('dialog', { name: 'Replace existing readings?' })
  await expect(replace).toBeVisible()
  expect(posts).toHaveLength(1)
  expect(posts[0]).not.toContain('name="preview_token"')
  await replace.getByRole('button', { name: 'Import grid readings' }).click()
  await expect(page.getByText('1 quarter-hour in use')).toBeVisible()
  expect(posts[1]).toContain('token-42')
  await page.getByText('Internal meters in this check').click()
  await page.getByRole('button', { name: 'Edit: HOUSE' }).click()
  await page.getByRole('combobox', { name: 'Readings per quarter-hour' }).selectOption('signed')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByText(/All dates · One signed reading/)).toBeVisible()
  await page.getByRole('button', { name: 'Edit: HOUSE' }).click()
  await page.getByRole('button', { name: 'Reset settings' }).click()
  await expect(page.getByRole('combobox', { name: 'Readings per quarter-hour' })).toHaveValue('paired')
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Discard', exact: true }).click()
  expect(profile).toEqual({ id: 'point', valid_from: null, valid_to: null, signed: true })
  await page.getByRole('button', { name: 'Remove readings from grid.csv' }).click()
  const withdrawal = page.getByRole('dialog', { name: 'Remove active readings?' })
  await expect(withdrawal.getByText(/leaves a gap/)).toBeVisible()
  await withdrawal.getByRole('button', { name: 'Remove', exact: true }).click()
  await expect(page.getByText('No longer in use')).toBeVisible()
  expect(removed).toEqual({ batch_id: 'batch', expected_count: '1' })
})

test('a community switch ignores a delayed grid inventory and drops the previous write controls', async ({ page }) => {
  const state: ApiState = {
    zevs: [{ id: '42', name: 'Review ZEV' }, { id: '43', name: 'Other ZEV' }],
    roleByZev: { '42': 'manager', '43': 'viewer' },
  }
  await mockApi(page, state)
  await periods(page)
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route(boundary, async route => {
    await pending
    await route.fulfill({ json: { meters: [meter], batches: [batch] } })
  })
  await page.route('**/api/v1/metering/zevs/43/boundary/**', route => route.fulfill({ json: { meters: [], batches: [] } }))
  const started = page.waitForRequest(boundary)
  await page.goto(report)
  await page.getByText('Grid imports', { exact: true }).click()
  await started
  const writes = page.getByRole('button', { name: /Import grid readings|Remove readings/ })
  await page.locator('main .community-switch').click()
  state.expectedScope = '43'
  await page.getByRole('menuitem', { name: 'Other ZEV' }).click()
  await page.getByText('Grid imports', { exact: true }).click()
  await expect(page.getByText('No grid imports yet.')).toBeVisible()
  const response = page.waitForResponse(boundary)
  release()
  await (await response).finished()
  await expect(page.getByText('No grid imports yet.')).toBeVisible()
  await expect(page.getByText('1 quarter-hour in use')).toHaveCount(0)
  await expect(writes).toHaveCount(0)
})

test('older imports stay reachable while the report itself fails', async ({ page }) => {
  const expectedFailures = new Set<string>()
  await mockApi(page, { role: 'manager', expectedFailures })
  await page.route('**/api/v1/metering/zevs/42/grid-balance/**', route => {
    expectedFailures.add(route.request().url())
    return route.fulfill({ status: 500, json: {} })
  })
  let count = 2
  await page.route(boundary, route => {
    if (route.request().method() === 'DELETE') {
      count = 1
      expectedFailures.add(route.request().url())
      return route.fulfill({ status: 409, json: { code: 'boundary_withdrawal', detail: 'Changed' } })
    }
    const index = Number(new URL(route.request().url()).searchParams.get('page'))
    const batches = index === 2 ? [{ ...batch, filename: 'old.csv', count }]
      : Array.from({ length: 10 }, (_, i) => ({ ...batch, batch_id: String(i) }))
    return route.fulfill({ json: { meters: [], batches, page: index, batch_count: 11 } })
  })
  await page.goto(report)
  await page.getByText('Grid imports', { exact: true }).click()
  await page.getByRole('button', { name: 'Next page' }).click()
  await page.getByRole('button', { name: 'Remove readings from old.csv' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Remove', exact: true }).click()
  await expect(page.getByText(/The import changed/)).toBeVisible()
  await expect(page.getByText('1 quarter-hour in use')).toBeVisible()
})

test('a failed report refresh retains an edited meter setting', async ({ page }) => {
  const expectedFailures = new Set<string>()
  await mockApi(page, { role: 'manager', expectedFailures })
  await periods(page)
  await page.route(boundary, route => route.fulfill({ json: { meters: [meter], batches: [] } }))
  await page.goto(report)
  await page.getByText('Internal meters in this check').click()
  await page.getByRole('button', { name: 'Edit: HOUSE' }).click()
  const mode = page.getByRole('combobox', { name: 'Readings per quarter-hour' })
  await mode.selectOption('signed')
  await page.route('**/api/v1/metering/zevs/42/grid-balance/**', route => {
    expectedFailures.add(route.request().url())
    return route.fulfill({ status: 500, json: {} })
  })
  await refetchOnFocus(page)
  await expect(page.getByText('Could not refresh. Showing the last loaded data.')).toBeAttached()
  await expect(mode).toHaveValue('signed')
})

test('the period totals view compares two manual totals locally and clears them when leaving the report', async ({ page }) => {
  await mockApi(page, { role: 'manager', period: ['2026-09-01', '2026-09-01'] })
  const requests = await periods(page)
  await page.goto('/dashboard?tab=grid-balance&period_start=2026-09-01&period_end=2026-09-01')
  await page.getByText('Period totals', { exact: true }).click()
  await page.getByLabel('Grid import (kWh)').fill('5')
  await expect(page.getByText('Above the warning limit')).toHaveCount(0)
  await page.getByLabel('Grid export (kWh)').fill('0')
  await expect(page.getByText(/The grid meter shows higher net consumption/)).toBeVisible()
  await page.getByLabel('Grid export (kWh)').fill('1')
  await expect(page.getByText(/Both net totals agree/)).toBeVisible()
  expect(requests).toHaveLength(1)
  const method = page.locator('.filter-bar').getByRole('group', { name: 'Compare with', exact: true })
  await method.getByRole('radio', { name: 'Period totals' }).press('ArrowRight')
  await expect(method.getByRole('radio', { name: '15-minute readings' })).toBeChecked()
  await expect(page.getByText(/The grid meter shows higher net consumption/)).toBeVisible()
  await page.getByText('Period totals', { exact: true }).click()
  await expect(page.getByLabel('Grid import (kWh)')).toHaveValue('5')
  await page.getByRole('tab', { name: 'Balance', exact: true }).click()
  await expect(page.getByLabel('Grid import (kWh)')).toHaveCount(0)
  await page.getByRole('tab', { name: 'Grid meter check' }).click()
  await page.getByText('Period totals', { exact: true }).click()
  await expect(page.getByLabel('Grid import (kWh)')).toHaveValue('')
})

test('grid-free periods start with totals and offer a direct import to managers', async ({ page }) => {
  await mockApi(page, { role: 'manager' })
  await page.route('**/api/v1/metering/zevs/42/grid-balance/**', route => {
    const total = { matched: 0, expected: 96, missing_boundary: 96, missing_internal: 0, invalid: 0, estimated: 0,
      residual_kwh: null, warning: false }
    return route.fulfill({ json: {
      threshold_pct: '2', minimum_kwh: '1', internal: { consumption_kwh: '10', production_kwh: '6' },
      total, days: [{ ...total, date: '2026-09-01', meter_ids: [], missing_meter_ids: [], invalid_meter_ids: [], missing_directions: {} }],
    } })
  })
  await page.goto('/dashboard?tab=grid-balance&period_start=2026-09-01&period_end=2026-09-01')
  await expect(page.getByRole('radio', { name: 'Period totals' })).toBeChecked()
  await page.getByLabel('Grid import (kWh)').fill('5')
  await page.getByLabel('Grid export (kWh)').fill('0')
  await expect(page.getByText(/That is about 20\s% of grid import plus export/)).toBeVisible()
  await expect(page.getByText(/Above the warning limit/)).toHaveCount(0)
  await page.getByLabel('Grid import (kWh)').fill('6')
  await expect(page.getByText(/Above the warning limit/)).toBeVisible()
  await page.getByText('15-minute readings', { exact: true }).click()
  await expect(page.getByText(/Import a CSV from the grid operator/)).toBeVisible()
  await page.getByRole('button', { name: 'Import grid readings' }).click()
  await expect(page.getByRole('dialog').getByLabel('CSV file')).toBeVisible()
})

test('a period over one year asks for a shorter one and keeps the imports reachable', async ({ page }) => {
  await mockApi(page, { role: 'manager', populated: true })
  const requests = await periods(page)
  await page.route(boundary, route => route.fulfill({ json: { meters: [meter], batches: [batch] } }))
  await page.goto('/dashboard?tab=grid-balance&period_start=2024-01-01&period_end=2025-01-01')
  await expect(page.getByText('Choose a period of at most one year.')).toBeVisible()
  await expect(page.getByText('Grid imports', { exact: true })).toBeVisible()
  expect(requests).toEqual([])
  await page.goto('/dashboard?tab=grid-balance&period_start=2024-01-01&period_end=2024-12-31')
  await expect(page.getByText(/No grid readings for this period/)).toBeVisible()
  expect(requests).toEqual([{ period_start: '2024-01-01', period_end: '2024-12-31' }])
})

test('virtual communities have no grid actions or diagnostic queries', async ({ page }) => {
  await mockApi(page, { role: 'manager', populated: true })
  const requests = await periods(page)
  await page.route('**/api/v1/zev/zevs/**', route => {
    if (!new URL(route.request().url()).pathname.endsWith('/zev/zevs/')) return route.fallback()
    const results = [{ id: '42', name: 'Review ZEV', zev_type: 'vzev', billing_interval: 'monthly', start_date: '2026-01-01' }]
    return route.fulfill({ json: { count: 1, results, next: null, previous: null } })
  })
  await page.goto('/')
  await page.getByText('Completed periods', { exact: true }).click()
  await expect(page.getByRole('link', { name: 'Grid meter check' })).toHaveCount(0)
  expect(requests).toEqual([])
  await page.goto('/dashboard?tab=grid-balance')
  await expect(page.getByRole('tab', { name: 'Balance', exact: true })).toHaveAttribute('aria-selected', 'true')
  await expect(page.getByRole('tab', { name: 'Grid meter check' })).toHaveCount(0)
  expect(requests).toEqual([])
})

test('a manager can correct a missing paired direction from the grid meter check', async ({ page }) => {
  await mockApi(page, { role: 'manager' })
  let signed = false
  await page.route(boundary, route => {
    if (route.request().method() === 'PUT') {
      signed = route.request().postDataJSON().signed
      return route.fulfill({ status: 204 })
    }
    return route.fulfill({ json: { meters: [{ ...meter, signed }], batches: [], page: 1, batch_count: 0 } })
  })
  await page.route('**/api/v1/metering/zevs/42/grid-balance/**', route => {
    const total = { matched: 0, expected: 96, missing_boundary: 96, missing_internal: signed ? 0 : 96,
      invalid: 0, estimated: 0, residual_kwh: null, warning: false }
    return route.fulfill({ json: {
      threshold_pct: '2', minimum_kwh: '1', internal: signed ? { consumption_kwh: '10', production_kwh: '6' } : null,
      total, days: [{ ...total, date: '2026-09-01', meter_ids: [], invalid_meter_ids: [],
        missing_meter_ids: signed ? [] : ['HOUSE'], missing_directions: signed ? {} : { HOUSE: ['OUT'] } }],
    } })
  })
  await page.goto('/dashboard?tab=grid-balance&period_start=2026-09-01&period_end=2026-09-01')
  await expect(page.getByText('HOUSE: no OUT readings')).toBeVisible()
  await page.getByRole('button', { name: 'Edit: HOUSE' }).click()
  await page.getByRole('combobox', { name: 'Readings per quarter-hour' }).selectOption('signed')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByLabel('Grid import (kWh)')).toBeVisible()
  await expect(page.getByText('HOUSE: no OUT readings')).toHaveCount(0)
})
