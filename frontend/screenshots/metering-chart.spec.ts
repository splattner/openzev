import { expect, test, type Page } from '@playwright/test'
import { mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH', hasTouch: true })

test('unusual totals keep desktop row height and show their labels on phones', async ({ page }) => {
  const errors = await mockApi(page, { role: 'viewer', populated: true, language: 'de' })
  const days = Array.from({ length: 14 }, (_, i) => ({
    date: new Date(Date.UTC(2026, 9, i + 1)).toISOString().slice(0, 10),
    in_kwh: i ? 1234.5678 : 8123.4567, out_kwh: i ? 2345.6789 : 1023.4567, readings_count: 192,
  }))
  await page.route('**/metering/readings/chart-data/**', route => route.fulfill({
    json: days.map(day => ({ ...day, bucket: day.date })),
  }))
  await page.route('**/metering/readings/raw-data/**', route => route.fulfill({ json: days }))
  await page.route('**/metering/held-readings/**', route => route.fulfill({ json: { count: 0, page_size: 50, results: [] } }))
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/metering/chart?period_start=2026-10-01&period_end=2026-10-31&metering_point=mp42')
  const raw = page.locator('.raw-metering')
  const rows = raw.locator('.raw-metering-day')
  const flagged = rows.first()
  const totals = raw.locator('.raw-metering-value')
  await expect(totals).toHaveCount(28)
  const jump = raw.getByRole('button', { name: /Hoher Bezug · Tiefe Rücklieferung/ })
  await expect(jump).toBeVisible()
  await page.evaluate(async () => { await document.fonts.ready })
  await expect(flagged.getByRole('cell', { name: / Hoch$/ })).toBeVisible()
  await expect(flagged.getByRole('cell', { name: / Tief$/ })).toBeVisible()
  const [unusual, ordinary] = await rows.evaluateAll(rows => rows.slice(0, 2).map(row => row.getBoundingClientRect().height))
  expect(unusual).toBe(ordinary)
  for (const width of [320, 360, 400]) {
    await page.setViewportSize({ width, height: 900 })
    const labels = flagged.locator('.raw-metering-outlier')
    await expect(labels).toHaveText(['Hoch', 'Tief'])
    expect(await labels.evaluateAll(nodes => nodes.every(node => node.getBoundingClientRect().height > 1))).toBe(true)
    expect(await jump.evaluate(button => button.getBoundingClientRect().right)).toBeLessThanOrEqual(width)
    const split = await totals.evaluateAll(values => values.some(value => {
      const range = document.createRange()
      range.selectNodeContents(value)
      return range.getClientRects().length > 1
    }))
    expect(split, `split daily total at ${width}px`).toBe(false)
  }
  expect(errors).toEqual([])
})

test('daily consumption and community production stay legible as a quarterly chart narrows', async ({ page }) => {
  const errors = await mockApi(page, { role: 'viewer', populated: true, interval: 'quarterly' })
  const days = Array.from({ length: 73 }, (_, i) => ({
    bucket: new Date(Date.UTC(2026, 9, i + 1)).toISOString(), in_kwh: 30 + i % 7, out_kwh: 50 + i % 5,
  }))
  await page.route('**/metering/readings/chart-data/**', route => route.fulfill({ json: days }))
  await page.setViewportSize({ width: 1000, height: 900 })
  await page.goto('/metering/chart?period_start=2026-10-01&period_end=2026-12-31')
  const bars = page.locator('.recharts-bar-rectangle path')
  await expect(bars).toHaveCount(days.length * 2)
  await expect.poll(() => bars.evaluateAll(paths => paths.every(path => path.getBoundingClientRect().width >= 2))).toBe(true)

  await page.setViewportSize({ width: 400, height: 900 })
  await expect(page.locator('.recharts-line-curve')).toHaveCount(2)
  await expect(bars).toHaveCount(0)
  await expect(page.getByText('Total Production (OUT)', { exact: true })).toBeVisible()
  await expect(page.locator('.recharts-legend-item-text')).toHaveText(['Consumption (IN)', 'Production (OUT)'])
  await expect(page.locator('select:has(option[value="day"])')).toHaveValue('day')

  await page.setViewportSize({ width: 320, height: 900 })
  await page.locator('.metering-zoom-target').hover({ position: { x: 140, y: 140 } })
  const tooltip = page.locator('.recharts-tooltip-wrapper')
  await expect(tooltip).toBeVisible()
  await expect(tooltip.locator('strong')).toHaveCount(2)
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  expect(errors).toEqual([])
})

const hours = (count: number, first = '2025-12-31T23:00Z') => Array.from({ length: count }, (_, i) => ({
  bucket: new Date(Date.parse(first) + i * 3600000).toISOString(), in_kwh: i % 17 + 1, out_kwh: i % 7 + 1,
}))

async function hourlyChart(page: Page, data: ReturnType<typeof hours>) {
  const errors = await mockApi(page, { role: 'viewer', populated: true })
  let requests = 0
  await page.route('**/metering/readings/chart-data/**', route => {
    requests++
    return route.fulfill({ json: new URL(route.request().url()).searchParams.get('bucket') === 'hour' ? data : [] })
  })
  await page.setViewportSize({ width: 400, height: 900 })
  await page.goto('/metering/chart?period_start=2026-01-01&period_end=2026-12-31')
  await page.locator('select:has(option[value="hour"])').selectOption('hour')
  const plot = page.locator('.metering-zoom-target')
  await plot.evaluate(element => element.scrollIntoView({ block: 'center' }))
  return { plot, errors, requests: () => requests }
}

async function drag(page: Page, from: number, to: number) {
  const plot = page.locator('.metering-zoom-target')
  await plot.scrollIntoViewIfNeeded()
  const box = (await plot.boundingBox())!
  const y = box.y + box.height / 2
  await page.mouse.move(box.x + box.width * from, y)
  await page.mouse.down()
  await page.mouse.move(box.x + box.width * to, y, { steps: 5 })
  const preview = page.locator('.metering-zoom-label')
  await expect(preview).toBeVisible()
  await expect(page.locator('.recharts-tooltip-wrapper')).toBeHidden()
  return preview
}

test('a full year of hourly readings supports touch, local zoom and focus recovery', async ({ page }) => {
  const { plot, errors, requests } = await hourlyChart(page, hours(8760))
  const url = page.url()
  const calls = requests()
  const stats = page.locator('.metering-stats')
  const summary = await stats.innerText()
  expect(summary).toContain('8760')
  await expect(page.locator('.recharts-line-curve')).toHaveCount(2)
  await plot.tap()
  const tooltip = page.locator('.recharts-tooltip-wrapper')
  await expect(tooltip).toContainText('GMT+02:00')
  await expect(tooltip.locator('strong')).toHaveCount(2)

  const preview = await drag(page, 0.45, 0.55)
  const label = await preview.innerText()
  await page.mouse.up()
  await expect(page.locator('.metering-zoom-range')).toHaveText(label)
  await drag(page, 0.52, 0.48)
  await page.mouse.up()
  await expect(page.locator('.recharts-bar-rectangle path').first()).toBeVisible()
  await plot.tap()
  await expect(tooltip).toContainText('GMT+02:00')
  const zoomIn = page.getByRole('button', { name: 'Zoom in', exact: true })
  await page.getByRole('button', { name: 'Show all', exact: true }).click()
  await expect(zoomIn).toBeFocused()
  await zoomIn.click()
  await page.getByRole('button', { name: 'Zoom out', exact: true }).click()
  await expect(zoomIn).toBeFocused()
  expect(await stats.innerText()).toBe(summary)
  expect(requests()).toBe(calls)
  expect(page.url()).toBe(url)
  expect(errors).toEqual([])
})

test('missing hours break the curves and cancelling a drag restores the tooltip', async ({ page }) => {
  const data = hours(160)
  data.splice(60, 38)
  const { plot, errors } = await hourlyChart(page, data)
  await expect(page.locator('.metering-gap-note')).toBeVisible()
  await expect(page.locator('.recharts-line-curve').first()).toHaveAttribute('d', /^M[^M]+M[^M]+$/)
  for (const action of ['Escape', 'lostpointercapture']) {
    const preview = await drag(page, 0.2, 0.8)
    if (action === 'Escape') await page.keyboard.press(action)
    else {
      await plot.evaluate(element => element.releasePointerCapture(1))
      await plot.hover()
    }
    await expect(preview, action).toBeHidden()
    await page.mouse.up()
    await expect(page.locator('.metering-zoom-range')).toHaveText('Drag to zoom.')
    await plot.hover()
    await expect(page.locator('.recharts-tooltip-wrapper')).toBeVisible()
  }
  expect(errors).toEqual([])
})

test('touch cancellation restores the tooltip and a vertical swipe scrolls the page', async ({ page }) => {
  const { plot, errors } = await hourlyChart(page, hours(120))
  const session = await page.context().newCDPSession(page)
  const box = (await plot.boundingBox())!
  const x = box.x + box.width / 2
  const y = box.y + box.height / 2
  await session.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: x - 60, y }] })
  await session.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: x + 60, y }] })
  await expect(page.locator('.metering-zoom-label')).toBeVisible()
  await session.send('Input.dispatchTouchEvent', { type: 'touchCancel', touchPoints: [] })
  await expect(page.locator('.metering-zoom-label')).toBeHidden()
  await plot.tap()
  await expect(page.locator('.recharts-tooltip-wrapper')).toBeVisible()
  const before = await page.evaluate(() => scrollY)
  await session.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] })
  for (const dy of [30, 60, 90]) {
    await session.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x, y: y + dy }] })
  }
  await session.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
  await expect.poll(() => page.evaluate(() => scrollY)).toBeLessThan(before)
  await expect(page.locator('.metering-zoom-range')).toHaveText('Drag to zoom.')
  expect(errors).toEqual([])
})

