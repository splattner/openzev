import { expect, test, type Page, type Route } from '@playwright/test'
import { de } from '../src/i18n/locales/de'
import { apiErrors, mockApi, refetchOnFocus, type ApiState } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

test.afterEach(async ({ page }, testInfo) => {
  const errors = apiErrors.get(page) ?? []
  if (errors.length) await testInfo.attach('browser-errors', { body: JSON.stringify(errors), contentType: 'application/json' })
  expect(errors).toEqual([])
})

// The clock reads 2 October; meter health looks at complete days, so it ends the day before.
const healthPeriod: [string, string] = ['2026-09-02', '2026-10-01']

async function expectTitle(page: Page) {
  await expect(page.locator('main h1')).toHaveCount(1)
  await expect(page.locator('main h1')).toBeVisible()
}

function successfulResponse(page: Page, endpoint: string, scope?: string) {
  return page.waitForResponse(response => new URL(response.url()).pathname.endsWith(endpoint) && response.status() === 200 &&
    (!scope || new URL(response.url()).searchParams.get('zev_id') === scope), { timeout: 30_000 })
}

test('participant KPI grid has spacing and columns at desktop and mobile widths', async ({ page }, testInfo) => {
  await mockApi(page, { role: 'participant' })
  await page.goto('/dashboard')
  const grid = page.locator('main .stat-grid--wide')
  await expect(grid.locator('.stat-card')).toHaveCount(4)
  for (const width of [1440, 400]) {
    await page.setViewportSize({ width, height: 900 })
    if (width === 400) {
      await expect.poll(() => page.locator('aside').evaluate(element => element.getBoundingClientRect().right)).toBeLessThanOrEqual(0)
    }
    await expect(grid).toHaveCSS('display', 'grid')
    await expect(grid).toHaveCSS('gap', '16px')
    await expectTitle(page)
    const geometry = await grid.evaluate(element => {
      const rects = Array.from(element.children, child => child.getBoundingClientRect())
      return {
        columns: getComputedStyle(element).gridTemplateColumns.split(' ').length,
        overflow: document.documentElement.scrollWidth > innerWidth,
        horizontalGap: rects[1].left - rects[0].right,
        verticalGap: rects[1].top - rects[0].bottom,
      }
    })
    expect(geometry.overflow).toBe(false)
    if (width === 1440) {
      expect(geometry.columns).toBeGreaterThan(1)
      expect(geometry.horizontalGap).toBeCloseTo(16)
    } else {
      expect(geometry.columns).toBe(1)
      expect(geometry.verticalGap).toBeCloseTo(16)
    }
    await page.screenshot({ path: testInfo.outputPath(`participant-${width}.png`), fullPage: true })
  }

})

test('failed scope refetch keeps report controls and their state, then retries', async ({ page }) => {
  const state: ApiState = {}
  await mockApi(page, state)
  const initial = successfulResponse(page, '/annual-report/')
  await page.goto('/reports')
  await initial
  const year = page.getByRole('combobox', { name: 'Year', exact: true })
  await expect(year).toBeVisible()
  const selectedYear = '2024'
  state.year = Number(selectedYear)
  const report = successfulResponse(page, '/annual-report/')
  await year.selectOption(selectedYear)
  await report
  const original = await year.elementHandle()
  state.scopeFailed = true
  await refetchOnFocus(page)
  const warning = page.locator('main .warning-banner')
  await expect(warning).toBeVisible({ timeout: 20_000 })
  await expect(year).toHaveValue(selectedYear)
  expect(await year.evaluate((node, original) => node === original, original)).toBe(true)
  await expectTitle(page)
  state.scopeFailed = false
  await warning.getByRole('button', { name: 'Retry', exact: true }).click()
  await expect(warning).toHaveCount(0)
  await expect(year).toHaveValue(selectedYear)

})

test('scope loading, initial failure and confirmed empty results keep the settings title', async ({ page }) => {
  let release!: () => void
  const state: ApiState = { endpoint: '/zev/zevs/', pending: new Promise<void>(resolve => { release = resolve }) }
  await mockApi(page, state)
  await page.goto('/zev-settings/general')
  await expect(page.locator('main .skeleton-block').first()).toBeVisible()
  await expectTitle(page)
  state.scopeFailed = true
  state.pending = undefined
  release()
  const failure = page.locator('main .error-banner')
  await expect(failure).toBeVisible({ timeout: 20_000 })
  await expectTitle(page)
  state.scopeFailed = false
  state.scopeEmpty = true
  await failure.getByRole('button', { name: 'Retry', exact: true }).click()
  await expect(page.locator('main .empty-state')).toBeVisible()
  await expectTitle(page)
  await expect(page.locator('main .empty-state a')).toHaveAttribute('href', '/admin/zevs')
  await page.goto('/dashboard')
  await expect(page.locator('main .empty-state')).toBeVisible()
  await expectTitle(page)
  await expect(page.locator('main select')).toHaveCount(0)
  state.scopeEmpty = false
  await page.goto('/zev-settings/general')
  await expect(page.getByRole('tab', { name: 'General', exact: true })).toBeVisible()
  await expectTitle(page)

})

