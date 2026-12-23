import { expect, test, type Page } from '@playwright/test'
import { apiErrors, mockApi } from './page-anatomy-fixtures'

test.use({
  storageState: { cookies: [], origins: [] },
  locale: 'fr-CH',
  viewport: { width: 400, height: 760 },
  launchOptions: { ignoreDefaultArgs: ['--hide-scrollbars'] },
})

test.beforeEach(async ({ page }) => {
  await mockApi(page, {
    role: 'admin', populated: true, language: 'fr',
    // The community switcher places the period trigger lower on the page.
    zevs: [{ id: '42', name: 'Review ZEV' }, { id: '43', name: 'Second ZEV' }],
  })
})
test.afterEach(({ page }) => expect(apiErrors.get(page)).toEqual([]))

async function openPicker(page: Page, path: string, input: 'pointer' | 'keyboard') {
  await page.goto(path)
  const trigger = page.locator('.period-selector-trigger')
  await expect(trigger).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
  if (input === 'pointer') await trigger.click()
  else await trigger.press('Enter')
  const picker = page.locator('.period-selector-dropdown')
  await expect(picker).toBeInViewport({ ratio: 1 })
  const day = (name: string) => picker.getByRole('button', { name, exact: true })
  return { trigger, picker, day }
}

for (const path of ['/dashboard', '/metering/chart', '/metering/quality']) {
  test(`the mobile picker accepts keyboard navigation after a click on ${path}`, async ({ page }) => {
    const { day } = await openPicker(page, path, 'pointer')
    await expect(day('1 octobre 2026')).toBeFocused()
    await page.keyboard.press('ArrowDown')
    await expect(day('8 octobre 2026')).toBeFocused()
    await expect(day('8 octobre 2026')).toBeInViewport({ ratio: 1 })
    expect(await page.evaluate(() => scrollY)).toBe(0)
  })
}

test('keyboard and wheel input scroll only the picker, even at its boundary', async ({ page }) => {
  const { trigger, picker, day } = await openPicker(page, '/dashboard', 'keyboard')
  await expect(day('1 octobre 2026')).toBeFocused()
  await expect(day('1 octobre 2026')).toBeInViewport({ ratio: 1 })
  for (let week = 0; week < 4; week++) await page.keyboard.press('ArrowDown')
  const lastWeek = day('29 octobre 2026')
  await expect(lastWeek).toBeFocused()
  await expect(lastWeek).toBeInViewport({ ratio: 1 })
  await page.keyboard.press('Tab')
  const preset = picker.locator('.period-selector-preset').first()
  await expect(preset).toBeFocused()
  await expect(preset).toBeInViewport({ ratio: 1 })
  await expect(lastWeek).not.toBeInViewport()

  const bottom = await picker.evaluate(el => el.scrollHeight - el.clientHeight)
  expect(await picker.evaluate(el => el.scrollTop)).toBeLessThan(bottom)
  expect(await page.evaluate(() => document.documentElement.scrollHeight - innerHeight)).toBeGreaterThan(0)
  expect(await page.evaluate(() => scrollY)).toBe(0)
  await picker.hover()
  await page.mouse.wheel(0, 600)
  await expect.poll(() => picker.evaluate(el => el.scrollTop)).toBe(bottom)
  await expect(lastWeek).toBeInViewport({ ratio: 1 })
  expect(await page.evaluate(() => scrollY)).toBe(0)
  await page.mouse.wheel(0, 600)
  // wheel() returns before Chromium paints any scroll passed to the page.
  await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))))
  expect(await page.evaluate(() => scrollY)).toBe(0)
  await page.keyboard.press('Escape')
  await expect(picker).toBeHidden()
  await expect(trigger).toBeFocused()
  expect(await page.evaluate(() => scrollY)).toBe(0)
})

