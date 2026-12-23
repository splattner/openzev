import { expect, test } from '@playwright/test'
import { mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

const period = 'period_start=2026-10-01&period_end=2026-10-31'
const readings = [
  { timestamp: '2026-10-25T00:00:00Z', energy_kwh: 0, condition: '' },
  { timestamp: '2026-10-25T01:00:00Z', energy_kwh: 2, condition: '56' },
].map(row => ({ ...row, direction: 'in', resolution: '15min', import_source: 'sdatch' }))

const held = Array.from({ length: 51 }, (_, index) => ({
  id: `held-${index}`, metering_point: index === 50 ? 'mp42-2' : 'mp42', meter_id: index === 50 ? 'METER-B' : 'METER-A',
  timestamp: index === 50 ? '2026-10-25T01:00:00Z' : new Date(Date.parse('2026-10-25T00:00:00Z') + index * 900_000).toISOString(),
  direction: 'in', energy_kwh: '9.0000', resolution: '15min', condition: '21',
  business_reason: 'E88', import_source: 'sdatch', import_batch: 'batch-42',
  source_document_id: `DOCUMENT-${'x'.repeat(30)}`, source_delivery_id: `DELIVERY-${'x'.repeat(55)}`, source_creation: '2026-10-26T00:00:00Z',
  created_at: '2026-10-26T01:00:00Z', accepted_energy_kwh: index === 50 ? null : '0.0000',
}))

for (const width of [1440, 400]) {
  test(`reading quality, held pagination and import provenance at ${width}px`, async ({ page }, testInfo) => {
    const errors = await mockApi(page, { role: 'viewer', populated: true })
    await page.setViewportSize({ width, height: 900 })
    await page.route('**/metering/readings/raw-data/**', route => route.fulfill({ json:
      new URL(route.request().url()).searchParams.has('date') ? readings : [
        { date: '2026-10-25', in_kwh: 2, out_kwh: 0, readings_count: 2 },
      ],
    }))
    const heldQueries: URLSearchParams[] = []
    let resolved = false
    await page.route('**/metering/held-readings/**', route => {
      const params = new URL(route.request().url()).searchParams
      heldQueries.push(params)
      const size = params.has('import_batch') ? 25 : 50
      const current = Number(params.get('page') ?? 1)
      if (resolved) return route.fulfill({ json: { count: 0, page_size: size, next: null, previous: null, results: [] } })
      const rows = held.slice((current - 1) * size, current * size)
      return route.fulfill({ json: {
        count: held.length, page_size: size,
        next: current * size < held.length ? `?page=${current + 1}` : null,
        previous: current > 1 ? `?page=${current - 1}` : null,
        results: params.has('import_batch') ? rows : rows.map(row => ({ ...row, meter_id: 'METER-A', metering_point: 'mp42' })),
      } })
    })
    await page.goto(`/metering/chart?${period}&metering_point=mp42`)
    const raw = page.locator('.raw-metering')
    await raw.locator('.raw-metering-day-toggle').click()
    await raw.getByRole('button', { name: /02:00, 2.0000 kWh/ }).click()
    await expect(raw.getByRole('region', { name: 'Interval detail' })).toContainText('25.10.2026 02:00 GMT+02:00')
    await expect(raw.getByRole('region', { name: 'Interval detail' })).toContainText('25.10.2026 02:00 GMT+01:00')
    await expect.poll(() => heldQueries.length).toBe(1)
    await raw.getByRole('button', { name: 'Show held observations' }).click()
    const panel = raw.locator('.held-readings')
    await expect(panel).toContainText('0.0000 kWh')
    await expect(panel).toContainText('DOCUMENT')
    if (width === 400) {
      const scroll = panel.getByRole('region', { name: 'Held observations', exact: true })
      await scroll.focus()
      await page.keyboard.press('ArrowRight')
      await expect.poll(() => scroll.evaluate(element => element.scrollLeft)).toBeGreaterThan(0)
    }
    expect(heldQueries[0].get('metering_point')).toBe('mp42')
    expect(heldQueries[0].get('date_from')).toBe('2026-10-01')
    expect(heldQueries[0].get('date_to')).toBe('2026-10-31')
    await panel.getByRole('button', { name: 'Next page' }).click()
    await expect(panel).toContainText('METER-A')
    await expect(panel).toContainText('No accepted reading')
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`quality-${width}.png`), fullPage: true })

    await page.route('**/metering/import-logs/**', route => route.fulfill({ json: {
      count: 1, next: null, previous: null, results: [{
        id: 'log-42', batch_id: 'batch-42', zev: '42', zev_name: 'Review ZEV',
        filename: 'held.xml', source: 'sdatch', created_at: '2026-10-26T00:00:00Z',
        rows_total: 51, rows_imported: 0, rows_overwritten: 0, rows_skipped: 0,
        errors: [], warnings: [], result_status: 'held', result_counts: { held: 51 }, issues: [],
      }],
    } }))
    await page.goto(`/metering/imports?${period}`)
    await page.getByRole('button', { name: 'Open protocol', exact: true }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText('METER-A')
    await expect(dialog).toContainText('Remaining held observations')
    expect(heldQueries.at(-1)?.get('import_batch')).toBe('batch-42')
    expect(heldQueries.at(-1)?.has('metering_point')).toBe(false)
    const pageNumber = dialog.getByRole('textbox', { name: /Page number/ })
    const beforeJump = heldQueries.length
    await pageNumber.fill('3')
    await pageNumber.press('Tab')
    await expect(dialog.getByRole('button', { name: 'Go', exact: true })).toBeFocused()
    expect(heldQueries).toHaveLength(beforeJump)
    await page.keyboard.press('Enter')
    await expect(dialog).toContainText('METER-B')
    await expect(dialog).toContainText('51–51 of 51')
    await expect(pageNumber).toBeFocused()
    expect(heldQueries.slice(beforeJump).map(params => params.get('page'))).toEqual(['3'])
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`protocol-${width}.png`), fullPage: true })
    resolved = true
    await page.keyboard.press('Escape')
    await expect(dialog).toHaveCount(0)
    await page.getByRole('button', { name: 'Open protocol', exact: true }).click()
    await expect(dialog).toContainText('No held observations from this import remain.')
    await expect(dialog).toContainText('51') // Historical accounting survives resolution.
    const emptyHeld = page.waitForResponse('**/metering/held-readings/**')
    await page.goto(`/metering/chart?${period}&metering_point=mp42`)
    await (await emptyHeld).finished()
    await expect(raw.locator('tr.raw-metering-day')).toBeVisible()
    await expect(raw.locator('.held-readings')).toHaveCount(0)
    await page.screenshot({ path: testInfo.outputPath(`no-held-${width}.png`), fullPage: true })
    expect(errors).toEqual([])
  })
}

