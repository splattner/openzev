import { expect, test } from '@playwright/test'
import { apiErrors, mockApi, type ApiState } from './page-anatomy-fixtures'
import type { AttentionItem, Invoice, InvoicePeriodParticipantRow, ReadinessPeriod } from '../src/types/api'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })
test.afterEach(({ page }) => expect(apiErrors.get(page) ?? []).toEqual([]))

test('overview preserves warning links and expanded period details at desktop and narrow widths', async ({ page }, testInfo) => {
  await mockApi(page)
  const meterId = 'CH1046312325408784908926909135475'
  const readiness: ReadinessPeriod = {
    period: { start: '2026-09-01', end: '2026-09-30', interval: 'monthly', source: 'calendar', ended: true },
    next_action: 'fix_metering',
    steps: [
      { key: 'metering', status: 'warn', count: 1, link: '/metering/quality', detail_data: {
        missing_days: 2, partial_days: 1,
        meters: [{ meter_id: meterId, missing_days: 2, partial_days: 1, from: '2026-09-01', to: '2026-09-29' }],
      } },
      { key: 'tariffs', status: 'warn', count: 2, total: 30, link: '/tariffs',
        detail_data: { ranges: [{ from: '2026-09-13', to: '2026-09-14' }] } },
      { key: 'generated', status: 'todo', count: 0, total: 1, link: '/billing/invoices',
        detail_data: { missing_participants: ['Robin Meier'] } },
      { key: 'charges', status: 'warn', count: 1, detail_data: { unbilled_charges: ['Parking'] }, link: '/billing/invoices' },
    ],
  }
  const items: AttentionItem[] = [
    { id: 'failed', type: 'email_failed', label: 'API fallback', invoice_number: 'R-FAIL',
      recipient: 'participant@example.test', link: '/billing/invoices/1' },
    { id: 'validity', type: 'participant_validity', label: 'API fallback', participant_name: 'Participant A',
      valid_to: '2026-10-31', link: '/participants?focus=p1&field=valid_to' },
  ]
  await page.route('**/api/v1/invoices/invoices/readiness/**', route => route.fulfill({
    json: { zev_id: '42', ...readiness, periods: [readiness] },
  }))
  await page.route('**/api/v1/invoices/invoices/attention/**', route => route.fulfill({ json: { zev_id: '42', items } }))
  await page.goto('/')
  const details = page.locator('.overview-period-pending')
  await page.getByText('Period details', { exact: true }).press('Enter')
  const red = 'rgb(185, 28, 28)'
  const gold = 'rgb(133, 77, 14)'
  const links = [
    [page.getByRole('link', { name: '2 of 30 day(s) without an energy tariff' }), red],
    [page.getByRole('link', { name: 'Charges without a recipient (1) · Parking' }), gold],
    [page.getByRole('link', { name: /Invoice R-FAIL.*email.*failed/ }), red],
    [page.getByRole('link', { name: /Participant A ends.*check meter assignments/ }), gold],
  ] as const
  for (const width of [1440, 400]) {
    await page.setViewportSize({ width, height: 900 })
    if (width === 400) {
      await expect.poll(() => page.locator('aside').evaluate(element => element.getBoundingClientRect().right)).toBeLessThanOrEqual(0)
    }
    await expect(page.locator('.overview-period-lead')).toHaveCSS('color', gold)
    await expect(page.locator('.overview-community-notices')).toHaveCSS('background-color', 'rgb(255, 255, 255)')
    for (const [link, color] of links) {
      await expect(link).toBeVisible()
      await expect(link).toHaveCSS('color', color)
      await expect(link).toHaveCSS('text-decoration-line', 'underline')
    }
    await expect(details.getByText(meterId)).toBeVisible()
    await expect(details.getByText('13.09.2026 – 14.09.2026')).toBeVisible()
    await expect(details.getByText('Robin Meier')).toBeVisible()
    await expect(details.getByRole('link')).toHaveCount(1)
    expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false)
    await page.screenshot({ path: testInfo.outputPath(`overview-severity-${width}.png`), fullPage: true })
  }
})

