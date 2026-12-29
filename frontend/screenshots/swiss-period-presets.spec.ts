import { expect, test, type Page } from '@playwright/test'
import { apiErrors, mockApi, type ApiState } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH', timezoneId: 'America/Los_Angeles' })
test.afterEach(({ page }) => expect(apiErrors.get(page)).toEqual([]))

// Skip the timer, as when returning to a frozen page from the back/forward cache.
async function restore(page: Page, instant: string) {
  await page.clock.setFixedTime(new Date(instant))
  await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true })))
}

test('an open invoice menu and its overview move together to the last complete Swiss month', async ({ page }) => {
  const state: ApiState = {}
  await mockApi(page, state)
  await page.goto('/billing/invoices')
  const trigger = page.locator('.period-selector-trigger')
  await expect(trigger).toHaveAttribute('title', '01.09.2026 – 30.09.2026')
  await trigger.click()
  const menu = page.locator('.period-selector-preset')
  await expect(menu.first()).toContainText('October 2026')
  state.invoicePeriod = ['2026-12-01', '2026-12-31']
  const request = page.waitForResponse(response => response.url().includes('period-overview/')
    && response.url().includes('period_start=2026-12-01'))
  await restore(page, '2026-12-31T23:15:00Z')
  await request
  await expect(menu.first()).toContainText('January 2027')
  await expect(page.locator('.period-selector-preset.active')).toContainText('December 2026')
  await expect(trigger).toHaveAttribute('title', '01.12.2026 – 31.12.2026')
})

test('a reporting shortcut updates while the linked range stays fixed', async ({ page }) => {
  const state: ApiState = { period: ['2026-10-01', '2026-10-31'] }
  await mockApi(page, state)
  await page.goto('/dashboard?period_start=2026-10-01&period_end=2026-10-31')
  const trigger = page.locator('.period-selector-trigger')
  await trigger.click()
  const current = page.getByRole('button', { name: 'Current period', exact: true })
  await expect(current).toHaveClass(/active/)
  await restore(page, '2026-12-31T23:15:00Z')
  await expect(current).not.toHaveClass(/active/)
  await expect(trigger).toContainText('01.10.2026 – 31.10.2026')
  state.period = ['2027-01-01', '2027-01-01']
  await page.getByRole('button', { name: 'This quarter' }).click()
  await expect(page).toHaveURL(/period_start=2027-01-01&period_end=2027-01-01/)
})

test.describe('east of Switzerland', () => {
  test.use({ timezoneId: 'Pacific/Kiritimati' })

  test('Swiss midnight advances the default without losing a calendar draft', async ({ page }) => {
    const state: ApiState = { period: ['2026-12-01', '2026-12-31'] }
    await mockApi(page, state)
    // Already January in the browser, still December in Zurich.
    await page.clock.setFixedTime(new Date('2026-12-31T22:59:59Z'))
    await page.goto('/dashboard')
    const trigger = page.locator('.period-selector-trigger')
    await expect(trigger).toContainText('01.12.2026 – 31.12.2026')
    await trigger.click()
    const days = page.locator('.period-selector-dropdown button')
    await days.filter({ hasText: /^12$/ }).click()
    state.period = ['2027-01-01', '2027-01-31']
    const summary = page.waitForResponse(response => response.url().includes('/dashboard-summary/')
      && response.url().includes('date_from=2027-01-01'))
    await restore(page, '2026-12-31T23:00:00Z')
    await summary
    await expect(trigger).toContainText('01.01.2027 – 31.01.2027')
    state.period = ['2026-12-12', '2026-12-15']
    await days.filter({ hasText: /^15$/ }).click()
    await expect(page).toHaveURL(/period_start=2026-12-12&period_end=2026-12-15/)
  })
})

test('meter deletion refreshes its open presets and confirms only the dates selected', async ({ page }) => {
  const state: ApiState = { role: 'admin', populated: true, qualityPeriod: ['2026-09-02', '2026-10-01'] }
  await mockApi(page, state)
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto('/metering/points')
  await page.getByRole('button', { name: 'More actions for MP-42' }).click()
  await page.getByRole('menuitem', { name: 'Delete data' }).click()
  const form = page.getByRole('dialog', { name: 'Delete metering data' })
  await form.getByRole('radio', { name: 'Delete readings in a date range' }).click()
  const range = form.getByRole('button', { name: 'Date range' })
  await range.click()
  const preset = page.getByRole('button', { name: 'Last quarter' })
  await expect(preset).toBeInViewport({ ratio: 1 })
  // The side-by-side layout used to clip the Sunday column.
  await expect(page.getByRole('button', { name: '4 October 2026', exact: true })).toBeInViewport({ ratio: 1 })
  state.qualityPeriod = ['2026-12-02', '2026-12-31']
  await restore(page, '2026-12-31T23:15:00Z')
  await preset.click()
  await expect(range).toHaveText('01.10.2026 – 31.12.2026')
  state.qualityPeriod = ['2027-04-01', '2027-04-30']
  await restore(page, '2027-05-01T12:00:00Z')
  await form.getByRole('button', { name: 'Delete data' }).click()
  const confirm = page.getByRole('dialog', { name: 'Confirm data deletion' })
  await expect(confirm).toContainText('from 01.10.2026 to 31.12.2026')
  await page.route('**/metering-points/mp42/delete-readings/', route => route.fulfill({
    json: { deleted_readings: 0, deleted_quarantined_readings: 0, deleted_count: 0 },
  }))
  const request = page.waitForRequest('**/metering-points/mp42/delete-readings/')
  await confirm.getByRole('button', { name: 'Delete data' }).click()
  expect((await request).postDataJSON()).toEqual({ delete_all: false, date_from: '2026-10-01', date_to: '2026-12-31' })
  await expect(form).toBeHidden()
})
