import { expect, test } from '@playwright/test'
import { navigateTo } from './helpers'
import { apiErrors, mockApi } from './page-anatomy-fixtures'

test.use({
  storageState: { cookies: [], origins: [] },
  locale: 'en-CH',
  launchOptions: { ignoreDefaultArgs: ['--hide-scrollbars'] },
})

test('desktop sidebar keeps the mark fixed and translated labels wrapped during motion', async ({ page }) => {
  await mockApi(page, { role: 'admin' })
  await page.setViewportSize({ width: 769, height: 620 })
  await page.addInitScript(() => {
    localStorage.setItem('openzev.sidebarCollapsed', 'true')
  })
  await navigateTo(page, '/participants')
  const toggle = page.locator('.sidebar-collapse-button')
  const settings = page.locator('.nav-section a[href="/admin/system-settings"]')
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
      const groupedLinks = Array.from(shell.querySelectorAll('.nav-section .nav-link'))
      const measure = () => {
        const { x, y } = mark.getBoundingClientRect()
        return {
          x, y,
          clippedLinks: groupedLinks
            .filter(link => link.getBoundingClientRect().right > link.parentElement!.getBoundingClientRect().right)
            .map(link => link.getAttribute('href')),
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
        clippedLinks: [],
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
  expect(apiErrors.get(page)).toEqual([])
})
