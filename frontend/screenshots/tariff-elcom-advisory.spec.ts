import { expect, test, type Locator, type Page } from '@playwright/test'
import type { ElcomAdvisory } from '../src/types/api'
import { apiErrors, mockApi, refetchOnFocus } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })
test.afterEach(({ page }) => expect(apiErrors.get(page) ?? []).toEqual([]))

const site = { id: '42', name: 'Example', grid_operator_elcom_id: 625, postal_code: '3110' }
const response: ElcomAdvisory = {
  as_of: '2026-10-02', operator_id: 625, operator_name: 'Example utility', municipality_id: 616,
  status: 'ready', vat_mode: 'inclusive', vat_percent: '8.10',
  prices: {
    grid_names: ['Energy', 'Network'], local_names: ['Solar', 'Service'], fixed_share: false, cap_percent: null, local_reviewable: true,
    grid_base_rp: '28.53', grid_rp: '30.841', local_base_rp: '35', local_rp: '35', local_high_rp: '35',
  },
  profiles: ['H3', 'H4'].map(code => ({
    code, annual_kwh: 4500, total_net_rp: '31.863', meter_net_rp: '1.467', annual_net_chf: '84',
    variable_net_rp: '28.529333333', variable_rp: '30.84', total_rp: '34.444', example_rp: '27.555',
    local_percent: '113.5', grid_difference_rp: '0.001', review: 'total',
  })),
}

async function setup(page: Page, role: 'viewer' | 'manager' | 'admin', data = response) {
  await mockApi(page, { role, zevs: [site], populated: true })
  await page.route('**/api/v1/tariffs/elcom-advisory/**', route => {
    const params = new URL(route.request().url()).searchParams
    expect([...params.keys()].sort()).toEqual(['as_of', 'zev_id'])
    expect(params.get('zev_id')).toBe(site.id)
    const day = params.get('as_of')
    expect([response.as_of, '2026-10-01']).toContain(day)
    return route.fulfill({ json: { ...data, as_of: day, operator_name: day === response.as_of ? data.operator_name : 'Dated utility' } })
  })
}

async function chooseFirstDay(page: Page, dialog: Locator) {
  await dialog.locator('button[data-dates-input]').click()
  const calendar = page.getByRole('dialog', { name: 'Valid on', exact: true })
  await calendar.locator('td button:not([data-outside]):not([disabled])').first().click()
  await expect(calendar).toBeHidden()
}

async function captureDownloads(page: Page) {
  const downloads: Record<string, string>[] = []
  await page.route('**/api/v1/invoices/invoices/tariff-overview/**', route => {
    downloads.push(Object.fromEntries(new URL(route.request().url()).searchParams))
    return route.fulfill({ contentType: 'application/pdf', body: 'sample' })
  })
  return downloads
}

test('viewer can compare profiles by keyboard and preview the current overview', async ({ page }) => {
  await setup(page, 'viewer')
  await page.setViewportSize({ width: 400, height: 900 })
  await page.goto('/tariffs')
  const panel = page.getByRole('region', { name: 'ElCom comparison' })
  await expect(panel).toContainText('H4 2026 variable 30.840')
  await expect(panel).toContainText('exceeds the full annual profile price')
  await expect(page.getByRole('button', { name: 'New Tariff' })).toHaveCount(0)
  await panel.locator('summary').press('Enter')
  await expect(panel).toContainText('Example utility')
  await expect(panel).toContainText('first printed row')
  await expect(panel).toContainText('Energy, Network')
  await expect(panel).toContainText('CHF 84.00')
  await panel.getByRole('combobox').press('ArrowUp')
  await expect(panel).toContainText('H3 2026 variable')
  await page.getByRole('button', { name: 'Tariff overview (PDF)' }).press('Enter')
  await page.getByRole('menuitem', { name: 'Valid on a date' }).press('Enter')
  const dialog = page.getByRole('dialog', { name: 'Tariff overview (PDF)' })
  await expect(dialog).toContainText('H3 2026 variable')
  await chooseFirstDay(page, dialog)
  await dialog.locator('summary').click()
  await expect(dialog).toContainText('Dated utility')
  await expect(dialog).toContainText('H3 2026 variable')
  await dialog.getByRole('combobox').selectOption('H4')
  const downloads = await captureDownloads(page)
  await dialog.getByRole('button', { name: 'Download PDF' }).click()
  await expect.poll(() => downloads[0]).toEqual({ zev_id: site.id, scope: 'valid', as_of: '2026-10-01' })
  await expect(panel).toContainText('H3 2026 variable')
  await expect(dialog).toHaveCount(0)
})

test('viewer can download all tariff versions directly on mobile', async ({ page }) => {
  await setup(page, 'viewer')
  await page.setViewportSize({ width: 400, height: 900 })
  const downloads = await captureDownloads(page)
  await page.goto('/tariffs')
  await page.getByRole('button', { name: 'Tariff overview (PDF)' }).click()
  await page.getByRole('menuitem', { name: 'All versions' }).click()
  await expect.poll(() => downloads).toEqual([{ zev_id: site.id, scope: 'all' }])
  await expect(page.getByRole('dialog', { name: 'Tariff overview (PDF)' })).toHaveCount(0)
})

