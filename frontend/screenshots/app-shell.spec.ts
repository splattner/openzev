import { expect, test, type Page } from '@playwright/test'
import sharp from 'sharp'
import { navigateTo } from './helpers'

test.use({ locale: 'en-CH', launchOptions: { ignoreDefaultArgs: ['--hide-scrollbars'] } })

const phone = { width: 400, height: 850 }

test('keyboard selection reveals the clipped tab without moving the page', async ({ page }) => {
  await page.setViewportSize(phone)
  await navigateTo(page, '/admin/system-settings')
  const strip = page.getByRole('tablist')
  const last = strip.getByRole('tab').last()
  await expect(last).not.toBeInViewport()
  await strip.getByRole('tab').first().focus()
  const top = await page.evaluate(() => scrollY)
  await page.keyboard.press('ArrowLeft')
  await expect(last).toBeFocused()
  await expect(last).toHaveAttribute('aria-selected', 'true')
  await expect(last).toBeInViewport({ ratio: 0.99 })
  expect(await strip.evaluate(el => el.scrollLeft)).toBeGreaterThan(0)
  expect(await page.evaluate(() => scrollY)).toBe(top)

  await page.setViewportSize({ width: 1440, height: 900 })
  await expect.poll(() => strip.evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0)
  await expect(last).toBeFocused()
})

test('both template lists fill their rows and wrap on phones', async ({ page }) => {
  await navigateTo(page, '/admin/templates/email')
  const rows = page.locator('.template-tabs-row')
  await expect(rows).toHaveCount(2)
  for (const width of [1440, 400]) {
    await page.setViewportSize({ width, height: 850 })
    for (const row of await rows.all()) {
      const strip = row.getByRole('tablist')
      const right = await row.evaluate(el => el.getBoundingClientRect().right)
      expect(await strip.evaluate(el => el.getBoundingClientRect().right)).toBeCloseTo(right, 0)
      expect(await strip.evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0)
      if (width === 400) {
        expect(await strip.evaluate(el => el.clientHeight > el.firstElementChild!.clientHeight * 2)).toBe(true)
      }
    }
  }
})

// A fixed scrim can leave the reserved scrollbar gutter undimmed.
async function expectDimmedGutter(page: Page) {
  const edge = await page.locator('.content').evaluate(el => Math.round(el.getBoundingClientRect().right))
  const { data, info } = await sharp(await page.screenshot()).removeAlpha().raw().toBuffer({ resolveWithObject: true })
  const pixel = (x: number) => {
    const start = (info.width * 100 + x) * info.channels
    return data.subarray(start, start + info.channels)
  }
  expect(pixel(info.width - 1)).toEqual(pixel(edge - 2))
}

test('platform bell moves to the mobile bar and backdrops cover the gutter', async ({ page }) => {
  await navigateTo(page, '/admin/system-settings?tab=vat')
  const bell = page.locator('.notification-bell-trigger')
  await expect(bell).toHaveCount(1)
  await expect(page.locator('.page-header-scope').locator(bell)).toBeVisible()
  await page.getByRole('button', { name: 'Add VAT rate' }).click()
  await expect(page.locator('.dialog-scrim')).toBeVisible()
  await expectDimmedGutter(page)
  await page.keyboard.press('Escape')
  await expect(page.locator('.dialog-scrim')).toHaveCount(0)
  await page.setViewportSize(phone)
  await expect(page.getByRole('banner').locator(bell)).toBeVisible()
  await expect(bell).toHaveCount(1)
  await page.locator('.mobile-menu-button').click()
  await expect(page.locator('.sidebar-overlay')).toBeVisible()
  await expectDimmedGutter(page)
})