test('the open picker keeps focus visible and uses the available space on rotation', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  const { picker, day } = await openPicker(page, '/dashboard', 'keyboard')
  const first = day('1 octobre 2026')
  await expect(first).toBeFocused()
  expect(await picker.evaluate(el => el.scrollHeight - el.clientHeight)).toBe(0)
  for (const [width, height] of [[400, 760], [760, 400], [400, 760]]) {
    await page.setViewportSize({ width, height })
    await expect(picker).toBeInViewport({ ratio: 1 })
    await expect(first).toBeFocused()
    await expect(first).toBeInViewport({ ratio: 1 })
    if (width === 400) await expect.poll(() => picker.evaluate(el => el.scrollTop)).toBeGreaterThan(0)
    else await expect(day('29 octobre 2026')).toBeInViewport({ ratio: 1 })
    expect(await page.evaluate(() => scrollY)).toBe(0)
  }
})

test('a sixth calendar week adds only a vertical scrollbar', async ({ page }) => {
  await page.setViewportSize({ width: 760, height: 400 })
  const { picker, day } = await openPicker(page, '/dashboard', 'pointer')
  await picker.locator('button[data-direction="next"]').click()
  await expect(day('30 novembre 2026')).toBeAttached()
  // Chromium can reserve space for a horizontal bar even when scrollWidth equals clientWidth.
  await expect.poll(() => picker.evaluate((el: HTMLElement) => ({
    scrollable: el.scrollHeight > el.clientHeight,
    horizontalBar: el.offsetHeight - el.clientHeight - 2 * el.clientTop,
    overflow: el.scrollWidth - el.clientWidth,
  }))).toEqual({ scrollable: true, horizontalBar: 0, overflow: 0 })
})

test('French charge headings fit as the desktop sidebar collapses and expands', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' })
  await page.setViewportSize({ width: 769, height: 760 })
  await page.goto('/billing/invoices')
  const charges = page.locator('.period-charges')
  await expect(charges.getByRole('table')).toBeVisible()
  await page.evaluate(() => document.fonts.ready)

  for (const collapsed of [true, false]) {
    const overflow = await charges.evaluate(async section => {
      const shell = section.closest('.shell')!
      const table = section.querySelector('.table-scroll')!
      const initialWidth = section.clientWidth
      const peak = { page: 0, section: 0, table: 0 }
      const excess = (el: Element) => el.scrollWidth - el.clientWidth
      const deadline = performance.now() + 2000
      shell.querySelector<HTMLButtonElement>('.sidebar-collapse-button')!.click()
      do {
        await new Promise(requestAnimationFrame)
        peak.page = Math.max(peak.page, excess(document.documentElement))
        peak.section = Math.max(peak.section, excess(section))
        peak.table = Math.max(peak.table, excess(table))
        const moving = shell.getAnimations().some(animation =>
          animation instanceof CSSTransition && animation.transitionProperty === 'grid-template-columns')
        if (!moving && section.clientWidth !== initialWidth) return peak
      } while (performance.now() < deadline)
      throw new Error('Sidebar width did not settle')
    })
    await expect(page.locator('.shell-collapsed')).toHaveCount(collapsed ? 1 : 0)
    expect(overflow).toEqual({ page: 0, section: 0, table: 0 })
  }
})

test('a wide charge scrolls inside the table without widening the section', async ({ page }) => {
  await page.route('**/invoices/charges/**', route => route.fulfill({ json: [{
    id: '1', zev: '42', charge_date: '2026-09-21', description: 'Réparation RE2026092100123456', amount_chf: '120.00',
    allocation: 'all_participants', participants: [], vat_treatment: 'taxable', is_locked: true,
  }] }))
  await page.setViewportSize({ width: 769, height: 760 })
  await page.goto('/billing/invoices')
  const charges = page.locator('.period-charges')
  await expect(charges.getByRole('cell', { name: /RE20260921/ })).toBeVisible()
  await page.evaluate(() => document.fonts.ready)
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0)
  expect(await charges.evaluate(el => el.scrollWidth - el.clientWidth)).toBe(0)
  const scroll = charges.locator('.table-scroll')
  await scroll.evaluate(el => { el.scrollLeft = el.scrollWidth })
  expect(await scroll.evaluate(el => el.scrollLeft)).toBeGreaterThan(0)
})
