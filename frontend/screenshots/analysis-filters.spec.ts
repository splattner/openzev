import { expect, test } from '@playwright/test'
import { mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] } })

test.describe('Outside Swiss time', () => {
  test.use({ timezoneId: 'America/Los_Angeles' })

  test('completed February stays distinct from 28 days on a phone in another time zone', async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 400, height: 880 })
    const errors = await mockApi(page, { role: 'participant', interval: 'monthly' })
    await page.clock.setFixedTime(new Date('2026-02-28T23:15:00Z'))
    await page.route('**/analytics/series/**', route => {
      const params = new URL(route.request().url()).searchParams
      const results = Array.from({ length: 24 }, (_, hour) => ({
        direction: 'in', bucket_start: params.get('from') + 'T' + String(hour).padStart(2, '0') + ':00:00+01:00',
        participant_id: 'p42', total_kwh: hour, grid_kwh: hour, local_kwh: 0, hourly_load_coverage: 'complete',
      }))
      return route.fulfill({ json: { meta: { zev: '42', scope: 'participant', group_by: 'participant' }, results } })
    })
    await page.goto('/dashboard?tab=analysis')
    const trigger = page.locator('.period-selector-trigger')
    await expect(trigger).toContainText('Last 28 days')
    await expect(page.locator('.analysis-summary')).toContainText('04.01.2026')
    await trigger.click()
    await page.getByRole('button', { name: 'Previous billing period', exact: true }).click()
    await expect(trigger).toContainText('Previous billing period')
    await expect(page.locator('.analysis-periods')).toContainText('01.01.2026 – 31.01.2026')
    await expect(page.locator('.analysis-periods')).toContainText('276 kWh/day')
    await expect(page.getByRole('grid')).toBeVisible()
    await expect(page.getByRole('radio', { name: 'Change', exact: true })).toHaveCount(0)
    await page.reload()
    await expect(trigger).toContainText('Previous billing period')
    await trigger.click()
    await expect(page.locator('.period-selector-preset.active')).toHaveText('Previous billing period')
    await page.getByRole('button', { name: 'Last month', exact: true }).click()
    await expect(trigger).toContainText('Last month')
    const chart = page.locator('.analysis-duration')
    await expect(chart.locator('.recharts-line-curve')).toBeVisible()
    const plot = chart.getByRole('application', { name: 'Hourly load duration' })
    await plot.focus()
    const tooltip = chart.locator('.recharts-tooltip-wrapper')
    await expect(tooltip).toContainText('1 h · 01.02.2026 23:00')
    await plot.press('ArrowRight')
    await expect(tooltip).toContainText('2 h · 01.02.2026 22:00')
    await expect(tooltip).toContainText('22 kW')
    await chart.locator('summary').press('Enter')
    await expect(chart.getByRole('row')).toHaveCount(25)
    await expect(chart.getByRole('row').nth(1)).toContainText('01.02.2026 23:00')
    await expect(chart.getByRole('row').last().getByRole('cell').last()).toHaveText('0')
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await chart.screenshot({ path: testInfo.outputPath('load-duration-phone.png') })
    await trigger.click()
    await page.getByRole('button', { name: 'Last 28 days', exact: true }).click()
    await expect(page.locator('.analysis-summary')).toContainText('04.01.2026')
    await page.locator('.period-selector-step').first().click()
    await expect(trigger).toContainText('04.01.2026 – 31.01.2026')
    expect(errors).toEqual([])
  })
})

for (const [language, billing] of Object.entries({
  de: 'Letzte Abrechnungsperiode', en: 'Previous billing period',
  fr: 'Période de facturation précédente', it: 'Periodo di fatturazione precedente',
})) {
  test(`Analysis keeps the November comparison choices together (${language})`, async ({ page }, testInfo) => {
    const errors = await mockApi(page, { language, interval: 'quarterly' })
    await page.route('**/dashboard-summary/**', route => route.fulfill({ json: {
      summary_kind: 'zev', timeline: [], zev_totals: { produced_kwh: 0, exported_kwh: 0 },
      participant_stats: ['Anna', 'Ben', 'Clara'].map(name => ({ participant_id: name, participant_name: name })),
    } }))
    await page.route('**/analytics/series/**', route => route.fulfill({ json: {
      meta: { zev: '42', scope: 'zev', group_by: 'zev' }, results: [],
    } }))
    await page.goto('/dashboard?tab=analysis&period_start=2026-11-01&period_end=2026-11-30')
    const bar = page.locator('.filter-bar')
    await expect(bar.getByRole('combobox')).toBeVisible()
    await expect(bar.getByRole('radio')).toHaveCount(3)
    await expect(bar.getByRole('radio').nth(1)).toBeChecked()
    if (language === 'en') {
      await expect(bar.locator('.choice-filter label')).toHaveText(['Previous 30 days', '5 weeks earlier', '52 weeks earlier'])
    }
    await page.evaluate(() => document.fonts.ready)

    for (const width of [1440, 1280, 1024, 400, 320]) {
      await page.setViewportSize({ width, height: 900 })
      const period = await bar.locator('.period-selector').boundingBox()
      const participant = await bar.getByRole('combobox').boundingBox()
      const choices = await bar.locator('.choice-filter label').evaluateAll(labels =>
        labels.map(label => label.getBoundingClientRect().top))
      expect(new Set(choices).size).toBe(1)
      const besidePeriod = participant!.y < period!.y + period!.height
      if (width === 1440) expect(besidePeriod).toBe(true)
      if (besidePeriod) expect(Math.abs(choices[0] - participant!.y)).toBeLessThan(8)
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
      await bar.screenshot({ path: testInfo.outputPath(`filters-${width}.png`) })
    }
    await bar.locator('.period-selector-trigger').click()
    await page.getByRole('button', { name: billing, exact: true }).click()
    await expect(page).toHaveURL(/analysis_period=billing/)
    await expect(bar.getByRole('radio').first()).toBeChecked()
    const trigger = bar.locator('.period-selector-trigger')
    await expect.poll(() => trigger.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
    await page.setViewportSize({ width: 1440, height: 900 })
    const period = await bar.locator('.period-selector').boundingBox()
    const participant = await bar.getByRole('combobox').boundingBox()
    expect(participant!.y).toBeLessThan(period!.y + period!.height)
    expect(errors).toEqual([])
  })
}