test('a held-only period remains inspectable without an accepted day', async ({ page }) => {
  const errors = await mockApi(page, { role: 'manager', populated: true })
  await page.route('**/metering/held-readings/**', route => route.fulfill({ json: {
    count: 1, page_size: 50, next: null, previous: null, results: [{ ...held[50], meter_id: 'METER-A' }],
  } }))
  await page.goto(`/metering/chart?${period}&metering_point=mp42`)
  await expect(page.locator('.raw-metering')).toContainText('No raw metering readings')
  await page.getByRole('button', { name: 'Show held observations' }).click()
  await expect(page.locator('.held-readings')).toContainText('No accepted reading')
  expect(errors).toEqual([])
})

/** A day of quarter-hours in both directions, with totals large enough to need their room. */
const twoDirectionDay = (date: string) => Array.from({ length: 96 }, (_, index) => {
  const timestamp = new Date(Date.parse(`${date}T00:00:00+02:00`) + index * 900_000).toISOString()
  return [
    { timestamp, direction: 'in', energy_kwh: 12.8601, resolution: '15min', import_source: 'sdatch', condition: '' },
    { timestamp, direction: 'out', energy_kwh: 24.4341, resolution: '15min', import_source: 'sdatch', condition: '' },
  ]
}).flat()

// 360 and 500 sit either side of the phone breakpoint; at 900 the sidebar leaves a narrow sheet.
// 353px is the first width above the 22rem compact table layout.
for (const width of [320, 353, 360, 500, 600, 900, 1440]) {
  test(`opening two-direction days does not widen the sheet at ${width}px`, async ({ page }, testInfo) => {
    const errors = await mockApi(page, { role: 'viewer', populated: true })
    await page.setViewportSize({ width, height: 900 })
    await page.route('**/metering/readings/chart-data/**', route => route.fulfill({ json: [
      { bucket: '2026-10-24', in_kwh: 1234.5678, out_kwh: 2345.6789 },
    ] }))
    await page.route('**/metering/readings/raw-data/**', route => {
      const date = new URL(route.request().url()).searchParams.get('date')
      return route.fulfill({ json: date ? twoDirectionDay(date) : [
        { date: '2026-10-24', in_kwh: 1234.5678, out_kwh: 2345.6789, readings_count: 192 },
        { date: '2026-10-25', in_kwh: 1234.5678, out_kwh: 2345.6789, readings_count: 200 },
      ] })
    })
    await page.route('**/metering/held-readings/**', route => route.fulfill({ json: { count: 0, page_size: 50, next: null, previous: null, results: [] } }))
    await page.goto(`/metering/chart?${period}&metering_point=mp42`)
    const raw = page.locator('.raw-metering')
    const toggles = raw.locator('.raw-metering-day-toggle')
    await expect(toggles).toHaveCount(2)
    for (const toggle of await toggles.all()) await toggle.click()
    await expect(raw.locator('.raw-metering-direction')).toHaveCount(2)
    await expect(raw.locator('.raw-metering-day > td:last-child')).toHaveText(['192', '200'])
    await page.evaluate(() => document.fonts.ready)
    const layout = await page.evaluate(() => {
      const card = document.querySelector<HTMLElement>('.raw-metering')!
      const cardBox = card.getBoundingClientRect()
      const inside = (element: Element, box: DOMRect) => {
        const own = element.getBoundingClientRect()
        return own.left >= box.left - 1 && own.right <= box.right + 1
      }
      const ids = Array.from(card.querySelectorAll('[id]'), element => element.id)
      return {
        page: document.documentElement.scrollWidth <= innerWidth,
        card: card.scrollWidth <= card.clientWidth,
        rows: Array.from(card.querySelectorAll('.raw-metering-day > td'))
          .every(cell => cell.scrollWidth <= cell.clientWidth && inside(cell, cardBox)),
        cells: Array.from(card.querySelectorAll('.raw-metering-day-toggle, .raw-metering-value'))
          .every(element => inside(element, element.closest('td')!.getBoundingClientRect())),
        controls: Array.from(card.querySelectorAll('.raw-metering-direction button'))
          .every(element => inside(element, cardBox)),
        uniqueIds: new Set(ids).size === ids.length,
      }
    })
    expect(layout).toEqual({ page: true, card: true, rows: true, cells: true, controls: true, uniqueIds: true })
    await page.screenshot({ path: testInfo.outputPath(`two-direction-${width}.png`), fullPage: true })
    expect(errors).toEqual([])
  })
}
