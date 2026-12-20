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

test('desktop sidebar keeps the mark fixed and translated labels wrapped during motion', async ({ page }) => {
  await page.setViewportSize({ width: 769, height: 620 })
  await page.addInitScript(() => {
    localStorage.setItem('openzev.sidebarCollapsed', 'true')
    localStorage.setItem('openzev.language', 'en')
  })
  await navigateTo(page, '/')
  const toggle = page.locator('.sidebar-collapse-button')
  const settings = page.locator('nav a[href="/admin/system-settings"]')
  await expect(settings).toHaveAccessibleName('Platform: Settings')

  // Exercise both a single line and a translation longer than the expanded column.
  await page.locator('.nav-label').nth(1).evaluate(el => { el.textContent = 'Mon système énergétique' })
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await toggle.focus()
  for (const opening of [true, false]) {
    const frames = await toggle.evaluate(async element => {
      const button = element as HTMLButtonElement
      const shell = button.closest('.shell')!
      const mark = shell.querySelector('.sidebar-brand-mark')!
      const wordmark = shell.querySelector('.sidebar-brand-wordmark')!
      const labels = shell.querySelectorAll('.nav-label')
      const measure = () => {
        const { x, y } = mark.getBoundingClientRect()
        return {
          x, y,
          wordmark: wordmark.getBoundingClientRect().width,
          sidebar: shell.querySelector('.sidebar')!.getBoundingClientRect().width,
          width: labels[1].getBoundingClientRect().width,
          single: labels[0].parentElement!.getBoundingClientRect().height,
          wrapped: labels[1].parentElement!.getBoundingClientRect().height,
        }
      }
      const start = measure()
      button.click()
      await Promise.resolve()
      // Seek the transitions so even a slow runner checks the first narrow frames.
      const transitions = shell.getAnimations({ subtree: true }).filter(a => a instanceof CSSTransition)
      const samples = [0, 0.1, 0.5, 0.9, 1].map(progress => {
        for (const animation of transitions) {
          animation.pause()
          animation.currentTime = progress * animation.effect!.getComputedTiming().endTime
        }
        return measure()
      })
      transitions.forEach(animation => animation.finish())
      return [start, ...samples]
    })
    const expanded = opening ? frames.at(-1)! : frames[0]
    expect(new Set(frames.map(frame => frame.sidebar)).size).toBeGreaterThan(2)
    expect(expanded.wrapped).toBeGreaterThan(expanded.single)
    for (const frame of frames) {
      expect(frame).toMatchObject({
        x: expanded.x, y: expanded.y, wordmark: expanded.wordmark,
        width: expanded.width, single: expanded.single,
      })
      expect(frame.wrapped).toBeLessThanOrEqual(expanded.wrapped)
    }
    await expect(toggle).toBeFocused()
    await expect(settings).toHaveAccessibleName('Platform: Settings')
  }

  await page.emulateMedia({ reducedMotion: 'reduce' })
  await toggle.press('Enter')
  await expect(page.locator('.shell-collapsed')).toHaveCount(0)
  expect(await page.locator('.shell').evaluate(el => el.getAnimations().length)).toBe(0)
})
