import { expect, test } from '@playwright/test'
import { mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] } })

for (const language of ['de', 'en', 'fr', 'it']) {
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
    expect(errors).toEqual([])
  })
}
