import { expect, test } from '@playwright/test'
import { mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] } })

test('balance charts fit their available panel width', async ({ page }, testInfo) => {
  const errors = await mockApi(page, { populated: true })
  const day = { produced_kwh: 12000, consumed_kwh: 8000, imported_kwh: 2000, exported_kwh: 6000 }
  const totals = { produced_kwh: 372000, consumed_kwh: 248000, imported_kwh: 62000, exported_kwh: 186000 }
  await page.route('**/dashboard-summary/**', route => route.fulfill({ json: {
    summary_kind: 'zev', bucket: 'day', totals, zev_totals: totals,
    timeline: Array.from({ length: 31 }, (_, i) => ({
      ...day, bucket: `2026-10-${String(i + 1).padStart(2, '0')}`,
    })),
    participant_stats: [{
      participant_id: 'p42', participant_name: 'Solar House', has_behind_meter_generation: false,
      total_consumed_kwh: totals.consumed_kwh, total_produced_kwh: totals.produced_kwh,
      from_zev_kwh: totals.consumed_kwh - totals.imported_kwh, from_grid_kwh: totals.imported_kwh,
    }],
  } }))
  await page.goto('/dashboard')
  const grid = page.locator('.balance-chart-grid')
  await expect(grid).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
  const expectedTicks = {
    inside: true, separated: true, ends: ['01.10.2026', '31.10.2026'], percent: true, kwh: true,
  }
  for (const width of [1440, 1000, 400]) {
    await page.setViewportSize({ width, height: 900 })
    await expect.poll(() => grid.evaluate(el => {
      const style = getComputedStyle(el)
      const rem = Number.parseFloat(getComputedStyle(document.documentElement).fontSize)
      // Two 24rem columns from .balance-chart-grid, plus the gap.
      const expected = el.clientWidth >= 48 * rem + Number.parseFloat(style.columnGap) ? 2 : 1
      return style.gridTemplateColumns.split(' ').length === expected
    })).toBe(true)
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await expect(page.locator('.energy-flow-svg')).toBeVisible()
    await expect(page.locator('.consumption-bar')).toBeVisible()
    await grid.scrollIntoViewIfNeeded()
    await expect.poll(() => grid.locator('.recharts-wrapper > svg').evaluateAll(charts => charts.map(chart => {
      const bounds = chart.getBoundingClientRect()
      const ticks = [...chart.querySelectorAll('.recharts-cartesian-axis-tick-value')]
      const dates = ticks.filter(tick => tick.textContent?.endsWith('.10.2026'))
      return {
        inside: ticks.every(tick => {
          const box = tick.getBoundingClientRect()
          return box.left >= bounds.left - 1 && box.right <= bounds.right + 1
            && box.top >= bounds.top - 1 && box.bottom <= bounds.bottom + 1
        }),
        separated: dates.slice(1).every((tick, i) =>
          tick.getBoundingClientRect().left > dates[i].getBoundingClientRect().right),
        ends: [dates[0]?.textContent, dates.at(-1)?.textContent],
        percent: ticks.some(tick => tick.textContent === '100\u00a0%'),
        kwh: ticks.some(tick => tick.textContent?.endsWith('kWh')),
      }
    }))).toEqual([expectedTicks, expectedTicks])
    await page.screenshot({ path: testInfo.outputPath(`balance-${width}.png`), fullPage: true })
  }
  await page.setViewportSize({ width: 1440, height: 900 })
  const threshold = await grid.evaluate(el =>
    48 * Number.parseFloat(getComputedStyle(document.documentElement).fontSize)
    + Number.parseFloat(getComputedStyle(el).columnGap))
  for (const delta of [-1, 1]) {
    await grid.evaluate((el, width) => { (el as HTMLElement).style.width = `${width}px` }, threshold + delta)
    await expect.poll(() => grid.evaluate(el => getComputedStyle(el).gridTemplateColumns.split(' ').length))
      .toBe(delta < 0 ? 1 : 2)
  }
  expect(errors).toEqual([])
})