for (const [path, endpoint, body] of [
  ['/participants', '/zev/participants/', '.empty-state'],
  ['/tariffs', '/tariffs/tariffs/series/', '.tariff-page-actions'],
  ['/metering/imports', '/metering/import-logs/', '.empty-state'],
  ['/admin/accounts/users', '/auth/users/', 'table'],
  ['/admin/zevs', '/zev/zevs/', 'table'],
  ['/billing/invoices', '/invoices/invoices/period-overview/', '.empty-state'],
  ['/billing/invoices/1', '/invoices/invoices/1/', '.invoice-detail-meta .invoice-status-sent'],
]) {
  test(`${path} keeps one title across loading, error and content states`, async ({ page }) => {
    let release!: () => void
    const state: ApiState = { endpoint, pending: new Promise<void>(resolve => { release = resolve }) }
    await mockApi(page, state)
    await page.goto(path)
    await expect(page.locator('main .skeleton-block').first()).toBeVisible()
    await expectTitle(page)
    state.failed = true
    state.pending = undefined
    release()
    await expect(page.locator('main [role="alert"]').first()).toBeVisible({ timeout: 20_000 })
    await expectTitle(page)
    state.failed = false
    const succeeded = successfulResponse(page, endpoint)
    const retry = page.locator('main [role="alert"]').getByRole('button', { name: 'Retry', exact: true })
    await expect(retry).toBeVisible()
    await retry.click()
    await succeeded
    await expect(page.locator(`main ${body}`).first()).toBeVisible()
    await expectTitle(page)

  })
}

async function openQualityWithAllSeverities(page: Page) {
  await mockApi(page, { meterCount: 3 })
  await page.route('**/api/v1/metering/readings/data-quality-status/**', route => route.fulfill({ json: {
    date_from: '2026-10-01', date_to: '2026-10-04',
    metering_points: ['red', 'yellow', 'green'].map((severity, index) => ({
      id: index ? `mp42-${index + 1}` : 'mp42', meter_id: `MP-${42 + index}`, participant_name: 'Review',
      has_period_assignment: true, severity, data_completeness: [0, 75, 100][index],
      days_with_data: [0, 3, 4][index], partial_days: 0, total_days: 4,
      gaps: index === 2 ? [] : [{
        kind: 'missing', start_date: '2026-10-01', end_date: index === 0 ? '2026-10-04' : '2026-10-01',
        duration_days: index === 0 ? 4 : 1,
      }],
      unassigned_days: 0, unassigned_readings: 0, assignment_overlap: false,
    })),
  } }))
  await page.goto('/metering/quality?from=2026-10-01&to=2026-10-04')
}

test('complete-day percentages share a right edge on desktop and mobile', async ({ page }) => {
  await openQualityWithAllSeverities(page)
  const values = page.locator('main td.numeric strong')
  await expect(values).toHaveCount(3)
  expect(await values.allTextContents()).toEqual(expect.arrayContaining(['0\u00a0%', '75\u00a0%', '100\u00a0%']))
  for (const width of [1440, 400]) {
    await page.setViewportSize({ width, height: 900 })
    const edges = await values.evaluateAll(items => items.map(item => {
      const range = document.createRange()
      range.selectNodeContents(item)
      return range.getBoundingClientRect().right
    }))
    expect(Math.min(...edges)).toBeGreaterThan(0)
    expect(Math.max(...edges) - Math.min(...edges)).toBeLessThan(1)
  }
})

test('severity toggles support Tab, Enter and Space', async ({ page }) => {
  await openQualityWithAllSeverities(page)
  const meter = page.getByRole('cell', { name: 'MP-42', exact: true })
  await expect(meter).toBeVisible()
  const toggles = page.locator('main .stat-card--interactive')
  await expect(toggles).toHaveCount(3)
  await toggles.first().focus()
  await page.keyboard.press('Tab')
  await expect(toggles.nth(1)).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(toggles.nth(1)).toHaveAttribute('aria-pressed', 'true')
  await expect(meter).toHaveCount(0)
  await page.keyboard.press('Space')
  await expect(toggles.nth(1)).toHaveAttribute('aria-pressed', 'false')
  await expect(meter).toBeVisible()
  await expectTitle(page)

})