test('overview aligns period actions and describes links with the exact dates', async ({ page }) => {
  await mockApi(page)
  const first: ReadinessPeriod = {
    period: { start: '2025-11-01', end: '2026-01-31', interval: null, source: 'invoice', ended: true },
    next_action: 'approve',
    steps: [
      { key: 'approved', status: 'todo', count: 3, link: '/billing/invoices' },
      { key: 'sent', status: 'todo', count: 1, link: '/billing/invoices' },
    ],
  }
  const periods: ReadinessPeriod[] = [first, {
    period: { ...first.period, start: '2025-10-01', end: '2025-10-31' }, next_action: 'none', steps: [],
  }]
  await page.route('**/api/v1/invoices/invoices/readiness/**', route => route.fulfill({
    json: { zev_id: '42', ...first, periods },
  }))
  await page.goto('/')
  const card = page.getByRole('article', { name: 'November 2025 – January 2026' })
  const dates = '01.11.2025 – 31.01.2026'
  await expect(card.getByRole('link', { name: 'Review invoices' })).toHaveAccessibleDescription(dates)
  await page.getByText('Completed periods', { exact: true }).click()
  await expect(page.getByRole('link', { name: 'Open invoices' })).toHaveAccessibleDescription('01.10.2025 – 31.10.2025')
  await page.evaluate(() => document.fonts.ready)
  const centers = await card.locator(':scope > header, :scope > a').evaluateAll(elements => elements.map(element => {
    const rect = element.getBoundingClientRect()
    return rect.top + rect.height / 2
  }))
  expect(Math.abs(centers[0] - centers[1])).toBeLessThan(1)

  for (const month of ['02', '03', '04']) {
    periods.push({
      ...first, period: { ...first.period, start: `2026-${month}-01`, end: `2026-${month}-28` },
      steps: [first.steps[0]],
    })
  }
  await page.reload()
  await card.getByText('Period details').click()
  await expect(card.getByRole('link')).toHaveCount(3)
  await expect(card.getByRole('link', { name: 'Delivery', exact: true })).toHaveAccessibleDescription(dates)
  const balance = card.getByRole('link', { name: 'Grid meter check' })
  await expect(balance).toHaveAccessibleDescription(dates)
  await expect(balance).toHaveAttribute('href', '/dashboard?tab=grid-balance&period_start=2025-11-01&period_end=2026-01-31')
  const actions = page.locator('.overview-period-card > a.button')
  await expect(actions).toHaveCount(4)
  for (const [width, columns] of [[623, 1], [624, 2], [943, 2], [944, 3]]) {
    await page.locator('.billing-periods').evaluate((el, px) => { el.style.width = `${px}px` }, width)
    const tops = await actions.evaluateAll(links => links.map(link => Math.round(link.getBoundingClientRect().top)))
    expect(tops.filter(top => top === tops[0])).toHaveLength(columns)
    expect(await page.locator('.billing-periods').evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  }
})

const period = { period_start: '2026-09-01', period_end: '2026-09-30' }
const invoice: Invoice = {
  id: '1', invoice_number: 'R-1', zev: '42', zev_name: 'Review ZEV',
  participant: 'p1', participant_name: 'Participant A', ...period,
  status: 'draft', total_chf: '123.45', pdf_status: 'ready', pdf_url: '/stored.pdf', allowed_actions: [],
}
const row: InvoicePeriodParticipantRow = {
  participant_id: 'p1', participant_name: 'Participant A', participant_email: 'participant@example.test',
  participant_kind: 'person', participant_name_addition: '', participant_valid_from: '2026-01-01',
  participant_valid_to: null, party_id: 'party-1', metering_point_labels: [],
  invoice, generation_eligibility: { state: 'eligible', invoice_id: null, invoice_number: null }, metering_data_complete: true,
  metering_points_total: 1, metering_points_with_data: 1, missing_meter_ids: [],
}
const issuedRow = { ...row, generation_eligibility: null }
const rows: InvoicePeriodParticipantRow[] = [
  { ...row, invoice: { ...invoice, allowed_actions: ['approve', 'delete'] } },
  { ...issuedRow, participant_id: 'p2', participant_name: 'Participant B', invoice: {
    ...invoice, id: '2', invoice_number: 'R-2', status: 'approved', pdf_url: null, pdf_status: 'pending', last_email_status: 'pending',
  } },
  { ...issuedRow, participant_id: 'p3', participant_name: 'Participant C', invoice: {
    ...invoice, id: '3', invoice_number: 'R-3', status: 'sent', pdf_url: null, pdf_status: 'failed', last_email_status: 'failed',
  } },
]

test('BFE warnings preserve the invoice review link and only eligible drafts offer approval', async ({ page }, testInfo) => {
  const january = { period_start: '2027-01-01', period_end: '2027-01-31' }
  const invoices = '/billing/invoices?' + new URLSearchParams(january)
  await mockApi(page, {
    period: ['2027-03-01', '2027-03-31'], qualityPeriod: ['2027-03-01', '2027-03-31'], year: 2026,
    invoicePeriod: [january.period_start, january.period_end],
    periodRows: [
      { ...row, invoice: {
        ...invoice, ...january, allowed_actions: ['delete'], total_chf: '-6.00',
        items: [{ id: '1', item_type: 'feed_in', tariff_category: 'energy', description: 'Feed-in credit',
          quantity_kwh: '100', unit: 'kWh', unit_price_chf: '-0.06000', total_chf: '-6.00', sort_order: 1 }],
      } },
      { ...row, participant_id: 'p2', participant_name: 'Participant B', invoice: {
        ...invoice, ...january, id: '2', invoice_number: 'R-2', participant: 'p2', participant_name: 'Participant B',
        allowed_actions: ['approve', 'delete'],
        items: [{ id: '2', item_type: 'grid_energy', tariff_category: 'energy', description: 'Grid energy',
          quantity_kwh: '500', unit: 'kWh', unit_price_chf: '0.24690', total_chf: '123.45', sort_order: 1 }],
      } },
    ],
  })
  await page.clock.setFixedTime(new Date('2027-03-02T12:00:00Z'))
  const periods: ReadinessPeriod[] = [{
    period: { start: january.period_start, end: january.period_end, interval: 'monthly', source: 'calendar', ended: true },
    next_action: 'approve',
    steps: [{ key: 'approved', status: 'todo', count: 2, link: invoices,
      detail_data: { price_issues: ['bfe_market_billing_unavailable'] } }],
  }, {
    period: { start: '2027-02-01', end: '2027-02-28', interval: 'monthly', source: 'calendar', ended: true },
    next_action: 'fix_tariffs',
    steps: [{ key: 'tariffs', status: 'warn', count: 28, total: 28, link: '/tariffs',
      detail_data: { price_issues: ['bfe_market_billing_unavailable', 'bfe_market_import_failed', 'bfe_publication_pending'] } }],
  }]
  await page.route('**/api/v1/invoices/invoices/readiness/**', route => route.fulfill({
    json: { zev_id: '42', ...periods[0], periods },
  }))
  await page.goto('/')
  const prices = page.getByRole('article', { name: 'February 2027' })
  const drafts = page.getByRole('article', { name: 'January 2027' })
  await expect(prices).toContainText('The last BFE market price import failed.')
  await expect(prices).toContainText('Both BFE prices are missing.')
  await expect(drafts).toContainText('Billing with BFE quarter-hour market prices is still disabled.')
  const review = drafts.getByRole('link', { name: 'Review invoices' })
  await expect(review).toHaveAttribute('href', invoices)
  async function capture(view: string) {
    for (const width of [1440, 400]) {
      await page.setViewportSize({ width, height: 900 })
      await page.mouse.move(0, 0)
      await page.evaluate(() => document.fonts.ready)
      if (width === 400) {
        await expect.poll(() => page.locator('aside').evaluate(el => el.getBoundingClientRect().right)).toBeLessThanOrEqual(0)
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false)
      await page.screenshot({ path: testInfo.outputPath(`bfe-${view}-${width}.png`), fullPage: true, animations: 'disabled' })
    }
  }
  await capture('overview')
  await review.click()
  await expect(page.getByRole('button', { name: 'Approve 1 invoice', exact: true })).toBeVisible()
  const entries = page.locator('.invoice-rows tbody tr')
  await expect(entries).toHaveCount(2)
  await expect(page.getByText(/CSV unavailable/)).toHaveCount(0)
  const approve = { name: 'Approve', exact: true }
  await expect(entries.filter({ hasText: 'R-1' }).getByRole('button', approve)).toHaveCount(0)
  await expect(entries.filter({ hasText: 'R-2' }).getByRole('button', approve)).toBeVisible()
  await capture('invoices')
})

test('Assign lines up on mid-width payment cards with different closing labels', async ({ page }) => {
  await page.setViewportSize({ width: 800, height: 900 })
  await mockApi(page)
  const payment = {
    zev: '42', booked_on: '2026-09-01', status: 'open', currency: 'CHF', amount: '100.00', is_reversal: false,
  }
  const results = [
    { ...payment, id: 'full', debtor_name: 'Anna', remaining: '100.00', reason: 'no_reference', payments: [] },
    { ...payment, id: 'partial', debtor_name: 'Ben', remaining: '4.25', reason: 'overpaid',
      payments: [{ invoice_id: '1', invoice_number: 'R-1', amount_chf: '95.75' }] },
  ]
  await page.route('**/api/v1/invoices/bank-transactions/**', route => route.fulfill({
    json: { count: results.length, next: null, previous: null, results },
  }))
  await page.goto('/billing/payments')
  const cards = page.locator('.payment-rows tbody tr')
  await expect(cards.first()).toHaveCSS('display', 'grid')
  await expect(cards.getByRole('button', { name: 'Close without an invoice' })).toBeVisible()
  await expect(cards.getByRole('button', { name: 'Close remainder' })).toBeVisible()
  const assign = cards.getByRole('button', { name: 'Assign', exact: true })
  await expect(assign).toHaveCount(2)
  const [full, partial] = await assign.evaluateAll(buttons => buttons.map(button => button.getBoundingClientRect().left))
  expect(partial).toBeCloseTo(full, 0)
})

test('settling an invoice keeps focus on its row when the menu becomes a button', async ({ page }) => {
  const sent: Invoice = {
    ...invoice, status: 'sent', pdf_url: null, paid_chf: '10.00', outstanding_chf: '113.45', updated_at: '2026-03-01T08:00:00Z',
    allowed_actions: ['record_payment'],
  }
  const paid: Invoice = { ...sent, status: 'paid', paid_chf: '123.45', outstanding_chf: '0.00', allowed_actions: [] }
  const state: ApiState = { periodRows: [{ ...issuedRow, invoice: sent }] }
  await mockApi(page, state)
  await page.route('**/api/v1/invoices/invoices/1/confirm-payment/', async route => {
    state.periodRows = [{ ...issuedRow, invoice: paid }]
    await route.fulfill({ json: paid })
  })
  await page.goto('/billing/invoices')
  await page.locator('.invoice-row-actions button[aria-haspopup="menu"]').click()
  await page.getByRole('menuitem', { name: 'Record payment', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: 'Record payment', exact: true }).click()
  await expect(dialog).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Generate PDF', exact: true })).toBeFocused()
})

// Long identity, several meters, every issue at once and a large amount.
const demanding: InvoicePeriodParticipantRow = {
  ...issuedRow, participant_id: 'p4', participant_name: 'Genossenschaft Sonnenhof Wohnbau und Gewerbe Oberwinterthur',
  participant_kind: 'organisation', participant_name_addition: 'c/o Verwaltung Muster & Partner Treuhand GmbH',
  participant_email: '', participant_valid_to: '2026-09-17', party_id: 'party-coop',
  metering_point_labels: ['Gewerbefläche Erdgeschoss Nord', 'Tiefgarage Einstellplatz 117', 'Allgemeinstrom Treppenhaus B'],
  metering_data_complete: false, metering_points_total: 3, metering_points_with_data: 1,
  missing_meter_ids: ['CH-1001', 'CH-1002'],
  missing_meter_details: [{ meter_id: 'CH-1001', missing_days: 17, partial_days: 1 }, { meter_id: 'CH-1002', missing_days: 0, partial_days: 3 }],
  invoice: { ...invoice, id: '4', invoice_number: 'R-2026-09-000004', status: 'approved', total_chf: '1234567.85',
    pdf_url: null, pdf_status: 'failed', last_email_status: 'failed' },
}
const layoutRows = [...rows, demanding, { ...demanding, participant_id: 'p5', participant_valid_to: null,
  metering_point_labels: ['Parkplatz 3'], metering_data_complete: true, metering_points_with_data: 3,
  missing_meter_ids: [], missing_meter_details: [], invoice: { ...demanding.invoice!, id: '5', invoice_number: 'R-5', pdf_status: 'ready', pdf_url: '/r5.pdf', last_email_status: null,
    credit_applied_chf: '100.00', amount_due_chf: '1234467.85' } }]

for (const [language, sortLabel] of Object.entries({ en: 'Sort by', de: 'Sortieren nach', fr: 'Trier par', it: 'Ordina per' })) {
  test(`compact invoice controls fit desktop and narrow widths in ${language}`, async ({ page }, testInfo) => {
    await mockApi(page, { periodRows: layoutRows, language })
    await page.setViewportSize({ width: 1280, height: 768 })
    await page.goto('/billing/invoices')
    const table = page.locator('.invoice-rows table')
    const sort = page.locator('.invoice-rows').getByRole('combobox', { name: sortLabel })
    await expect(table.locator('tbody tr')).toHaveCount(5)
    await expect(table.locator('thead th')).toHaveCount(4)
    await expect(sort).toHaveCount(0)
    const creditedAmount = table.locator('tbody tr').filter({ hasText: 'R-5' }).locator('.invoice-row-total')
    const creditedPrefixes = creditedAmount.locator('.invoice-currency-prefix')
    await expect(creditedPrefixes).toHaveCount(2)
    await expect(creditedAmount.locator('.invoice-amount-due')).toHaveCount(1)
    await expect(creditedAmount).toContainText('1234467.85', { useInnerText: true })
    await expect(creditedAmount).not.toContainText('CHF', { useInnerText: true })
    // Nothing in a cell spills over its neighbours, however long.
    const demandingRow = table.locator('tbody tr').filter({ hasText: 'Sonnenhof' }).first()
    await expect(demandingRow.locator('.invoice-row-issues > *')).toHaveCount(4)
    await expect(demandingRow).toContainText('Tiefgarage Einstellplatz 117')
    for (const cell of await demandingRow.locator('td').all()) {
      expect(await cell.evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBe(true)
    }
    // Enough of the first normal row is visible to start reviewing without scrolling.
    expect((await table.locator('tbody tr').first().boundingBox())!.y).toBeLessThan(560)
    // The period stepper and the batch actions each keep to one line (longer
    // languages move the actions below the stepper); the filters take another.
    for (const group of ['.period-selector', '.invoice-batch-actions']) {
      const tops = await page.locator(`.invoice-command-bar ${group} button`).evaluateAll(elements =>
        elements.map(element => Math.round(element.getBoundingClientRect().top)))
      expect(new Set(tops).size).toBe(1)
    }
    const filters = page.locator('.filter-tab')
    await expect(filters).toHaveCount(5)
    const positions = await filters.evaluateAll(elements => elements.map(element => element.getBoundingClientRect().top))
    expect(new Set(positions).size).toBe(1)
    // Each row is one line of actions: the progress icons and buttons never wrap.
    for (const cell of await table.locator('tbody td.invoice-actions-cell').all()) {
      const buttons = await cell.locator('button').evaluateAll(elements => elements.map(element => Math.round(element.getBoundingClientRect().top)))
      expect(new Set(buttons).size).toBe(1)
    }
    await page.screenshot({ path: testInfo.outputPath(`billing-${language}-1280.png`), fullPage: true })

    await table.locator('th.numeric button').focus()
    await page.setViewportSize({ width: 400, height: 850 })
    await expect.poll(() => page.locator('aside').evaluate(element => element.getBoundingClientRect().right)).toBeLessThanOrEqual(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)).toBe(false)
    for (const control of await page.locator('.invoice-command-bar button, .filter-tab, .invoice-rows button').all()) {
      const box = await control.boundingBox()
      expect(box!.x).toBeGreaterThanOrEqual(0)
      expect(box!.x + box!.width).toBeLessThanOrEqual(401)
    }
    // Rows become cards: the amount sits beside the name, never off-screen.
    const firstRow = table.locator('tbody tr').first()
    expect(await firstRow.evaluate(element => getComputedStyle(element).display)).toBe('grid')
    // Cards stay a table for assistive technology, column headers included.
    await expect(table).toHaveCount(1)
    await expect(table.getByRole('columnheader')).toHaveCount(4)
    await expect(table.getByRole('row')).toHaveCount(6)
    await expect(table.locator('thead button')).toHaveCount(0)
    await expect(sort).toBeFocused()
    await expect.poll(() => page.locator('.invoice-rows').evaluate(el => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(1)
    await expect(sort).toHaveValue('')
    await expect(sort.locator('option')).toHaveCount(7)
    expect(await sort.evaluate(el => el.getBoundingClientRect().right)).toBeLessThanOrEqual(400)
    const name = await firstRow.locator('.invoice-row-name').boundingBox()
    const total = await firstRow.locator('.invoice-row-total').boundingBox()
    expect(Math.abs(name!.y - total!.y)).toBeLessThan(8)
    // The amount header is out of sight, so the card names the currency.
    await expect(firstRow.locator('.invoice-row-total')).toContainText(/^CHF /, { useInnerText: true })
    await expect(creditedPrefixes.first()).toBeVisible()
    await expect(creditedPrefixes.last()).toBeVisible()
    for (const total of await table.locator('.invoice-row-total').all()) {
      const box = await total.boundingBox()
      expect(box!.x + box!.width).toBeLessThanOrEqual(401)
    }
    await filters.nth(1).focus()
    await page.keyboard.press('Space')
    await expect(filters.nth(1)).toHaveAttribute('aria-pressed', 'true')
    await expect(table.locator('tbody tr')).toHaveCount(1)
    await expect(sort).toHaveCount(0)
    await expect(filters.nth(1)).toBeFocused()
    await page.keyboard.press('Space')
    await expect(table.locator('tbody tr')).toHaveCount(5)
    await expect(sort).toBeVisible()
    await page.screenshot({ path: testInfo.outputPath(`billing-${language}-400.png`), fullPage: true })
  })
}

test('invoice cards keep their order through one and zero matches until reset', async ({ page }) => {
  await mockApi(page, { periodRows: layoutRows })
  await page.setViewportSize({ width: 400, height: 850 })
  await page.goto('/billing/invoices')
  const sheet = page.locator('.invoice-rows')
  const sort = sheet.getByRole('combobox', { name: 'Sort by' })
  const search = page.locator('.page-toolbar input[type="search"]')
  await sort.selectOption('-amount')
  await expect(sheet.locator('th.numeric')).toHaveAttribute('aria-sort', 'descending')
  await search.fill('R-1')
  await expect(sheet.locator('tbody tr')).toHaveCount(1)
  await expect(sort).toHaveCount(0)
  await search.fill('No such participant')
  await expect(sheet).toHaveCount(0)
  await search.clear()
  await expect(sort).toHaveValue('-amount')
  await expect(sheet.locator('tbody tr').first()).toContainText('Sonnenhof')
  await sort.selectOption({ value: '' })
  await expect(sheet.locator('tbody tr').first()).toContainText('Participant A')
})

for (const scope of ['viewer', 'disabled-manager'] as const) {
  test(`${scope} retains covering and conflict navigation without writes`, async ({ page }) => {
    await mockApi(page, {
      role: scope === 'viewer' ? 'viewer' : 'manager',
      zevs: [{ id: '42', name: 'Review ZEV', disabled_at: scope === 'disabled-manager' ? '2026-10-01' : null }],
      periodRows: [
        { ...row, invoice: null, generation_eligibility: { state: 'covered', invoice_id: '1', invoice_number: 'R-1' } },
        { ...row, participant_id: 'p2', participant_name: 'Participant B', invoice: null,
          generation_eligibility: { state: 'blocked', invoice_id: '1', invoice_number: 'R-1' },
          metering_data_complete: false, metering_points_with_data: 0, missing_meter_ids: ['CH-MISSING'],
          missing_meter_details: [{ meter_id: 'CH-MISSING', missing_days: 3, partial_days: 0 }],
        },
        { ...row, participant_id: 'p3', participant_name: 'Participant C', invoice: { ...invoice, status: 'cancelled' },
          generation_eligibility: { state: 'covered', invoice_id: '1', invoice_number: 'R-1' } },
      ],
    })
    await page.goto('/billing/invoices')
    await expect(page.locator('.invoice-rows tbody tr')).toHaveCount(3)
    // A covered row names the invoice that bills it, as a link.
    await expect(page.locator('.invoice-progress-covered')).toHaveCount(2)
    await expect(page.locator('.invoice-progress-covered').first()).toContainText('Already billed R-1')
    await expect(page.getByRole('button', { name: 'Review conflict', exact: true })).toHaveCount(1)
    await expect(page.locator('.invoice-row-issues').getByText('Invoice R-1 blocks generation', { exact: true })).toBeVisible()
    await expect(page.getByText('CH-MISSING (3 missing days)')).toBeVisible()
    await expect(page.locator('main .invoice-batch-actions button')).toHaveCount(2)
    await expect(page.getByRole('button', { name: 'Electricity costs (XLSX)', exact: true })).toBeEnabled()
    await expect(page.getByRole('button', { name: 'Download all PDFs (1)', exact: true })).toBeEnabled()
    await expect(page.locator('.invoice-batch-actions, .invoice-row-actions').getByRole('button', { name: /Generate|Approve|Send/ })).toHaveCount(0)
    // Filtering stays available to read-only accounts.
    await page.getByRole('button', { name: 'Issues 1', exact: true }).click()
    await expect(page.locator('.invoice-rows tbody tr')).toHaveCount(1)
    await expect(page.locator('.invoice-rows tbody')).toContainText('Participant B')
    await page.getByRole('button', { name: 'All 3', exact: true }).click()
    await expect(page.locator('.invoice-rows tbody tr')).toHaveCount(3)
    await page.locator('.invoice-progress-covered a').first().click()
    await expect(page).toHaveURL(/\/billing\/invoices\/1$/)
    await page.getByRole('link', { name: 'Back to Invoices', exact: true }).click()
    await expect(page).toHaveURL(/period_start=2026-09-01&period_end=2026-09-30/)
    await expect(page.locator('.invoice-rows tbody tr')).toHaveCount(3)
    await expect(page.locator('.period-charges .table-card')).toBeVisible()
  })
}

test('row filtering leaves the whole-period batch payload and pending controls intact', async ({ page }) => {
  const state: ApiState = { periodRows: rows.map(entry => ({ ...entry })) }
  await mockApi(page, state)
  let finish!: () => void
  const pending = new Promise<void>(resolve => { finish = resolve })
  await page.route('**/api/v1/invoices/invoices/approve-all/', async route => {
    expect(route.request().postDataJSON()).toEqual({ zev_id: '42', ...period })
    await pending
    state.periodRows![0] = { ...issuedRow, invoice: { ...invoice, status: 'approved' } }
    await route.fulfill({ json: { approved: 1 } })
  })
  await page.goto('/billing/invoices')
  const filters = page.locator('.filter-tab')
  await expect(filters).toHaveCount(5)
  const search = page.getByRole('searchbox', { name: 'Search this billing period' })
  await search.fill('R-2')
  await filters.nth(2).click()
  await expect(page.locator('.invoice-rows tbody tr')).toHaveCount(1)
  await expect(page.locator('.invoice-rows tbody')).toContainText('Participant B')
  await expect(page.getByText(/Batch actions apply to the whole period/)).toBeVisible()
  const request = page.waitForRequest('**/api/v1/invoices/invoices/approve-all/')
  await page.getByRole('button', { name: 'Approve 1 invoice', exact: true }).click()
  await request
  await expect(page.getByRole('button', { name: 'Approve 1 invoice', exact: true })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Download all PDFs (1)', exact: true })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'More batch actions', exact: true })).toBeDisabled()
  finish()
  await expect(page.getByRole('button', { name: 'Send 2 invoices', exact: true })).toBeEnabled()
  await expect(page.locator('.invoice-rows tbody tr')).toHaveCount(1)
  await search.clear()
  await expect(page.locator('.invoice-rows tbody tr')).toHaveCount(2)
})

test('a PDF retry leaves the Issues filter and count together', async ({ page }) => {
  const failed: InvoicePeriodParticipantRow = { ...row, participant_id: 'p2', participant_name: 'Participant B',
    invoice: { ...invoice, id: '2', invoice_number: 'R-2', pdf_url: null, pdf_status: 'failed' } }
  const state: ApiState = { periodRows: [row, failed] }
  await mockApi(page, state)
  let finish!: () => void
  const pending = new Promise<void>(resolve => { finish = resolve })
  await page.route('**/api/v1/invoices/invoices/2/generate-pdf/', async route => {
    await pending
    state.periodRows = [row, { ...failed, invoice: { ...failed.invoice!, pdf_url: '/r-2.pdf', pdf_status: 'ready' } }]
    await route.fulfill({ json: { pdf_url: '/r-2.pdf' } })
  })
  await page.goto('/billing/invoices')
  await page.getByRole('button', { name: 'Issues 1', exact: true }).click()
  await expect(page.locator('.invoice-rows tbody tr')).toHaveCount(1)
  await page.locator('.invoice-rows tbody').getByRole('button', { name: 'More', exact: true }).click()
  await page.getByRole('menuitem', { name: /generate PDF/i }).click()
  // While the retry runs the old failure is no longer news: not in the row,
  // not in the filter, not in its count.
  await expect(page.locator('.invoice-rows tbody tr')).toHaveCount(0)
  await expect(page.getByRole('button', { name: /^Issues/ })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Show all rows' })).toBeVisible()
  finish()
  await page.getByRole('button', { name: 'All 2', exact: true }).click()
  await expect(page.locator('.invoice-row-issues')).toHaveCount(0)
  // Released, the empty Issues tab is left out.
  await expect(page.getByRole('button', { name: /^Issues/ })).toHaveCount(0)
})

for (const leavePeriod of [false, true]) {
  test(`queued batch generation ${leavePeriod ? 'stops watching when the period changes' : 'keeps polling before invoice rows exist'}`, async ({ page }) => {
    const state: ApiState = { fakeTimers: true, periodRows: [{ ...row, invoice: null,
      generation_eligibility: { state: 'eligible', invoice_id: null, invoice_number: null },
    }] }
    await mockApi(page, state)
    let queued = false
    let polls = 0
    await page.route('**/api/v1/invoices/invoices/generate-all/', async route => {
      expect(route.request().postDataJSON()).toEqual({ zev_id: '42', ...period })
      queued = true
      await route.fulfill({ status: 202, json: { queued: true, participant_count: 1 } })
    })
    await page.route('**/api/v1/invoices/invoices/period-overview/**', async route => {
      if (queued) polls++
      await route.fallback()
    })
    await page.goto('/billing/invoices')
    const firstRefresh = page.waitForResponse(response => queued && response.url().includes('/invoices/invoices/period-overview/') && response.ok())
    await page.getByRole('button', { name: 'Generate 1 invoice', exact: true }).click()
    await firstRefresh
    const status = page.locator('main p.visually-hidden[role="status"]')
    // The row shows the work; only a screen reader hears the count.
    await expect(page.locator('.invoice-row-pending')).toHaveText('Creating invoice\u2026')
    await expect(status).toHaveText('Preparing 1 invoice or PDF\u2026')
    await expect(page.getByRole('button', { name: 'Generate 1 invoice', exact: true })).toBeDisabled()
    const accepted = polls
    if (leavePeriod) {
      state.invoicePeriod = ['2026-10-01', '2026-10-31']
      await page.getByRole('button', { name: 'Next period', exact: true }).click()
      await expect(page).toHaveURL(/period_start=2026-10-01&period_end=2026-10-31/)
      await expect(status).toHaveText('')
    } else {
      // Still polling while no invoice row exists.
      await page.clock.fastForward(2_500)
      await expect.poll(() => polls).toBeGreaterThan(accepted)
      state.periodRows = [row]
      await page.clock.fastForward(2_500)
      await expect(page.getByRole('link', { name: 'R-1', exact: true })).toBeVisible()
      await expect(status).toHaveText('')
    }
    const settled = polls
    // Jumping past several intervals fires any live poll: there is none left.
    await page.clock.fastForward(10_000)
    // Let anything those timers started reach the network before counting.
    await page.waitForLoadState('networkidle')
    expect(polls).toBe(settled)
  })
}

test('queued generation that never arrives says so at the deadline', async ({ page }) => {
  const state: ApiState = { fakeTimers: true, periodRows: [{ ...row, invoice: null,
    generation_eligibility: { state: 'eligible', invoice_id: null, invoice_number: null },
  }] }
  await mockApi(page, state)
  await page.route('**/api/v1/invoices/invoices/generate-all/', route =>
    route.fulfill({ status: 202, json: { queued: true, participant_count: 1 } }))
  await page.goto('/billing/invoices')
  const generate = page.getByRole('button', { name: 'Generate 1 invoice', exact: true })
  await generate.click()
  await expect(page.locator('.invoice-row-pending')).toHaveText('Creating invoice…')
  const notice = page.getByText('Processing has not finished yet.', { exact: false })
  await expect(notice).toHaveCount(0)
  // The worker never delivers: past the 90-second watch the page says so
  // instead of quietly showing the row as never requested.
  await page.clock.fastForward(91_000)
  await expect(notice).toBeVisible()
  await expect(page.locator('.invoice-row-pending')).toHaveCount(0)
  await expect(generate).toBeEnabled()
  // Changing period clears it: it belongs to the period that queued the work.
  state.invoicePeriod = ['2026-10-01', '2026-10-31']
  await page.getByRole('button', { name: 'Next period', exact: true }).click()
  await expect(page).toHaveURL(/period_start=2026-10-01&period_end=2026-10-31/)
  await expect(generate).toBeEnabled()
  await expect(notice).toHaveCount(0)
})