test('contract review precedes the first write and can change profile without assigning it', async ({ page }) => {
  await setup(page, 'manager')
  let issues = 0
  await page.route('**/api/v1/zev/participants/*/contract-pdf/', route => {
    expect(route.request().method()).toBe('POST')
    issues++
    return route.fulfill({ contentType: 'application/pdf', body: 'sample' })
  })
  await page.goto('/participants')
  const contract = page.getByRole('button', { name: 'Contract PDF', exact: true }).first()
  await contract.press('Enter')
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('exceeds the full annual profile price')
  await dialog.locator('summary').press('Space')
  await dialog.getByRole('combobox').selectOption('H3')
  await expect(dialog).toContainText('H3 2026 variable')
  await page.keyboard.press('Escape')
  await contract.press('Enter')
  await expect(dialog).toContainText('H4 2026 variable')
  expect(issues).toBe(0)
  await expect(dialog).toContainText('original rates and issue date')
  await dialog.getByRole('button', { name: 'Issue or download contract' }).click()
  await expect.poll(() => issues).toBe(1)
})

test('an unavailable benchmark never disables tariff overview delivery', async ({ page }) => {
  await setup(page, 'admin', { ...response, status: 'unavailable', profiles: [], prices: null })
  await page.goto('/documents')
  await page.getByRole('button', { name: 'Issue documents' }).first().click()
  const dialog = page.getByRole('dialog')
  await dialog.locator('select').first().selectOption('tariff_overview')
  await expect(dialog).toContainText('No unique standard price for 2026')
  await expect(dialog.getByRole('button', { name: 'Issue', exact: true })).toBeEnabled()
})

test('the delivery preview and issue request use the chosen date without assigning a profile', async ({ page }) => {
  await setup(page, 'manager', {
    ...response, status: 'changing',
    profiles: response.profiles.map(p => ({ ...p, local_percent: null, grid_difference_rp: null })),
  })
  let submitted: unknown
  await page.route('**/api/v1/inbox/issue/tariff-overview/', route => {
    submitted = route.request().postDataJSON()
    return route.fulfill({ json: { delivered: 1, emailed: 0, without_account: 0, without_email: 0 } })
  })
  await page.goto('/documents')
  await page.getByRole('button', { name: 'Issue documents' }).first().click()
  const dialog = page.getByRole('dialog', { name: 'Issue documents' })
  await dialog.locator('select').first().selectOption('tariff_overview')
  await expect(dialog).toContainText('Local check for this date only')
  await expect(dialog).not.toContainText('of the variable price')
  await dialog.locator('summary').click()
  await dialog.locator('.elcom-controls select').selectOption('H3')
  await chooseFirstDay(page, dialog)
  await expect(dialog).toContainText('Dated utility')
  await expect(dialog).toContainText('H3 2026 variable')
  await dialog.getByRole('button', { name: 'Issue', exact: true }).click()
  await expect.poll(() => submitted).toEqual({ zev: site.id, as_of: '2026-10-01' })
})

test('an offline refresh never presents the cached warning as current', async ({ page }) => {
  await setup(page, 'viewer')
  await page.goto('/tariffs')
  await expect(page.locator('.elcom-comparison')).toContainText('exceeds the full annual profile price')
  await page.evaluate(() => window.dispatchEvent(new Event('offline')))
  await page.getByRole('button', { name: 'Tariff overview (PDF)' }).click()
  await page.getByRole('menuitem', { name: 'Valid on a date' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('Offline')
  await expect(dialog).not.toContainText('exceeds')
  await expect(dialog.getByRole('button', { name: 'Download PDF' })).toBeEnabled()
  await page.evaluate(() => window.dispatchEvent(new Event('online')))
  await expect(dialog).toContainText('exceeds the full annual profile price')
})

test('missing H4 opens the picker and refreshing keeps keyboard focus without a stale warning', async ({ page }) => {
  await setup(page, 'viewer', { ...response, profiles: response.profiles.slice(0, 1) })
  await page.goto('/tariffs')
  const panel = page.locator('.elcom-comparison')
  const picker = panel.getByRole('combobox')
  await expect(picker).toHaveValue('')
  await picker.selectOption('H3')
  await picker.focus()
  const pending = Promise.withResolvers<void>()
  await page.route('**/api/v1/tariffs/elcom-advisory/**', async route => {
    await pending.promise
    await route.fulfill({ json: response })
  }, { times: 1 })
  await refetchOnFocus(page)
  try {
    await expect(panel).not.toContainText('exceeds')
    await expect(picker).toBeFocused()
  } finally {
    pending.resolve()
  }
  await expect(panel).toContainText('H3 2026 variable')
  await expect(picker).toBeFocused()
})