test('participant card sorting preserves the sheet corners and focus when widened', async ({ page }) => {
  await mockApi(page, { populated: true })
  await page.route(url => url.pathname.endsWith('/zev/participants/'), route => {
    const results = ['Anna', 'Zoe'].map(first_name => ({
      id: first_name, zev: '42', first_name, last_name: 'Example', valid_from: '2025-01-01', valid_to: null,
    }))
    return route.fulfill({ json: { count: 2, next: null, previous: null, results } })
  })
  await page.setViewportSize({ width: 400, height: 900 })
  await page.goto('/participants')
  const sheet = page.locator('.participant-rows')
  const sort = sheet.getByRole('combobox', { name: 'Sort by' })
  await sort.focus()
  await sort.selectOption('-participant')
  await expect(sheet.locator('.participant-name-button')).toHaveText(['Zoe Example', 'Anna Example'])
  await page.setViewportSize({ width: 850, height: 900 })
  await expect(sheet.locator('table')).toHaveCSS('overflow', 'clip')
  await expect(sheet.locator('table')).not.toHaveCSS('border-bottom-left-radius', '0px')
  await page.setViewportSize({ width: 1440, height: 900 })
  await expect(sheet.locator('th[aria-sort="descending"] button')).toBeFocused()
  await expect(sort).toHaveCount(0)
})

test('saving a participant restores focus to the name through a delayed reload', async ({ page }) => {
  await mockApi(page, { role: 'manager', populated: true })
  await page.goto('/participants')
  const opener = page.getByRole('button', { name: 'Participant A', exact: true })
  await opener.press('Enter')
  await page.locator('input[name="first_name"]').fill('Annabelle')
  const saved = { id: 'p42', zev: '42', first_name: 'Annabelle', last_name: 'A', email: 'p42@example.test', valid_from: '2026-01-01' }
  await page.route(url => url.pathname.endsWith('/zev/participants/p42/'), route => route.fulfill({ json: saved }))
  const reload = Promise.withResolvers<Route>()
  await page.route(url => url.pathname.endsWith('/zev/participants/'), reload.resolve, { times: 1 })
  await page.getByRole('button', { name: 'Save Participant', exact: true }).press('Enter')
  const request = await reload.promise
  await expect(opener).toBeFocused()
  await request.fulfill({ json: [saved] })
  await expect(page.getByRole('button', { name: 'Annabelle A', exact: true })).toBeFocused()
})

test('keyboard recovery keeps the participant query, focus and live count', async ({ page }) => {
  await mockApi(page, { populated: true })
  await page.route(url => url.pathname.endsWith('/zev/participants/'), route => {
    const base = { zev: '42', last_name: 'Example', valid_from: '2025-01-01' }
    const results = [
      { ...base, id: 'current', first_name: 'Anna', valid_to: null },
      { ...base, id: 'ended', first_name: 'Béatrice', valid_to: '2026-01-31' },
    ]
    return route.fulfill({ json: { count: results.length, next: null, previous: null, results } })
  })
  await page.goto('/participants')
  const search = page.getByRole('searchbox')
  const status = page.locator('main [role="status"][aria-atomic="true"]')
  await expect(status).toBeEmpty()
  const original = await status.elementHandle()
  await search.fill('Anna')
  await expect(status).toHaveText('1 of 1 in this view')
  await search.fill('beatrice')
  await expect(status).toHaveText('0 of 1 in this view')
  await page.getByRole('button', { name: 'Show ended' }).press('Enter')
  await expect(search).toBeFocused()
  await expect(search).toHaveValue('beatrice')
  await expect(page.getByRole('button', { name: 'Béatrice Example', exact: true })).toBeVisible()
  await expect(status).toHaveText('1 of 1 in this view')
  expect(await status.evaluate((node, previous) => node === previous, original)).toBe(true)
})