test('the picker and reverse drag select the same three readings across the repeated hour', async ({ page }) => {
  const { plot, errors } = await hourlyChart(page, hours(8, '2026-10-24T23:00Z'))
  const range = page.locator('.metering-zoom-range')
  await drag(page, 0.44, 0.18)
  await page.mouse.up()
  await expect(page.locator('.recharts-tooltip-wrapper')).toBeHidden()
  const label = await range.innerText()
  expect(label).toContain('02:00 GMT+02:00')
  await page.getByRole('button', { name: 'Show all', exact: true }).click()
  await page.getByRole('button', { name: 'Select range' }).click()
  await page.getByRole('button', { name: 'Move Start later' }).click()
  for (let i = 0; i < 4; i++) await page.getByRole('button', { name: 'Move End earlier' }).click()
  await page.getByRole('button', { name: 'Apply range' }).click()
  await expect(range).toHaveText(label)
  await expect(page.locator('.recharts-bar-rectangle path')).toHaveCount(6)
  const tooltip = page.locator('.recharts-tooltip-wrapper')
  await plot.hover({ position: { x: 30, y: 90 } })
  await expect(tooltip).toContainText('02:00 GMT+02:00')
  await plot.hover()
  await expect(tooltip).toContainText('02:00 GMT+01:00')
  expect(errors).toEqual([])
})
