import { expect, test, type Page } from '@playwright/test'
import { apiErrors, mockApi } from './page-anatomy-fixtures'
import type { SupplementarySource } from '../src/types/api'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })
test.afterEach(({ page }) => expect(apiErrors.get(page)).toEqual([]))

const pixelTolerance = 1

const source: SupplementarySource = {
  id: 'source-1', zev: '42', target: 'metering_point', held_by: 'participant',
  metering_point: 'mp42', metering_point_meter_id: 'MP-42', participant: 'p42', participant_name: 'Review User',
  provides_history: true, provides_live: false, provides_forecast: false, live_last_seen_at: null, live_state: null,
  provider: 'push', label: 'Solar installation', external_id: '', enabled: true, status: 'ok',
  consented_at: '2026-10-01T00:00:00Z', last_sync_at: null, last_success_at: null, last_error: '',
  synced_through: null, covers_from: null, reconciliation: {}, has_credential: true, push_token_prefix: 'openzev-test',
  push_token_created_at: null, push_token_last_used_at: null, created_at: '2026-10-01T00:00:00Z', updated_at: '2026-10-01T00:00:00Z',
}

async function openMeteringPoints(page: Page, impersonating: boolean, paneOpen = true) {
  await mockApi(page, { role: 'participant', impersonating, populated: true, meterCount: 12 })
  await page.route('**/metering/supplementary/sources/', route => route.fulfill({
    json: { count: 1, next: null, previous: null, results: [source] },
  }))
  await page.route('**/metering/supplementary/sources/eligible/', route => route.fulfill({ json: [{
    metering_point: 'mp42', meter_id: 'MP-42', zev: '42', zev_name: 'Review ZEV', participant: 'p42', source: source.id,
  }] }))
  await page.goto(paneOpen ? '/me/metering-points?source=source-1' : '/me/metering-points')
}

for (const impersonating of [true, false]) {
  test(`wide pane stays pinned and scrolls independently (impersonating=${impersonating})`, async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 360 })
    await openMeteringPoints(page, impersonating)
    const pane = page.locator('.detail-pane')
    const heading = pane.locator('.detail-pane-header')
    await expect(page.locator('.detail-split')).toHaveAttribute('data-layout', 'wide')
    await expect(heading).toBeVisible()
    await expect(page.locator('.impersonation-banner')).toHaveCount(impersonating ? 1 : 0)
    await page.evaluate(() => window.scrollTo(0, 500))
    await expect.poll(() => pane.evaluate(el => {
      const { top, bottom } = el.getBoundingClientRect()
      const bannerBottom = document.querySelector('.impersonation-banner')?.getBoundingClientRect().bottom ?? 0
      const gap = parseFloat(getComputedStyle(document.documentElement).fontSize)
      return Math.max(Math.abs(top - bannerBottom - gap), Math.abs(innerHeight - bottom - gap))
    }), { message: 'the pane leaves a 1rem gap below the shell and above the viewport bottom' }).toBeLessThan(pixelTolerance)

    await pane.hover()
    const documentScroll = await page.evaluate(() => window.scrollY)
    expect(documentScroll).toBeGreaterThan(0)
    const headingTop = await heading.evaluate(el => el.getBoundingClientRect().top)
    await page.mouse.wheel(0, 100)
    await expect.poll(() => pane.evaluate(el => el.scrollTop)).toBeGreaterThan(0)
    await expect.poll(() => heading.evaluate((el, top) => Math.abs(el.getBoundingClientRect().top - top), headingTop)).toBeLessThan(pixelTolerance)
    expect(await page.evaluate(() => window.scrollY)).toBe(documentScroll)
  })
}

for (const impersonating of [true, false]) {
  test(`narrow heading follows the shell at the breakpoint (impersonating=${impersonating})`, async ({ page }) => {
    const widths = impersonating ? [769, 768, 400] : [768]
    await page.setViewportSize({ width: widths[0], height: 450 })
    await openMeteringPoints(page, impersonating)
    const bar = page.locator('.mobile-bar')
    const pane = page.locator('.detail-pane')
    await expect(page.locator('.detail-split')).toHaveAttribute('data-layout', 'narrow')
    await expect(page.locator('.impersonation-banner')).toHaveCount(impersonating ? 1 : 0)
    // Expand the pane body so the page can scroll past the heading.
    await pane.getByText('Technical details', { exact: true }).click()

    for (const width of widths) {
      await page.setViewportSize({ width, height: 450 })
      if (width === 400) await page.locator('html').evaluate(el => { el.style.fontSize = '20px' })
      if (width <= 768) await expect(bar).toBeVisible()
      else await expect(bar).toBeHidden()

      await page.evaluate(() => window.scrollTo(0, 500))
      await expect.poll(() => pane.locator('.detail-pane-header').evaluate((header, tolerance) => {
        const bannerBottom = document.querySelector('.impersonation-banner')?.getBoundingClientRect().bottom ?? 0
        const barBox = document.querySelector('.mobile-bar')?.getBoundingClientRect()
        const clearance = barBox?.height ? barBox.bottom : bannerBottom
        return {
          stuck: (header.parentElement?.getBoundingClientRect().top ?? clearance) < clearance,
          barAligned: !barBox?.height || Math.abs(barBox.top - bannerBottom) < tolerance,
          headingAligned: Math.abs(header.getBoundingClientRect().top - clearance) < tolerance,
          overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
        }
      }, pixelTolerance), { message: `sticky heading clears the shell at ${width}px` }).toEqual({
        stuck: true, barAligned: true, headingAligned: true, overflow: false,
      })
    }
  })
}

function controlIsVisible(element: Element) {
  const { x, y, width, height } = element.getBoundingClientRect()
  return [y + 1, y + height - 1].every(edge => element.contains(document.elementFromPoint(x + width / 2, edge)))
}

test('phone keyboard focus clears the shell and the sticky pane heading', async ({ page }) => {
  await page.setViewportSize({ width: 400, height: 450 })
  await openMeteringPoints(page, true, false)
  const links = page.locator('.meter-data-band a')
  const firstPlainMeter = links.nth(1)
  await expect(firstPlainMeter).toBeVisible()
  await page.keyboard.press('Tab')
  await expect(page.locator('.skip-link')).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('main')).toBeFocused()

  await links.nth(2).focus()
  await firstPlainMeter.evaluate(el => window.scrollBy(0, el.getBoundingClientRect().top - 8))
  await page.keyboard.press('Shift+Tab')
  await expect(firstPlainMeter).toBeFocused()
  await expect.poll(() => firstPlainMeter.evaluate(controlIsVisible)).toBe(true)

  const sourceButton = page.locator('[data-source-open="source-1"]').first()
  await sourceButton.press('Enter')
  const pane = page.locator('.detail-pane')
  const technicalDetails = pane.getByText('Technical details', { exact: true })
  const actions = pane.getByRole('button', { name: 'More actions' })
  await technicalDetails.click()
  await technicalDetails.focus()
  await actions.evaluate(el => {
    const bar = document.querySelector('.mobile-bar')!
    const header = document.querySelector('.detail-pane-header')!
    const topUnderHeading = bar.getBoundingClientRect().bottom + header.getBoundingClientRect().height * 0.6
    window.scrollBy(0, el.getBoundingClientRect().top - topUnderHeading)
  })
  await expect.poll(() => actions.evaluate(controlIsVisible)).toBe(false)
  await page.keyboard.press('Shift+Tab')
  await expect(actions).toBeFocused()
  await expect.poll(() => actions.evaluate(controlIsVisible)).toBe(true)
})