test('clearing a bookmark without meters focuses main and reveals empty buildings', async ({ page }) => {
  await mockApi(page, { role: 'viewer', qualityPeriod: healthPeriod })
  await page.route(url => url.pathname.endsWith('/zev/buildings/'), route => {
    const building = {
      id: 'b1', zev: '42', name: 'West wing', egid: null, metering_point_count: 0,
      address_line1: '', address_line2: '', postal_code: '', city: '', current_participants: [],
    }
    return route.fulfill({ json: { count: 1, next: null, previous: null, results: [building] } })
  })
  await page.goto('/metering/points?search=missing&sort=location#list')
  const clear = page.getByRole('button', { name: 'Clear filters' })
  await expect(clear).toBeVisible()
  await expect(page.getByRole('searchbox')).toHaveCount(0)
  await clear.press('Enter')
  await expect(page).toHaveURL(/\/metering\/points\?sort=location#list$/)
  await expect(page.locator('#main-content')).toBeFocused()
  await expect(page.getByRole('heading', { name: 'West wing' })).toBeVisible()
})

test('viewer metering toolbar has no empty action cluster', async ({ page }) => {
  await mockApi(page, { role: 'viewer', populated: true, qualityPeriod: healthPeriod })
  await page.goto('/metering/points')
  await expect(page.locator('main .metering-toolbar')).toBeVisible()
  await expect(page.locator('main .metering-toolbar .toolbar-actions')).toHaveCount(0)
  await expectTitle(page)

})

for (const invoiceState of ['loading', 'error']) {
  test(`billing email scope warning survives invoice ${invoiceState}`, async ({ page }) => {
    let release!: () => void
    const state: ApiState = { endpoint: '/invoices/invoices/', pending: new Promise<void>(resolve => { release = resolve }) }
    await mockApi(page, state)
    await page.goto('/billing/emails')
    await expect(page.locator('main .skeleton-block').first()).toBeVisible()
    state.scopeFailed = true
    await refetchOnFocus(page)
    const warning = page.locator('main .warning-banner')
    await expect(warning).toBeVisible({ timeout: 20_000 })
    if (invoiceState === 'error') {
      state.failed = true
      state.pending = undefined
      release()
      await expect(page.locator('main .error-banner')).toBeVisible({ timeout: 20_000 })
    } else {
      await expect(page.locator('main .skeleton-block').first()).toBeVisible()
    }
    await expect(warning.getByRole('button', { name: 'Retry', exact: true })).toBeVisible()
    await expectTitle(page)
    state.scopeFailed = false
    await warning.getByRole('button', { name: 'Retry', exact: true }).click()
    await expect(warning).toHaveCount(0)
    if (invoiceState === 'loading') {
      const loaded = successfulResponse(page, '/invoices/invoices/')
      state.pending = undefined
      release()
      await loaded
    } else {
      await expect(page.locator('main .error-banner')).toBeVisible()
      state.failed = false
      const loaded = successfulResponse(page, '/invoices/invoices/')
      await page.locator('main .error-banner').getByRole('button', { name: 'Retry', exact: true }).click()
      await loaded
    }
    await expect(page.getByRole('heading', { name: 'No invoice emails yet', exact: true })).toBeVisible()

  })
}

test('settings draft survives a scope failure; successful scope removal shows empty state', async ({ page }) => {
  const state: ApiState = {}
  await mockApi(page, state)
  await page.goto('/zev-settings/general')
  const name = page.getByRole('textbox', { name: 'Name', exact: true })
  await name.fill('Unsaved name')
  state.scopeFailed = true
  await refetchOnFocus(page)
  const warning = page.locator('main .warning-banner')
  await expect(warning).toBeVisible({ timeout: 20_000 })
  await expect(name).toHaveValue('Unsaved name')
  state.scopeFailed = false
  state.scopeEmpty = true
  await warning.getByRole('button', { name: 'Retry', exact: true }).click()
  await expect(page.locator('main .empty-state')).toBeVisible()
  await expect(name).toHaveCount(0)
  await expectTitle(page)

})

test('metering refresh failure preserves an open draft and retry recovers', async ({ page }) => {
  const state: ApiState = { endpoint: '/zev/metering-points/', qualityPeriod: healthPeriod }
  await mockApi(page, state)
  await page.goto('/metering/points')
  await page.getByRole('button', { name: 'Create metering point', exact: true }).click()
  const dialog = page.getByRole('dialog')
  const meterId = dialog.getByRole('textbox', { name: 'Meter ID *', exact: true })
  await meterId.fill('Unsaved meter')
  state.failed = true
  await refetchOnFocus(page)
  const warning = page.locator('main .warning-banner')
  await expect(warning).toBeVisible({ timeout: 20_000 })
  await expect(dialog).toBeVisible()
  await expect(meterId).toHaveValue('Unsaved meter')
  state.failed = false
  // The modal deliberately makes background controls inert.
  await dialog.getByRole('button', { name: 'Cancel', exact: true }).click()
  // The meter ID is unsaved input: leaving asks first.
  await page.getByRole('dialog', { name: 'Discard changes?', exact: true }).getByRole('button', { name: 'Discard', exact: true }).click()
  await warning.getByRole('button', { name: 'Retry', exact: true }).click()
  await expect(warning).toHaveCount(0)
  await expectTitle(page)

})

test('quality empty state gives viewers neutral guidance and metering navigation', async ({ page }) => {
  const state: ApiState = { role: 'viewer', qualityEmpty: true }
  await mockApi(page, state)
  await page.goto('/metering/quality')
  const action = page.locator('main .empty-state').getByRole('link', { name: 'Metering Points', exact: true })
  await expect(page.locator('main .empty-state')).toContainText('No metering points for this selection')
  await expect(page.locator('main .empty-state')).not.toContainText('Add metering points')
  await expect(action).toHaveAttribute('href', '/metering/points')
  state.qualityPeriod = healthPeriod
  await action.click()
  await expect(page).toHaveURL(/\/metering\/points$/)
  await expect(page.locator('main .empty-state h3')).toHaveText('No metering points yet')
  await expect(page.locator('main .empty-state :is(button, a, p), main .metering-toolbar')).toHaveCount(0)

})

test('admin dashboard renders manager summary cards', async ({ page }) => {
  await mockApi(page)
  await page.goto('/dashboard')
  await expect(page.locator('main .kpi-row .stat-card')).toHaveCount(5)
  await expect(page.locator('main .kpi-row .stat-card--accent')).toHaveCount(1)
  await expectTitle(page)

})

for (const role of ['admin', 'manager'] as const) {
  test(`${role} quality route without a community does not leave a blank panel`, async ({ page }, testInfo) => {
    await mockApi(page, { role, scopeEmpty: true })
    const loaded = successfulResponse(page, '/auth/me/')
    await page.goto('/metering/quality')
    await loaded
    await expect(page.locator('main .empty-state')).toBeVisible()
    if (role === 'admin') {
      await expectTitle(page)
      await expect(page.locator('main [role="tabpanel"]')).toHaveCount(0)
      await expect(page).toHaveURL(/\/metering\/quality$/)
    } else {
      await expect(page).toHaveURL(/\/$/)
      await expect(page.locator('main .empty-state a')).toHaveAttribute('href', '/account')
      await expect(page.locator('main h1')).toHaveCount(0)
    }
    await page.screenshot({ path: testInfo.outputPath(`${role}-no-community.png`), fullPage: true })

  })
}

for (const path of ['/', '/dashboard', '/metering/chart', '/metering/points']) {
  test(`former participant opening ${path} reaches only their delivered documents`, async ({ page }) => {
    await mockApi(page, { role: 'former', populated: true })
    await page.goto(path)
    await expect(page).toHaveURL(/\/me\/documents$/)
    await expect(page.getByRole('cell', { name: /^R-1 Invoice/ })).toBeVisible()
    await expectTitle(page)
    await expect(page.locator('main .stat-card, main .metering-toolbar')).toHaveCount(0)

  })
}

test('sheets nested in a compact sheet keep their default padding', async ({ page }) => {
  await mockApi(page)
  await page.goto('/zev-settings/general')
  await expectTitle(page)
  await page.evaluate(() => {
    document.body.insertAdjacentHTML('beforeend', `
      <div class="card import-file-card" data-testid="compact-sheet">
        <div class="card" data-testid="nested-card"></div>
        <div class="table-card" data-testid="nested-table-card"></div>
      </div>
    `)
  })

  for (const [width, defaultPadding] of [[768, '16px'], [769, '20px 24px']] as const) {
    await page.setViewportSize({ width, height: 900 })
    await expect(page.getByTestId('compact-sheet')).toHaveCSS('padding', '9.6px 12.8px')
    await expect(page.getByTestId('nested-card')).toHaveCSS('padding', defaultPadding)
    await expect(page.getByTestId('nested-table-card')).toHaveCSS('padding', defaultPadding)
  }
})

for (const [path, endpoint, text] of [
  ['/participants', '/zev/participants/', 'Participant A'],
  ['/tariffs', '/tariffs/tariffs/series/', 'Tariff 42'],
  ['/admin/accounts/users', '/auth/users/', 'account@example.test · account@example.test'],
  ['/billing/invoices', '/invoices/invoices/period-overview/', 'Participant A'],
  ['/metering/points', '/zev/metering-points/', 'MP-42'],
]) {
  test(`${path} renders populated content at narrow widths`, async ({ page }, testInfo) => {
    await mockApi(page, { populated: true, qualityPeriod: path === '/metering/points' ? healthPeriod : undefined })
    const loaded = successfulResponse(page, endpoint)
    await page.goto(path)
    await loaded
    await expect(page.locator('main').getByText(text, { exact: true }).first()).toBeVisible()
    await expectTitle(page)
    await page.setViewportSize({ width: 400, height: 900 })
    await expect.poll(() => page.locator('aside').evaluate(element => element.getBoundingClientRect().right)).toBeLessThanOrEqual(0)
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
    await expect.poll(() => page.locator('main .page-header, main .card, main .table-card').evaluateAll(elements =>
      elements.filter(element => element.getBoundingClientRect().right > innerWidth + 1).map(element => element.className),
    )).toEqual([])
    await page.screenshot({ path: testInfo.outputPath('populated-400.png'), fullPage: true })

  })
}

const twoZevs = [{ id: '42', name: 'Review ZEV' }, { id: '43', name: 'Other ZEV' }]
const overviewEndpoint = '/invoices/invoices/period-overview/'

async function switchToOtherZev(page: Page) {
  await page.locator('main .community-switch').click()
  await page.getByRole('menuitem', { name: 'Other ZEV' }).click()
}

/**
 * The invoice table's identity cell: the participant's name first, then the
 * invoice number (or the row's billing state) — so match the name's prefix
 * rather than the whole cell.
 */
const participantCell = (page: Page, name: string) => page.getByRole('cell', { name: new RegExp(`^${name}\\b`) })

test('switching communities ignores a late response from the previous selection', async ({ page }) => {
  const state: ApiState = { zevs: twoZevs, populated: true, endpoint: overviewEndpoint }
  await mockApi(page, state)
  const initialParticipants = successfulResponse(page, '/zev/participants/', '42')
  await page.goto('/billing/invoices')
  await expect(participantCell(page, 'Participant A')).toBeVisible()
  // Let both initial loads finish so they cannot satisfy the focus refresh waits.
  await initialParticipants
  await expect(page.locator('.period-charges .table-card')).toBeVisible()
  let release!: () => void
  state.pendingScope = '42'
  state.pending = new Promise<void>(resolve => { release = resolve })
  const oldRequest = new Promise<void>(resolve => { state.onPending = resolve })
  // Charges and their participant list both refresh for the still-selected community.
  const oldCharges = successfulResponse(page, '/invoices/charges/', '42')
  const oldParticipants = successfulResponse(page, '/zev/participants/', '42')
  await refetchOnFocus(page)
  await Promise.all([oldRequest, oldCharges, oldParticipants])
  const newResponse = successfulResponse(page, overviewEndpoint, '43')
  // Selection is optimistic; its requests can precede the preference PATCH.
  state.expectedScope = '43'
  await switchToOtherZev(page)
  await newResponse
  await expect(participantCell(page, 'Participant B')).toBeVisible()
  const oldResponse = successfulResponse(page, overviewEndpoint, '42')
  state.pending = undefined
  release()
  await oldResponse
  await expect(participantCell(page, 'Participant B')).toBeVisible()
  await expect(participantCell(page, 'Participant A')).toHaveCount(0)
  await expect(page.locator('main .eyebrow').first()).toHaveText('Other ZEV')

})

test('removing the selected community reconciles to the remaining community', async ({ page }) => {
  const state: ApiState = { zevs: twoZevs, populated: true, preferred: '42' }
  await mockApi(page, state)
  await page.goto('/billing/invoices')
  await expect(participantCell(page, 'Participant A')).toBeVisible()
  state.transitionScope = '42'
  state.zevs = [twoZevs[1]]
  const loaded = successfulResponse(page, overviewEndpoint, '43')
  await refetchOnFocus(page)
  await loaded
  await expect(participantCell(page, 'Participant B')).toBeVisible()
  await expect(page.locator('main .eyebrow').first()).toHaveText('Other ZEV')
  await expect(participantCell(page, 'Participant A')).toHaveCount(0)
  state.transitionScope = undefined
  const refresh = successfulResponse(page, overviewEndpoint, '43')
  await refetchOnFocus(page)
  await refresh

})

for (const role of ['manager', 'viewer'] as const) {
  test(`${role} provider limits selection to granted communities and respects write access`, async ({ page }) => {
    await mockApi(page, { role, zevs: twoZevs, membershipIds: ['42'], populated: true, qualityPeriod: healthPeriod })
    await page.goto('/metering/points')
    // A viewer's header also notes the read-only access.
    await expect(page.locator('main .eyebrow').first()).toHaveText(role === 'viewer' ? 'Review ZEV · Viewer (read only)' : 'Review ZEV')
    await expect(page.locator('main').getByText('MP-42', { exact: true }).first()).toBeVisible()
    await expect(page.locator('main').getByText('MP-43', { exact: true })).toHaveCount(0)
    await expect(page.locator('.community-switch')).toHaveCount(0)
    await expect(page.getByRole('button', { name: 'New Metering Point', exact: true })).toHaveCount(role === 'manager' ? 1 : 0)
    await expect(page.getByRole('button', { name: 'Add building', exact: true })).toHaveCount(role === 'manager' ? 1 : 0)

  })
}

test('an account without a community receives guidance and recovers after access is granted', async ({ page }) => {
  const state: ApiState = { role: 'none' }
  await mockApi(page, state)
  await page.goto('/')
  await expect(page.locator('main .empty-state')).toBeVisible()
  await expect(page.locator('main .empty-state a')).toHaveAttribute('href', '/account')
  state.role = 'manager'
  const loaded = successfulResponse(page, '/invoices/invoices/readiness/')
  await page.reload()
  await loaded
  await expect(page.getByRole('heading', { name: 'Overview', exact: true })).toBeVisible()
  await expect(page.locator('main .eyebrow').first()).toHaveText('Review ZEV')

})

test('read-only billing checkboxes align with wrapped labels and share their cursor', async ({ page }) => {
  await mockApi(page, { role: 'viewer', language: 'de' })
  await page.setViewportSize({ width: 400, height: 900 })
  await page.goto('/zev-settings/billing')
  const name = de.pages.zevSettings.fields.itemizeTariffBands
  const title = page.getByText(name, { exact: true })
  const checkbox = page.getByRole('checkbox', { name })
  await expect(checkbox).toBeDisabled()
  await expect(checkbox).toHaveCSS('cursor', 'default')
  await expect(title).toHaveCSS('cursor', 'default')
  await page.evaluate(() => document.fonts.ready)
  const { top, height, lineHeight } = await title.evaluate(el => {
    const box = el.getBoundingClientRect()
    return { top: box.top, height: box.height, lineHeight: parseFloat(getComputedStyle(el).lineHeight) }
  })
  expect(height).toBeGreaterThan(lineHeight)
  const center = await checkbox.evaluate(el => {
    const box = el.getBoundingClientRect()
    return box.top + box.height / 2
  })
  expect(Math.abs(center - (top + lineHeight / 2))).toBeLessThanOrEqual(1)
})

test('scope refresh failures retain email editor local state and its DOM node', async ({ page }) => {
  const state: ApiState = {}
  await mockApi(page, state)
  await page.goto('/zev-settings/documents')
  const toggle = page.locator('.zev-email-fields-toggle button')
  await toggle.click()
  await expect(toggle).toHaveAttribute('aria-expanded', 'true')
  const original = await toggle.elementHandle()
  state.scopeFailed = true
  await refetchOnFocus(page)
  const warning = page.locator('main .warning-banner')
  await expect(warning).toBeVisible({ timeout: 20_000 })
  await expect(toggle).toHaveAttribute('aria-expanded', 'true')
  expect(await toggle.evaluate((node, original) => node === original, original)).toBe(true)
  state.scopeFailed = false
  await warning.getByRole('button', { name: 'Retry', exact: true }).click()
  await expect(warning).toHaveCount(0)
  await expect(toggle).toHaveAttribute('aria-expanded', 'true')

})

async function openMeterDraft(page: Page, mode: 'create' | 'edit') {
  if (mode === 'create') await page.getByRole('button', { name: 'New Metering Point', exact: true }).click()
  else {
    await page.getByRole('button', { name: 'More actions for MP-42', exact: true }).click()
    await page.getByRole('menuitem', { name: 'Edit', exact: true }).click()
  }
  await page.getByRole('dialog').getByRole('textbox', { name: 'Meter ID *', exact: true }).fill('Unsaved meter')
}

for (const mode of ['create', 'edit'] as const) {
  test(`${mode} meter draft closes after a non-admin membership is removed`, async ({ page }) => {
    const state: ApiState = { role: 'manager', zevs: twoZevs, preferred: '42', populated: true, qualityPeriod: healthPeriod }
    await mockApi(page, state)
    await page.goto('/metering/points')
    await expect(page.locator('main').getByText('MP-42', { exact: true }).first()).toBeVisible()
    await openMeterDraft(page, mode)
    state.transitionScope = '42'
    state.zevs = [twoZevs[1]]
    await refetchOnFocus(page)
    await expect(page.getByRole('dialog')).toHaveCount(0)
    await expect(page.locator('main').getByText('MP-43', { exact: true }).first()).toBeVisible()
    state.transitionScope = undefined
    const refreshed = successfulResponse(page, '/zev/metering-points/', '43')
    await refetchOnFocus(page)
    await refreshed

  })

  test(`${mode} meter saves to its original community after a cached refresh failure`, async ({ page }) => {
    const state: ApiState = { endpoint: '/zev/metering-points/', populated: true, qualityPeriod: healthPeriod }
    await mockApi(page, state)
    let submitted!: (request: { method: string; path: string; payload: Record<string, unknown> }) => void
    const submission = new Promise<{ method: string; path: string; payload: Record<string, unknown> }>(resolve => { submitted = resolve })
    await page.route('**/api/v1/zev/metering-points/**', async route => {
      const request = route.request()
      if (request.method() === 'GET') return route.fallback()
      const payload = request.postDataJSON()
      submitted({ method: request.method(), path: new URL(request.url()).pathname, payload })
      await route.fulfill({ json: { id: 'mp42', ...payload } })
    })
    await page.goto('/metering/points')
    await expect(page.locator('main').getByText('MP-42', { exact: true }).first()).toBeVisible()
    await openMeterDraft(page, mode)
    state.failed = true
    await refetchOnFocus(page)
    await expect(page.locator('main .warning-banner')).toBeVisible({ timeout: 20_000 })
    await expect(page.getByRole('dialog').getByRole('textbox', { name: 'Meter ID *', exact: true })).toHaveValue('Unsaved meter')
    state.failed = false
    const refreshed = successfulResponse(page, '/zev/metering-points/', '42')
    await page.getByRole('dialog').getByRole('button', { name: mode === 'edit' ? 'Save Changes' : 'Create Metering Point', exact: true }).click()
    const saved = await submission
    expect(saved.method).toBe(mode === 'edit' ? 'PATCH' : 'POST')
    expect(saved.path).toBe(`/api/v1/zev/metering-points/${mode === 'edit' ? 'mp42/' : ''}`)
    expect(saved.payload).toMatchObject({ zev: '42', meter_id: 'Unsaved meter' })
    await refreshed
    await expect(page.getByRole('dialog')).toHaveCount(0)
    await expect(page.locator('main .warning-banner')).toHaveCount(0)

  })
}

test('feasibility distinguishes loading, a failed flag check and confirmed disabled', async ({ page }) => {
  let release!: () => void
  const endpoint = '/feasibility/enabled/'
  const state: ApiState = { endpoint, pending: new Promise<void>(resolve => { release = resolve }) }
  await mockApi(page, state)
  await page.goto('/feasibility')
  await expect(page.locator('main .skeleton-block').first()).toBeVisible()
  state.failed = true
  state.pending = undefined
  release()
  const error = page.locator('main [role="alert"]')
  await expect(error).toBeVisible({ timeout: 20_000 })
  state.failed = false
  const loaded = successfulResponse(page, endpoint)
  await error.getByRole('button', { name: 'Retry', exact: true }).click()
  await loaded
  await expect(page.locator('main .card .muted')).toBeVisible()
  await expect(error).toHaveCount(0)
  await expectTitle(page)

})

test('meter inventory waits for management scope and offers recovery before querying', async ({ page }) => {
  const state: ApiState = { scopeFailed: true, populated: true, qualityPeriod: healthPeriod }
  await mockApi(page, state)
  const inventories: string[] = []
  page.on('request', request => {
    if (new URL(request.url()).pathname.endsWith('/zev/metering-points/')) inventories.push(request.url())
  })
  await page.goto('/metering/points')
  await expectTitle(page)
  await expect(page.locator('main [role="alert"]')).toBeVisible({ timeout: 20_000 })
  expect(inventories).toEqual([])
  state.scopeFailed = false
  state.scopeEmpty = true
  const empty = successfulResponse(page, '/zev/zevs/')
  await page.getByRole('button', { name: 'Retry', exact: true }).click()
  await empty
  await expect(page.locator('main .empty-state')).toBeVisible()
  expect(inventories).toEqual([])
  state.scopeEmpty = false
  const populated = successfulResponse(page, '/zev/metering-points/', '42')
  await page.reload()
  await populated
  await expect(page.locator('main').getByText('MP-42', { exact: true }).first()).toBeVisible()
  await expectTitle(page)

})

test('disabling a manager community closes the assignment draft and leaves read-only meters', async ({ page }) => {
  const state: ApiState = { role: 'manager', populated: true, zevs: [twoZevs[0]], qualityPeriod: healthPeriod }
  await mockApi(page, state)
  await page.goto('/metering/points')
  await expect(page.locator('main').getByText('MP-42', { exact: true }).first()).toBeVisible()
  await page.getByRole('button', { name: 'Assign participant', exact: true }).first().click()
  await expect(page.getByRole('dialog')).toBeVisible()
  state.zevs = [{ ...twoZevs[0], disabled_at: '2026-10-02T12:00:00Z' }]
  await refetchOnFocus(page)
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page.locator('main').getByText('MP-42', { exact: true }).first()).toBeVisible()
  await expect(page.locator('main .metering-toolbar .toolbar-actions')).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Assign participant', exact: true })).toHaveCount(0)

})

test('multi-community participants see their selected meter context and all-community documents', async ({ page }) => {
  await mockApi(page, { role: 'participant', zevs: twoZevs, preferred: '43', populated: true, qualityPeriod: healthPeriod })
  const meters = successfulResponse(page, '/zev/metering-points/', '43')
  await page.goto('/metering/points')
  await meters
  await expect(page.locator('main .eyebrow').first()).toHaveText('Other ZEV')
  await expect(page.locator('main').getByText('MP-43', { exact: true }).first()).toBeVisible()
  await expect(page.locator('main').getByText('MP-42', { exact: true })).toHaveCount(0)
  await expect(page.locator('main .metering-toolbar .toolbar-actions')).toHaveCount(0)
  const summary = successfulResponse(page, '/dashboard-summary/', '43')
  await page.goto('/dashboard')
  await summary
  await expect(page.locator('main .eyebrow').first()).toHaveText('Other ZEV')
  await page.getByRole('link', { name: 'My documents', exact: true }).click()
  await expect(page.locator('main h1')).toHaveText('My documents')
  await expect(page.locator('main .eyebrow')).toHaveText('All your communities')
  await expect(page.locator('tbody')).toContainText('R-1')

})
