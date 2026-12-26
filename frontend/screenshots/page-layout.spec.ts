import { expect, test } from '@playwright/test'
import { mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

test('long German headers and narrow tile containers fit at desktop and mobile widths', async ({ page }, testInfo) => {
  const errors = await mockApi(page)
  await page.goto('/zev-settings/general')
  await expect(page.getByRole('textbox', { name: 'Name', exact: true })).toBeVisible()
  await page.evaluate(async fixturePath => {
    const { mountPageLayout } = await import(/* @vite-ignore */ fixturePath)
    mountPageLayout()
  }, '/screenshots/fixtures/page-layout.tsx')
  const fixture = page.locator('#page-layout-fixture')
  // The page title is set like the documents' page heading: 700, 28px (24px on phones).
  for (const [width, titleSize] of [[1440, '28px'], [400, '24px']] as const) {
    await page.setViewportSize({ width, height: 900 })
    await expect(fixture.locator('.page-header-text')).toHaveCSS('min-width', '0px')
    await expect(fixture.locator('h1')).toHaveCSS('font-weight', '700')
    await expect(fixture.locator('h1')).toHaveCSS('font-size', titleSize)
    for (const selector of ['.page-header', '.page-header-actions', '.toolbar', '.toolbar-actions', '.stat-grid']) {
      const overflow = await fixture.locator(selector).evaluate(element => element.scrollWidth - element.clientWidth)
      expect(overflow, `${selector} overflow at ${width}px`).toBeLessThanOrEqual(1)
    }
    await fixture.screenshot({ path: testInfo.outputPath(`long-header-${width}.png`) })
  }
  expect(errors).toEqual([])
})
