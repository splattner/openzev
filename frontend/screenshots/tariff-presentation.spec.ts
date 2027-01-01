import { expect, test, type Locator, type Page } from '@playwright/test'
import { apiErrors, mockApi, type ApiState } from './page-anatomy-fixtures'
import type { TariffPeriod, TariffSeries, TariffVersion } from '../src/types/api'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })
test.afterEach(({ page }) => expect(apiErrors.get(page) ?? []).toEqual([]))

function band(id: string, price: string, overrides: Partial<TariffPeriod> = {}): TariffPeriod {
  return { id, tariff: 'current', period_type: 'flat', label: '', price_chf_per_kwh: price,
    percentage: null, time_from: null, time_to: null, weekdays: '', months: '', ...overrides }
}

const current: TariffVersion = {
  id: 'current', zev: '42', name: 'Grid', category: 'energy', billing_mode: 'energy', energy_type: 'grid',
  valid_from: '2026-01-01', valid_to: '2026-12-31', fixed_price_chf: null, split_key: 'equal', notes: '',
  periods: [band('flat', '0.295')],
}
const next: TariffVersion = { ...current, id: 'next', valid_from: '2027-01-01', valid_to: '2027-12-31',
  periods: [band('next-flat', '0.315', { tariff: 'next' })] }
const later: TariffVersion = { ...next, id: 'later', valid_from: '2028-01-01', valid_to: null,
  periods: [band('later-flat', '0.350', { tariff: 'later' })] }
const grid: TariffSeries = { zev: '42', name: 'Grid', category: 'energy', billing_mode: 'energy',
  energy_type: 'grid', version_count: 3, active_version_id: 'current', gaps: [], versions: [later, next, current] }

async function tariffs(page: Page, series: TariffSeries[], language = 'en') {
  await mockApi(page, { language })
  await page.route('**/api/v1/tariffs/tariffs/series/**', route => route.fulfill({ json: series }))
}

test('the open tariff emphasizes band figures and the scheduled preview formats edits', async ({ page }, testInfo) => {
  const periods = [
    band('high', '0.29500', { period_type: 'high', time_from: '07:00', time_to: '21:00' }),
    band('low', '0.29455', { period_type: 'low' }),
  ]
  const past = { ...current, id: 'past', valid_from: '2025-01-01', valid_to: '2025-12-31', periods }
  await tariffs(page, [{ ...grid, versions: [{ ...current, periods }, past], version_count: 2 }])
  await page.setViewportSize({ width: 400, height: 900 })
  await page.goto('/tariffs')
  const cardPrices = page.locator('.tariff-table-band-price:visible')
  await expect(cardPrices).toHaveText(['CHF 0.295 per kWh', 'CHF 0.29455 per kWh'])
  await expect(cardPrices.locator('strong')).toHaveText(['0.295', '0.29455'])
  await expect(cardPrices.first()).toHaveCSS('font-weight', '400')
  await page.goto('/tariffs?tariff=42%3AGrid&version=current')
  const pane = page.locator('.detail-pane')
  const prices = pane.locator('.tariff-period-line .tariff-period-price')
  await pane.locator('summary').filter({ hasText: 'History' }).click()
  const historyPrice = pane.locator('.tariff-version-row-price')
  for (const width of [400, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(prices).toHaveText(['CHF 0.295/kWh', 'CHF 0.29455/kWh'])
    await expect(prices.locator('strong')).toHaveText(['0.295', '0.29455'])
    await expect(prices.first()).toHaveCSS('font-weight', '400')
    await expect(prices.first().locator('strong')).toHaveCSS('font-weight', '700')
    await expect(historyPrice).toHaveText('CHF 0.295 / 0.29455/kWh')
    await expect(historyPrice.locator('strong')).toHaveText(['0.295', '0.29455'])
    await expect(historyPrice).toHaveCSS('font-weight', '400')
    await page.screenshot({ path: testInfo.outputPath(`open-tariff-${width}.png`), fullPage: true })
  }
  await pane.getByRole('button', { name: 'Schedule price change' }).click()
  const high = pane.getByRole('spinbutton').first()
  const preview = pane.getByText(/^From .*: .*\/kWh$/)
  await expect(high).toHaveValue('0.29500')
  await expect(preview).toContainText('CHF 0.295 / 0.29455/kWh')
  await high.fill('0')
  await expect(preview).toContainText('CHF 0.000 / 0.29455/kWh')
  await high.fill('')
  await expect(preview).toContainText('— / CHF 0.29455/kWh')
})

// Visibility alone can't tell whether a sticky bar intercepts a click.
async function behindBar(control: Locator, bar: '.dialog-actions' | '.detail-pane-header') {
  await control.evaluate(async (el, selector) => {
    // Let the pane finish revealing the previously focused field before scrolling away.
    await new Promise(requestAnimationFrame)
    const pane = el.closest('.detail-pane')!
    const scroller = pane.closest('.detail-split[data-layout="wide"]') ? pane : window
    const center = (node: Element) => {
      const { top, height } = node.getBoundingClientRect()
      return top + height / 2
    }
    scroller.scrollBy({ top: center(el) - center(pane.querySelector(selector)!), behavior: 'instant' })
  }, bar)
  await expect.poll(() => control.evaluate((el, selector) => {
    const { x, y, width, height } = el.getBoundingClientRect()
    return !!document.elementFromPoint(x + width / 2, y + height / 2)?.closest(selector)
  }, bar)).toBe(true)
}

async function expectRevealed(control: Locator) {
  await expect(control).toBeFocused()
  await expect.poll(() => control.evaluate(el => {
    const pane = el.closest('.detail-pane')!
    const { top, bottom, x, width, height } = el.getBoundingClientRect()
    return top >= pane.querySelector('header')!.getBoundingClientRect().bottom
      && bottom <= pane.querySelector('.dialog-actions')!.getBoundingClientRect().top
      && el.contains(document.elementFromPoint(x + width / 2, top + height / 2))
  })).toBe(true)
}

for (const width of [1440, 400]) {
  test(`date controls scroll behind the tariff heading and actions at ${width}px`, async ({ page }) => {
    await mockApi(page, { role: 'manager', populated: true })
    await page.setViewportSize({ width, height: 600 })
    await page.goto('/tariffs')
    await page.getByRole('button', { name: 'New Tariff' }).click()
    await expect(page.locator('.detail-split')).toHaveAttribute('data-layout', width === 1440 ? 'wide' : 'narrow')
    const pane = page.locator('.detail-pane')
    const end = pane.locator('button[data-dates-input]').last()
    await end.evaluate(el => el.scrollIntoView({ block: 'center', behavior: 'instant' }))
    await end.click()
    await page.getByRole('dialog').getByText('23', { exact: true }).click()
    await pane.getByRole('button', { name: 'Add price band', exact: true }).click()
    await pane.getByRole('spinbutton').fill('0.24')
    await pane.locator('textarea').focus()
    const clear = pane.locator('.mantine-InputClearButton-root').last()
    await behindBar(clear, '.dialog-actions')
    await behindBar(clear, '.detail-pane-header')
    await page.keyboard.press('Shift+Tab')
    await expectRevealed(clear)
    await clear.click()
    await expect(end).toHaveText('')
    await expect(pane.getByRole('spinbutton')).toHaveValue('0.24')
  })
}

test('keyboard focus reveals the effective date between wrapped pane bars', async ({ page }) => {
  const name = 'Réseau régional pour les immeubles du quartier résidentiel avec production solaire et stockage collectif en été et en hiver'
  const periods = Array.from({ length: 12 }, (_, i) => band(String(i), '0.25', { months: String(i + 1) }))
  await tariffs(page, [{ ...grid, name, versions: [{ ...current, name, periods }], version_count: 1 }], 'fr')
  await page.setViewportSize({ width: 1440, height: 650 })
  await page.goto(`/tariffs?tariff=${encodeURIComponent('42:' + name)}&version=current`)
  const pane = page.locator('.detail-pane')
  await expect(page.locator('.detail-split')).toHaveAttribute('data-layout', 'wide')
  await pane.getByRole('button', { name: 'Planifier un changement de prix' }).click()
  const date = pane.locator('button[data-dates-input]')
  const clear = pane.locator('.mantine-InputClearButton-root')
  await pane.getByRole('spinbutton').first().focus()
  await behindBar(clear, '.detail-pane-header')
  await page.keyboard.press('Shift+Tab')
  await expectRevealed(clear)

  await page.setViewportSize({ width: 400, height: 600 })
  await expect(page.locator('.detail-split')).toHaveAttribute('data-layout', 'narrow')
  await pane.locator('header button').focus()
  await behindBar(date, '.dialog-actions')
  await page.keyboard.press('Tab')
  await expectRevealed(date)
})

test('the scheduled fixed fee preview formats edited CHF amounts', async ({ page }) => {
  const fee: TariffVersion = { ...current, billing_mode: 'monthly_fee', fixed_price_chf: '12.50', periods: [] }
  await tariffs(page, [{ ...grid, billing_mode: 'monthly_fee', versions: [fee], version_count: 1 }])
  await page.goto('/tariffs?tariff=42%3AGrid&version=current')
  const pane = page.locator('.detail-pane')
  await pane.getByRole('button', { name: 'Schedule price change' }).click()
  const feeInput = pane.getByRole('spinbutton')
  const preview = pane.getByText(/^From .*: (?:CHF |—)/)
  await feeInput.fill('2.5')
  await expect(preview).toContainText('CHF 2.50')
  await feeInput.fill('0')
  await expect(preview).toContainText('CHF 0.00')
  await feeInput.fill('')
  await expect(preview).toHaveText(/^From .*: —$/)
})

test('history explains missing and dynamic references without showing an empty chart', async ({ page }) => {
  const local: TariffVersion = { ...current, name: 'Local', billing_mode: 'percentage_of_energy', energy_type: 'local',
    periods: [band('share', '0', { percentage: '50', price_chf_per_kwh: null })] }
  const past = { ...local, id: 'past', valid_from: '2025-01-01', valid_to: '2025-12-31' }
  const dynamic = { ...current, periods: [], dynamic_source: 'spot' }
  await tariffs(page, [
    { ...grid, name: 'Local', billing_mode: local.billing_mode, energy_type: local.energy_type, versions: [local, past], version_count: 2 },
    { ...grid, versions: [dynamic], version_count: 1 },
  ])
  await page.goto('/tariffs?tariff=42%3ALocal&version=past')
  const history = page.locator('.tariff-price-history')
  await expect(history).toContainText('No grid price (01.01.2025–31.12.2025)')
  await expect(history).toContainText('Dynamic grid price (01.01.2026–31.12.2026)')
  await expect(history.locator('svg')).toHaveCount(0)
  await expect(page.locator('.detail-pane')).toContainText('Grid price unavailable')
})

test('a final unpriced day still has shading and a readable tooltip for both high windows', async ({ page }) => {
  const local: TariffVersion = { ...current, name: 'Local', billing_mode: 'percentage_of_energy', energy_type: 'local',
    periods: [
      band('am', '0', { period_type: 'high', time_from: '00:00', time_to: '12:00', percentage: '0', price_chf_per_kwh: null }),
      band('pm', '0', { period_type: 'high', time_from: '12:00', time_to: '00:00', percentage: '50', price_chf_per_kwh: null }),
    ] }
  const past = { ...local, id: 'past', valid_from: '2025-12-01', valid_to: '2025-12-31' }
  await tariffs(page, [
    { ...grid, name: 'Local', billing_mode: local.billing_mode, energy_type: local.energy_type, versions: [local, past], version_count: 2 },
    { ...grid, versions: [{ ...current, valid_from: '2025-12-01', valid_to: '2026-12-30' }], version_count: 1 },
  ])
  await page.setViewportSize({ width: 400, height: 900 })
  await page.goto('/tariffs?tariff=42%3ALocal&version=past')
  const history = page.locator('.tariff-price-history')
  await expect(history).toContainText('No grid price (31.12.2026)')
  await expect(history.locator('.recharts-reference-area path')).toBeVisible()
  const svg = history.locator('svg[tabindex="0"]')
  await svg.focus()
  for (let step = 0; step < 3; ++step) await svg.press('ArrowRight')
  const tooltip = history.locator('.recharts-tooltip-wrapper')
  await expect(tooltip).toContainText('CHF 0.00000/kWh')
  await expect(tooltip).toContainText('no price')
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
})

test('the saved tariff chart shows stored band precision in its tooltip', async ({ page }, testInfo) => {
  const past = { ...current, id: 'past', valid_from: '2025-01-01', valid_to: '2025-12-31' }
  await tariffs(page, [{ ...grid, versions: [current, past], version_count: 2 }])
  await page.setViewportSize({ width: 400, height: 850 })
  await page.goto('/tariffs?tariff=42%3AGrid&version=past')
  const chart = page.locator('.tariff-price-history')
  await chart.locator('svg[tabindex="0"]').focus()
  await expect(chart.getByText('CHF 0.295/kWh', { exact: true })).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('saved-price-tooltip.png') })
})

for (const [stored, displayed] of [['0.08000', '0.080'], ['0.08455', '0.08455']]) {
  test(`the feed-in summary and history show the same minimum for ${stored}`, async ({ page }, testInfo) => {
    const feed: TariffVersion = { ...current, name: 'Feed-in', energy_type: 'feed_in', periods: [],
      dynamic_source: 's1', minimum_price_chf_per_kwh: stored, dynamic_price_summary: {
        status: 'complete', average_chf_per_kwh: '0.12345', reference_from: '2026-09-01', reference_to: '2026-09-30',
      } }
    await tariffs(page, [{ ...grid, name: feed.name, energy_type: 'feed_in', version_count: 1, versions: [feed] }])
    await page.route('**/api/v1/tariffs/dynamic-sources/', route => route.fulfill({ json: [{
      id: 's1', label: 'Feed-in prices', api_version: 'v2_0_0', tariff_type: 'feed_in', enabled: true,
      last_fetch_status: 'pending', point_count: 0, linked_tariff_count: 1, linked_zev_count: 1,
    }] }))
    await page.route('**/api/v1/tariffs/dynamic-sources/s1/prices/**', route => route.fulfill({ json: {
      points: [{ valid_from: '2026-10-01T00:00:00Z', valid_to: '2026-10-01T00:15:00Z', price_chf_per_kwh: '0.05000' }],
      gaps: [], stats: { point_count: 1, negative_count: 0, gap_count: 0,
        average_chf_per_kwh: '0.05000', minimum_chf_per_kwh: '0.05000', maximum_chf_per_kwh: '0.05000' },
    } }))
    await page.setViewportSize({ width: 400, height: 850 })
    await page.goto('/tariffs?tariff=42%3AFeed-in&version=current')
    const pane = page.locator('.detail-pane')
    await expect(pane).toContainText(`Avg CHF 0.123/kWh · min. CHF ${displayed}/kWh`)
    await expect(pane).toContainText(`Prices below the minimum of CHF ${displayed}/kWh are shown at the minimum.`)
    const chart = pane.locator('.recharts-wrapper')
    await chart.locator('svg[tabindex="0"]').focus()
    await expect(chart.getByText(`CHF ${stored}/kWh`, { exact: true })).toBeVisible()
    await page.screenshot({ path: testInfo.outputPath('dynamic-price-tooltip.png') })
  })
}

test('the tariff symbol key explains warnings only when one appears', async ({ page }) => {
  const uncovered = { ...current, periods: [band('high', '0.295', { period_type: 'high', time_from: '07:00', time_to: '21:00' })] }
  await tariffs(page, [{ ...grid, versions: [uncovered], version_count: 1 }])
  await page.goto('/tariffs')
  await expect(page.locator('.tariff-overview .issue-text')).toBeVisible()
  await expect(page.locator('.tariff-overview-key .issue-legend')).toHaveText('Needs attention')
  await expect(page.locator('.tariff-overview-key .issue-legend')).toBeVisible()
})

test('warnings confined to tariff history follow the disclosure', async ({ page }) => {
  const ended = { ...current, id: 'past', valid_from: '2025-01-01', valid_to: '2025-12-31' }
  await tariffs(page, [{ ...grid, active_version_id: null, versions: [ended], version_count: 1,
    gaps: [{ start: '2024-12-01', end: '2024-12-31' }] }])
  await page.goto('/tariffs')
  const history = page.locator('.tariff-overview-history summary')
  const key = page.locator('.tariff-overview-key .issue-legend')
  for (const width of [1440, 400]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(history).toBeVisible()
    await expect(key).toBeHidden()
    await history.click()
    await expect(page.locator('.tariff-overview-history .issue-text')).toBeVisible()
    await expect(key).toBeVisible()
    await history.click()
    await expect(key).toBeHidden()
  }
})

test('a fully priced tariff needs no warning key', async ({ page }) => {
  await tariffs(page, [grid])
  await page.goto('/tariffs')
  await expect(page.locator('.tariff-type-legend')).toBeVisible()
  await expect(page.locator('.tariff-overview-key .issue-legend')).toBeHidden()
})

const peak = { ...current, periods: [band('peak', '0.295', { period_type: 'band', label: 'Peak' })] }
const namedGrid = { ...grid, versions: [peak], version_count: 1 }

test('only writers have a single New Tariff opener, including on an empty list', async ({ page }) => {
  const state: ApiState = { role: 'manager', preferred: '42' }
  await mockApi(page, state)
  const create = page.getByRole('button', { name: 'New Tariff', exact: true })
  for (const width of [1440, 400]) {
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/tariffs')
    await expect(page.getByText('No tariffs yet.')).toBeVisible()
    await expect(page.getByText('Configure rates and time bands for billing calculations.')).toHaveCount(1)
    await create.press('Enter')
    await expect(page.locator('.detail-pane input[name="name"]')).toBeFocused()
    if (width === 400) await page.keyboard.press('Escape')
    else await page.getByRole('button', { name: 'Cancel', exact: true }).press('Enter')
    await expect(create).toBeFocused()
  }
  state.role = 'viewer'
  await page.reload()
  await expect(page.getByText('No tariffs yet.')).toBeVisible()
  await expect(create).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Tariff overview (PDF)' })).toBeVisible()
})

test('bands sharing a name within a version identify their schedules', async ({ page }) => {
  const periods = [
    band('am', '0.25', { period_type: 'band', label: 'Peak', time_from: '07:00', time_to: '12:00' }),
    band('pm', '0.29', { period_type: 'band', label: 'Peak', time_from: '17:00', time_to: '21:00' }),
  ]
  await tariffs(page, [{ ...namedGrid, versions: [{ ...current, periods }] }])
  await page.goto('/tariffs?tariff=42%3AGrid')
  for (const hours of ['07:00–12:00', '17:00–21:00']) {
    for (const action of ['Edit', 'Delete']) {
      await expect(page.getByRole('button', { name: `${action}: Peak ${hours}`, exact: true })).toBeVisible()
    }
  }
  const remove = page.getByRole('button', { name: 'Delete: Peak 17:00–21:00' })
  await remove.press('Enter')
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('Delete price band "Peak 17:00–21:00" from "Grid"?')
  await dialog.getByRole('button', { name: 'Cancel' }).press('Enter')
  await expect(remove).toBeFocused()
})

test('a pointer can move from a band action onto its label and then away', async ({ page }) => {
  await tariffs(page, [namedGrid])
  await page.goto('/tariffs?tariff=42%3AGrid')
  const edit = page.getByRole('button', { name: 'Edit: Peak' })
  await edit.hover()
  const tooltip = page.locator('.action-tooltip')
  await expect(tooltip).toHaveText('Edit: Peak')
  const box = (await tooltip.boundingBox())!
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 12 })
  await expect(tooltip).toBeVisible()
  await expect(edit).not.toBeFocused()
  await page.mouse.move(0, 0)
  await expect(tooltip).toHaveCount(0)
})

for (const width of [1440, 400]) {
  test(`hover temporarily replaces the focused action label at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await tariffs(page, [namedGrid])
    await page.goto('/tariffs')
    const opener = page.locator('.tariff-select')
    await opener.press('Enter')
    const edit = page.getByRole('button', { name: 'Edit: Peak' })
    const remove = page.getByRole('button', { name: 'Delete: Peak' })
    const label = page.locator('.action-tooltip:visible')
    await edit.press('Tab')
    await expect(remove).toBeFocused()
    await expect(remove).toHaveAccessibleDescription('')
    await expect(label).toHaveText(['Delete: Peak'])
    await expect(page.getByRole('tooltip')).toHaveCount(0)
    await edit.hover()
    await expect(label).toHaveText(['Edit: Peak'])
    await page.mouse.move(0, 0)
    await expect(label).toHaveText(['Delete: Peak'])
    await expect(remove).toBeFocused()

    await edit.hover()
    await expect(label).toHaveText(['Edit: Peak'])
    await page.keyboard.press('F2')
    await expect(label).toHaveCount(0)
    await expect(remove).toBeFocused()
    await page.mouse.move(0, 0)
    await expect(label).toHaveCount(0)
    await edit.hover()
    await expect(label).toHaveText(['Edit: Peak'])
    await page.keyboard.press('Escape')
    await expect(page.locator('.detail-pane')).toBeHidden()
    await expect(opener).toBeFocused()
  })

  test(`forced colours outline the focused action, label and visible selection at ${width}px`, async ({ page }) => {
    await page.emulateMedia({ forcedColors: 'active' })
    await page.setViewportSize({ width, height: 900 })
    await tariffs(page, [namedGrid])
    await page.goto('/tariffs')
    await page.locator('.tariff-select').press('Enter')
    await expect(page.locator('.detail-pane h2')).toBeFocused()
    await page.keyboard.press('Tab')
    const close = page.locator('.detail-pane header').getByRole('button', { name: 'Close' })
    await expect(close).toBeFocused()
    await expect(close).toHaveCSS('outline-style', 'solid')
    if (width === 1440) await expect(page.locator('.tariff-table tr.is-selected')).toHaveCSS('outline-style', 'solid')
    await page.getByRole('button', { name: 'Edit: Peak' }).press('Tab')
    await expect(page.getByRole('button', { name: 'Delete: Peak' })).toHaveCSS('outline-style', 'solid')
    await expect(page.locator('.action-tooltip')).toHaveCSS('border-top-width', '1px')
  })
}

async function expectTextToFit(element: Locator) {
  await expect(element).toBeInViewport({ ratio: 1 })
  await expect.poll(() => element.evaluate(node => {
    const box = node.getBoundingClientRect()
    const text = document.createRange()
    text.selectNodeContents(node)
    return [...text.getClientRects()].every(r =>
      r.left >= box.left && r.right <= box.right && r.top >= box.top && r.bottom <= box.bottom)
  })).toBe(true)
}

test('a full-length band name and its version fit on a phone in forced colours', async ({ page }) => {
  const label = 'Solarspitzenstromtarif_2026_Sonnenstunden_Montag_bis_Freitag'
  const versions = [next, current].map(version => ({
    ...version, periods: [{ ...version.periods[0], period_type: 'band' as const, label, time_from: '07:00', time_to: '21:00' }],
  }))
  await tariffs(page, [{ ...grid, versions, version_count: 2 }], 'de')
  await page.emulateMedia({ forcedColors: 'active' })
  for (const width of [400, 320]) {
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/tariffs')
    const change = page.locator('.tariff-next-change')
    await change.press('Enter')
    for (const year of [2026, 2027]) {
      const dates = `01.01.${year} – 31.12.${year}`
      const windowLabel = year === 2027 ? `Ausgewählte Version · ${dates}` : dates
      const card = page.getByRole('region', { name: windowLabel, exact: true })
      const name = `Bearbeiten: ${label} · ${dates}`
      const edit = card.getByRole('button', { name, exact: true })
      await edit.focus()
      await expect(edit).toHaveAccessibleDescription('')
      await expect(edit).toHaveCSS('outline-style', 'solid')
      await expect(edit).toBeInViewport({ ratio: 1 })
      await expect(card.getByRole('button', { name: `Löschen: ${label} · ${dates}`, exact: true })).toBeVisible()
      await expect(card.getByRole('button', { name: `Tarifperiode hinzufügen · ${dates}` })).toBeVisible()
      const tooltip = page.locator('.action-tooltip')
      await expect(tooltip).toHaveText(name)
      await expect(tooltip).toHaveCSS('border-top-width', '1px')
      expect(await card.evaluate(node => node.scrollWidth <= node.clientWidth)).toBe(true)
      await expectTextToFit(card.locator('.tariff-band-name'))
      await expectTextToFit(tooltip)
      await expect(card.getByRole('status')).toContainText(label)
      expect(await card.evaluate(node => {
        const cardBox = node.getBoundingClientRect()
        const actions = node.querySelector('.tariff-period-actions')!.getBoundingClientRect()
        const style = getComputedStyle(document.activeElement!)
        const ring = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset)
        return actions.left - ring >= cardBox.left && actions.right + ring <= cardBox.right
          && [...node.querySelectorAll('.tariff-period-price, .tariff-change')].every(element => {
            const box = element.getBoundingClientRect()
            return box.left >= cardBox.left && box.right <= cardBox.right
              && (box.right <= actions.left || box.bottom <= actions.top)
          })
      })).toBe(true)
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await page.keyboard.press('Escape')
    await expect(change).toBeFocused()
    await expect(change).toHaveAccessibleName('Ab 01.01.2027: CHF 0.315 pro kWh (+6.8 %)')
  }
})

test('Escape closes the calendar, then the editor, then the pane with its edit tooltip', async ({ page }) => {
  await tariffs(page, [grid])
  await page.goto('/tariffs')
  const opener = page.locator('.tariff-select')
  await opener.press('Enter')
  const edit = page.locator('[data-action-key="edit-current"]')
  await edit.press('Enter')
  const date = page.getByRole('button', { name: 'Valid from' })
  await date.press('Enter')
  await expect(page.getByRole('button', { name: '1 January 2026', exact: true })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(date).toHaveAttribute('aria-expanded', 'false')
  await expect(date).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(edit).toBeFocused()
  await expect(page.locator('.action-tooltip')).toHaveText((await edit.getAttribute('aria-label'))!)
  await page.keyboard.press('Escape')
  await expect(opener).toBeFocused()
  await expect(page.locator('.detail-pane')).toBeHidden()
})

test('band and version Delete buttons use the same danger color before hover', async ({ page }) => {
  await tariffs(page, [{ ...grid, versions: [current], version_count: 1 }])
  await page.goto('/tariffs?tariff=42%3AGrid&version=current')
  const remove = page.locator('.tariff-period-actions .button-danger').first()
  await expect(remove).toBeVisible()
  const deleteVersion = page.getByRole('button', { name: /^Delete this version:/ })
  await expect(deleteVersion).toHaveText('')
  const reference = await deleteVersion.evaluate(element => getComputedStyle(element).color)
  await expect(remove).toHaveCSS('color', reference)
  await expect(remove.locator('svg')).toHaveCSS('color', reference)
})

test('the next version is read from the current row and opens through the URL and keyboard', async ({ page }) => {
  await tariffs(page, [grid])
  await page.goto('/tariffs')
  const row = page.getByRole('region', { name: 'Current' })
  await expect(row.locator('td.numeric')).toContainText('0.295')
  // One row for the tariff: the next version is a line in it, not a second group.
  await expect(page.getByRole('region', { name: 'Upcoming' })).toHaveCount(0)
  const next = row.locator('.tariff-next-change')
  await expect(next).toHaveText('From 01.01.2027: CHF 0.315 per kWh (+6.8 %)')
  for (const key of ['Enter', 'Space']) {
    await next.focus()
    await page.keyboard.press(key)
    await expect(page).toHaveURL(/version=next/)
    await expect(page.locator('.tariff-version-card.is-shown')).toContainText('0.315')
    await expect(page.locator('.tariff-version-card.is-shown .tariff-version-card-state').first()).toHaveText('Upcoming')
    await expect(row.locator('tr.is-selected')).toHaveCount(1)
    // Every version in force or scheduled is in the pane, each with the change against the one before it.
    await expect(page.locator('.tariff-version-card')).toHaveCount(3)
    await expect(page.locator('.tariff-version-card').nth(1).locator('.tariff-change')).toContainText('+0.02')
    await page.locator('.detail-pane header').getByRole('button', { name: 'Close', exact: true }).click()
    await expect(page.locator('.detail-pane')).toBeHidden()
    await expect(next).toBeFocused()
  }
})

// WCAG relative luminance of the opaque sRGB colours used for version selection.
function luminance(rgb: string) {
  const channels = /^rgb\((\d+), (\d+), (\d+)\)$/.exec(rgb)
  if (!channels) throw new Error(`Expected opaque sRGB, received ${rgb}`)
  const [r, g, b] = channels.slice(1).map(channel => {
    const value = Number(channel) / 255
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

async function expectVersionMarker(selected: Locator) {
  await expect(selected).toHaveCSS('border-inline-start-width', '4px')
  const [edge, fill] = await selected.evaluate(element => {
    const style = getComputedStyle(element)
    return [style.borderInlineStartColor, style.backgroundColor]
  })
  const [dark, light] = [luminance(edge), luminance(fill)].sort((a, b) => a - b)
  expect((light + 0.05) / (dark + 0.05)).toBeGreaterThanOrEqual(3)

  await selected.page().emulateMedia({ forcedColors: 'active' })
  const highlight = await selected.evaluate(element => {
    const probe = document.createElement('span')
    probe.style.border = '1px solid Highlight'
    element.append(probe)
    const color = getComputedStyle(probe).borderInlineStartColor
    probe.remove()
    return color
  })
  await expect(selected).toHaveCSS('border-inline-start-color', highlight)
  await expect(selected).toHaveCSS('border-inline-start-width', '4px')
  await selected.page().emulateMedia({ forcedColors: 'none' })
}

for (const width of [400, 1440]) {
  test(`selection follows the opener and stays distinct in forced colours at ${width}px`, async ({ page }) => {
    await tariffs(page, [{ ...grid, versions: [next, current], version_count: 2 }])
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/tariffs')
    for (const [index, selector] of ['.tariff-select', '.tariff-next-change'].entries()) {
      const opener = page.locator(selector)
      await opener.press('Enter')
      const cards = page.locator('.tariff-version-card')
      const selected = cards.nth(index)
      await expect(selected).toHaveAccessibleName(/^Selected version · /)
      await expectVersionMarker(selected)
      await expect(cards.nth(1 - index)).toHaveCSS('border-inline-start-width', '1px')
      await page.keyboard.press('Escape')
      await expect(opener).toBeFocused()
    }
  })

  test(`folding History keeps the source of both price actions clear at ${width}px`, async ({ page }) => {
    const past = { ...current, id: 'past', valid_from: '2025-01-01', valid_to: '2025-12-31',
      periods: [band('past-flat', '0.245', { tariff: 'past' })] }
    await tariffs(page, [{ ...grid, versions: [current, past], version_count: 2 }])
    await page.setViewportSize({ width, height: 900 })
    for (const name of ['Schedule price change', 'Duplicate']) {
      await page.goto('/tariffs?tariff=42%3AGrid&version=past')
      const pane = page.locator('.detail-pane')
      const history = pane.locator('summary').filter({ hasText: 'History' })
      await history.press('Enter')
      await expect(pane.locator('.tariff-version-select')).toHaveCount(0)
      const source = 'Selected version · 01.01.2025 – 31.12.2025'
      await expect(history).toContainText(source)
      await pane.getByRole('button', { name: `${name} · ${source}`, exact: true }).press('Enter')
      await expect(pane.locator('.tariff-version-price-row input')).toHaveValue('0.245')
    }
  })

  test(`an older version keeps the scheduled change as the return target at ${width}px`, async ({ page }) => {
    const past = { ...current, id: 'past', valid_from: '2025-01-01', valid_to: '2025-12-31' }
    await tariffs(page, [{ ...grid, versions: [next, current, past] }])
    await page.setViewportSize({ width, height: 900 })
    await page.goto('/tariffs')
    const change = page.locator('.tariff-next-change')
    for (const viaBack of [false, true]) {
      await change.press('Enter')
      const pane = page.locator('.detail-pane')
      await pane.locator('summary').filter({ hasText: 'History' }).press('Enter')
      await pane.locator('.tariff-version-select').press('Enter')
      await expect(page).toHaveURL(/version=past/)
      await expectVersionMarker(pane.locator('.tariff-version-row:has([aria-pressed="true"])'))
      if (viaBack) await page.goBack()
      else await page.keyboard.press('Escape')
      await expect(pane).toBeHidden()
      await expect(change).toBeFocused()
    }
  })
}

test('a folded tariff returns focus to the history summary', async ({ page }) => {
  const past = { ...current, id: 'past', valid_from: '2025-01-01', valid_to: '2025-12-31' }
  await tariffs(page, [{ ...grid, versions: [past], version_count: 1, active_version_id: null }])
  await page.setViewportSize({ width: 1680, height: 900 })
  await page.goto('/tariffs')
  const summary = page.locator('.tariff-overview-history summary')
  await summary.click()
  await page.locator('.tariff-select').press('Enter')
  await expect(page.locator('.detail-pane')).toBeVisible()
  await summary.click()
  await page.locator('.detail-pane header').getByRole('button', { name: 'Close', exact: true }).click()
  await expect(summary).toBeFocused()
})

const networkCharge: TariffSeries = {
  ...grid, name: 'Network charge', version_count: 2, active_version_id: 'first',
  versions: [
    { ...next, name: 'Network charge', id: 'second', valid_from: '2026-10-17',
      periods: [band('second-flat', '0.315', { tariff: 'second' })] },
    { ...current, name: 'Network charge', id: 'first', valid_to: '2026-10-15',
      periods: [band('first-flat', '0.295', { tariff: 'first' })] },
  ],
  gaps: [{ start: '2026-10-16', end: '2026-10-16' }],
}

test('the timeline is visible below the list and steps through whole periods', async ({ page }, testInfo) => {
  await tariffs(page, [grid, networkCharge])
  await page.goto('/tariffs')
  const timeline = page.locator('.tariff-timeline')
  await expect(timeline.getByRole('heading', { name: 'Validity by billing period' })).toBeVisible()
  await expect(timeline.getByRole('region', { name: 'Validity by billing period' })).toBeVisible()
  const list = page.locator('.tariff-overview')
  const listBottom = () => list.evaluate(el => el.getBoundingClientRect().bottom)
  const chartTop = () => timeline.evaluate(el => el.getBoundingClientRect().top)
  expect(await chartTop()).toBeGreaterThanOrEqual(await listBottom())
  await expect(timeline.locator('.tariff-timeline-row')).toHaveCount(2)
  await expect(timeline.locator('.issue-text')).toHaveText('Gap 16.10.2026')
  await timeline.getByRole('button', { name: 'Next period' }).click()
  await expect(timeline.locator('.issue-text')).toHaveCount(0)
  await timeline.getByRole('button', { name: 'Previous period' }).click()
  await expect(timeline.locator('.issue-text')).toHaveText('Gap 16.10.2026')
  await page.setViewportSize({ width: 400, height: 900 })
  await expect(timeline.getByRole('button', { name: /Grid/ })).toBeVisible()
  expect(await chartTop()).toBeGreaterThanOrEqual(await listBottom())
  await page.screenshot({ path: testInfo.outputPath('tariff-timeline-400.png'), fullPage: true })
})

test('dated controls open the exact version and restore focus on desktop and phone', async ({ page }, testInfo) => {
  await tariffs(page, [grid, networkCharge])
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto('/tariffs')
  const timeline = page.locator('.tariff-timeline')
  const first = timeline.getByRole('button', { name: '01.10.2026 – 15.10.2026 · Network charge' })
  const version = timeline.getByRole('button', { name: '17.10.2026 – 31.10.2026 · Network charge' })
  const close = page.locator('.detail-pane header').getByRole('button', { name: 'Close', exact: true })
  await first.press('Enter')
  await expect(page).toHaveURL(/version=first/)
  await expect(page.locator('.tariff-version-card.is-shown')).toContainText('0.295')
  await expect(page.locator('.detail-pane h2')).toBeFocused()
  await expect(page.locator('.tariff-gap-warning')).toContainText('16.10.2026')
  await page.screenshot({ path: testInfo.outputPath('tariff-timeline-1440.png'), fullPage: true })
  await version.press('Enter')
  await expect(page).toHaveURL(/version=second/)
  await expect(page.locator('.tariff-version-card.is-shown')).toContainText('0.315')
  await expect(page.locator('.detail-pane h2')).toBeFocused()
  // Reopening the version already in view must still take focus into the pane.
  await version.press('Enter')
  await expect(page.locator('.detail-pane h2')).toBeFocused()
  await close.click()
  await expect(version).toBeFocused()
  await page.setViewportSize({ width: 400, height: 900 })
  await version.scrollIntoViewIfNeeded()
  await version.press('Enter')
  await expect(page).toHaveURL(/version=second/)
  await expect(page.locator('.tariff-version-card.is-shown')).toContainText('0.315')
  await expect(timeline).toBeHidden()
  await close.click()
  await expect(version).toBeFocused()
  await expect(version).toBeInViewport()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true)
})

test('a full-period name restores focus to itself or the heading if the period changed', async ({ page }) => {
  await tariffs(page, [networkCharge])
  await page.goto('/tariffs')
  const timeline = page.locator('.tariff-timeline')
  await timeline.getByRole('button', { name: 'Next period' }).click()
  const name = timeline.getByRole('button', { name: 'Network charge · 01.11.2026 – 30.11.2026', exact: true })
  const close = page.locator('.detail-pane header').getByRole('button', { name: 'Close', exact: true })
  await name.press('Enter')
  await expect(page).toHaveURL(/version=second/)
  await expect(page.locator('.tariff-version-card.is-shown')).toContainText('0.315')
  await close.click()
  await expect(name).toBeFocused()
  await name.press('Enter')
  await expect(page.locator('.detail-pane h2')).toBeFocused()
  await timeline.getByRole('button', { name: 'Previous period' }).click()
  await expect(name).toHaveCount(0)
  await close.click()
  await expect(timeline.getByRole('heading', { name: 'Validity by billing period' })).toBeFocused()
  await expect(timeline.locator('.issue-text')).toHaveText('Gap 16.10.2026')
})

test('cancelling a timeline switch keeps the draft, selection and original opener', async ({ page }) => {
  await tariffs(page, [grid, networkCharge])
  await page.goto('/tariffs')
  const timeline = page.locator('.tariff-timeline')
  const opener = timeline.getByRole('button', { name: /^Grid ·/ })
  await opener.click()
  const pane = page.locator('.detail-pane')
  await pane.getByRole('button', { name: 'Rename', exact: true }).click()
  const name = pane.getByRole('textbox').first()
  await name.fill('Unsaved draft')
  await timeline.getByRole('button', { name: '17.10.2026 – 31.10.2026 · Network charge' }).press('Enter')
  await page.getByRole('button', { name: 'Keep editing', exact: true }).click()
  await expect(page).toHaveURL(/version=current/)
  await expect(name).toHaveValue('Unsaved draft')
  await name.fill('Grid')
  await pane.getByRole('button', { name: 'Cancel', exact: true }).click()
  await pane.locator('header').getByRole('button', { name: 'Close', exact: true }).click()
  await expect(opener).toBeFocused()
})

test.describe('outside the business timezone', () => {
  test.use({ timezoneId: 'America/New_York' })

  test('the initial month and the current preset both follow Zurich', async ({ page }) => {
    await tariffs(page, [grid])
    await page.clock.setFixedTime(new Date('2026-09-30T22:30:00Z'))
    await page.goto('/tariffs')
    await page.locator('.tariff-timeline .period-selector-trigger').click()
    const selected = page.locator('.period-selector-preset.active')
    await expect(selected).toContainText('01.10.2026')
    await expect(selected).toContainText('Current period')
  })
})

test('a leap-year track separates a one-day gap and adjacent versions at phone width', async ({ page }, testInfo) => {
  await mockApi(page, { interval: 'annual' })
  await page.clock.setFixedTime(new Date('2028-10-02T12:00:00Z'))
  const annual: TariffSeries = {
    ...grid, active_version_id: 'later',
    versions: [
      { ...later, valid_from: '2028-01-11' },
      { ...next, valid_from: '2028-01-10', valid_to: '2028-01-10' },
      { ...current, valid_from: '2028-01-01', valid_to: '2028-01-08' },
    ],
    gaps: [{ start: '2028-01-09', end: '2028-01-09' }],
  }
  await page.route('**/api/v1/tariffs/tariffs/series/**', route => route.fulfill({ json: [annual] }))
  await page.setViewportSize({ width: 400, height: 900 })
  await page.goto('/tariffs')
  const timeline = page.locator('.tariff-timeline')
  const track = timeline.locator('.tariff-timeline-track')
  await expect(timeline.locator('.issue-text')).toHaveText('Gap 09.01.2028')
  await expect(timeline.getByRole('button', { name: '10.01.2028 · Grid' })).toBeVisible()
  for (const forcedColors of ['none', 'active'] as const) {
    await page.emulateMedia({ forcedColors })
    const [first, gap, short, last] = await track.locator('span').evaluateAll(segments => segments.map(segment => {
      const { left, right, width } = segment.getBoundingClientRect()
      return { left, right, width }
    }))
    const day = (last.right - first.left) / 366
    expect(first.right).toBeCloseTo(gap.left, 1)
    expect(gap.left - first.left).toBeCloseTo(8 * day, 1)
    expect(gap.width).toBeCloseTo(day, 1)
    expect(short.left).toBeCloseTo(gap.right, 1)
    expect(short.width).toBeCloseTo(day, 1)
    expect(short.width).toBeGreaterThanOrEqual(3)
    expect(last.left - short.right).toBeGreaterThanOrEqual(1)
    expect(last.left - first.left).toBeCloseTo(10 * day + 1, 1)
    if (forcedColors === 'active') {
      await expect(track.locator('.is-gap')).toHaveCSS('border-top-style', 'dashed')
      await expect(track.locator('.is-version').nth(1)).toHaveCSS('border-top-style', 'solid')
    } else {
      await expect(track.locator('.is-gap')).toHaveCSS('background-image', /repeating-linear-gradient/)
    }
    await timeline.screenshot({ path: testInfo.outputPath(`annual-${forcedColors}.png`) })
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true)
})

const gappedGrid: TariffSeries = {
  ...grid, active_version_id: null,
  versions: [next, { ...current, valid_to: '2026-09-30' },
    { ...current, id: 'past', valid_from: '2025-01-01', valid_to: '2025-12-31' }],
  gaps: [{ start: '2026-10-01', end: '2026-12-31' }],
}

test('the warning edits the preceding version and scheduling shows the gap that would remain', async ({ page }) => {
  await tariffs(page, [gappedGrid])
  await page.goto('/tariffs?tariff=42%3AGrid&version=next')
  const pane = page.locator('.detail-pane')
  const edit = pane.getByRole('button', { name: /^Edit previous version/ })
  await edit.click()
  await expect(pane.locator('.detail-pane-meta')).toContainText('01.01.2026 – 30.09.2026')
  await pane.getByRole('button', { name: 'Cancel', exact: true }).click()
  await expect(edit).toBeFocused()
  await pane.getByRole('button', { name: 'Schedule price change' }).click()
  // The copied prices come from January, but the proposed change starts on 2 October.
  await expect(pane).toContainText('A gap will remain for 01.10.2026.')
})

test('a viewer can inspect the version preceding a whole period without a tariff', async ({ page }) => {
  await mockApi(page, { role: 'viewer' })
  await page.route('**/api/v1/tariffs/tariffs/series/**', route => route.fulfill({ json: [gappedGrid] }))
  await page.goto('/tariffs')
  const timeline = page.locator('.tariff-timeline')
  await expect(timeline.locator('.issue-text')).toHaveText('Gap 01.10.2026 – 31.10.2026')
  const previous = timeline.getByRole('button', { name: /View previous version/ })
  await previous.click()
  await expect(page).toHaveURL(/version=current/)
  await expect(page.locator('.tariff-version-row.is-shown')).toContainText('30.09.2026')
  await expect(page.locator('.detail-pane').getByRole('button', { name: /^Edit/ })).toHaveCount(0)
  await page.getByRole('button', { name: /01.01.2025 – 31.12.2025/ }).press('Enter')
  await expect(page).toHaveURL(/version=past/)
  await page.locator('.detail-pane header').getByRole('button', { name: 'Close', exact: true }).click()
  await expect(previous).toBeFocused()
})

test('active clicks and a bare link use the current version despite a stale active ID', async ({ page }) => {
  await tariffs(page, [{ ...grid, active_version_id: 'later' }])
  await page.goto('/tariffs?tariff=42%3AGrid')
  await expect(page.locator('.tariff-version-card.is-shown')).toContainText('0.295')
  await expect(page.locator('.detail-pane .info-banner')).toHaveCount(0)
  await page.locator('.detail-pane header').getByRole('button', { name: 'Close', exact: true }).click()
  await page.getByRole('region', { name: 'Current' }).locator('.tariff-select').click()
  await expect(page).toHaveURL(/version=current/)
  await expect(page.locator('.tariff-version-card.is-shown')).toContainText('0.295')
})

for (const language of ['en', 'de', 'fr']) {
  test(`narrow bands retain explanations and accessible headers in ${language}`, async ({ page }, testInfo) => {
    const percentage: TariffVersion = { ...current, id: 'percentage', name: 'Local', billing_mode: 'percentage_of_energy', energy_type: 'local',
      periods: [band('share', '0.000', { percentage: '60', price_chf_per_kwh: null })],
      percentage_base_summary: { price_chf_per_kwh: '0.295', dynamic_status: 'partial', reference_date: '2026-06-15' } }
    const longBands: TariffVersion = { ...current, periods: [
      band('high', '123.45678', { period_type: 'high', weekdays: '0,1,2,3,4', months: '1,2,3,10,11,12', time_from: '07:00', time_to: '21:00' }),
      band('low', '0.180', { period_type: 'low', time_from: '21:00', time_to: '07:00' }),
    ] }
    const dynamic: TariffVersion = { ...current, id: 'dynamic', name: 'Dynamic', dynamic_source: 'source', periods: [],
      dynamic_price_summary: { average_chf_per_kwh: '-0.12345', status: 'partial', reference_from: '2026-06-01', reference_to: '2026-06-30' } }
    await tariffs(page, [
      { ...grid, versions: [longBands], version_count: 1 },
      { ...grid, name: 'Local', billing_mode: 'percentage_of_energy', energy_type: 'local', versions: [percentage], version_count: 1 },
      { ...grid, name: 'Dynamic', versions: [dynamic], version_count: 1 },
    ])
    await page.addInitScript(lang => localStorage.setItem('openzev.language', lang), language)
    await page.goto('/tariffs')
    const table = page.locator('.tariff-table')
    const partial = table.locator('tbody tr').filter({ hasText: 'Local' })
    const qualification = { en: 'incomplete base average', de: 'unvollständiger Basisdurchschnitt', fr: 'moyenne de base incomplète' }[language]!
    for (const width of [360, 400]) {
      await page.setViewportSize({ width, height: 850 })
      await expect(partial.locator('.tariff-table-band-applies')).toContainText(qualification)
      await expect(partial.locator('.tariff-table-band-price')).toBeVisible()
      await expect(partial.locator('td.numeric')).toBeHidden()
      expect(await partial.locator('.tariff-table-band').getAttribute('title')).toContain('0.177')
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
      await expect(table.getByRole('columnheader')).toHaveCount(7)
      await expect(table.getByRole('columnheader').filter({ hasText: 'CHF' })).toHaveCount(2)
      const cell = partial.locator('td.tariff-table-bands')
      const header = page.locator(`#${await cell.getAttribute('headers')}`)
      await expect(header).toHaveAttribute('scope', 'col')
      await expect(header).toHaveRole('columnheader')
      for (const price of await table.locator('.tariff-table-band-price').all()) {
        const box = (await price.boundingBox())!
        expect(box.x + box.width).toBeLessThanOrEqual(width)
      }
      await expect(table.locator('.tariff-table-band-price').last()).toContainText('CHF −0.123')
      await page.screenshot({ path: testInfo.outputPath(`tariffs-${language}-${width}.png`), fullPage: true })
    }
    const session = await page.context().newCDPSession(page)
    const { nodes } = await session.send('Accessibility.getFullAXTree')
    const headers = nodes.filter(node => !node.ignored && node.role?.value === 'columnheader')
    expect(headers).toHaveLength(7)
    expect(headers.filter(node => node.name?.value.includes('CHF'))).toHaveLength(2)
    await session.detach()
    await page.setViewportSize({ width: 1440, height: 900 })
    // Content widths immediately either side of the 56rem container query.
    for (const width of [895, 897]) {
      await page.locator('.tariff-list').evaluate((element, size) => {
        element.style.boxSizing = 'content-box'
        element.style.width = `${size}px`
      }, width)
      await expect(partial.locator('td.numeric')).toBeVisible({ visible: width > 896 })
      await expect(partial.locator('td.tariff-table-bands')).toBeVisible({ visible: width <= 896 })
      await page.screenshot({ path: testInfo.outputPath(`tariffs-${language}-container-${width}.png`), fullPage: true })
    }
  })
}

function upcoming(name: string, category: TariffSeries['category']): TariffSeries {
  return {
    ...grid, name, category, version_count: 1, active_version_id: null,
    versions: [{ ...next, id: name, name, category }],
  }
}

test('tariff selectors identify their groups and compare the lowest band independently', async ({ page }) => {
  const periods = [
    band('high', '0.400', { period_type: 'high', time_from: '07:00', time_to: '21:00' }),
    band('low', '0.120', { period_type: 'low' }),
  ]
  const local: TariffSeries = { ...grid, name: 'Solar', version_count: 1, active_version_id: 'local',
    versions: [{ ...current, id: 'local', name: 'Solar', periods }] }
  await tariffs(page, [grid, local, upcoming('B', 'energy'), upcoming('C', 'energy')])
  await page.setViewportSize({ width: 400, height: 850 })
  await page.goto('/tariffs')
  const active = page.getByRole('combobox', { name: 'Sort by (Current)', exact: true })
  const future = page.getByRole('combobox', { name: 'Sort by (Upcoming)', exact: true })
  await active.selectOption({ label: 'Lowest rate (ascending)' })
  await expect(future).toHaveValue('')
  await future.selectOption('-name')
  await expect(page.locator('.tariff-select')).toHaveText(['Solar', 'Grid', 'C', 'B'])
  await expect(active).toHaveValue('price')
})

test('card sorting stays within tariff categories and skips groups of singletons', async ({ page }) => {
  const fee: TariffSeries = { ...grid, name: 'Fee', category: 'grid_fees', version_count: 1, active_version_id: 'fee',
    versions: [{ ...current, id: 'fee', name: 'Fee', category: 'grid_fees' }] }
  await tariffs(page, [grid, fee, upcoming('B', 'energy'), upcoming('C', 'energy'), upcoming('Z', 'grid_fees')])
  await page.setViewportSize({ width: 400, height: 850 })
  await page.goto('/tariffs')
  const lists = page.locator('.tariff-list')
  await expect(lists).toHaveCount(2)
  await expect(lists.first().locator('table')).toHaveCount(2)
  await expect(lists.first().locator('select, thead button')).toHaveCount(0)
  const sort = lists.last().getByRole('combobox', { name: 'Sort by' })
  await sort.selectOption('-name')
  await expect(lists.last().locator('.tariff-select')).toHaveText(['C', 'B', 'Z'])
  await expect(lists.last().locator('th[aria-sort]')).toHaveCount(1)
})

for (const language of ['en', 'de', 'fr']) {
  test(`tariffs switch between sortable headings and a single card selector in ${language}`, async ({ page }, testInfo) => {
    const local: TariffSeries = { ...grid, name: 'Local', energy_type: 'local', version_count: 1, active_version_id: 'local',
      versions: [{ ...current, id: 'local', name: 'Local', energy_type: 'local' }] }
    await tariffs(page, [grid, local], language)
    await page.route('**/api/v1/notifications/unread-count/', route => route.fulfill({ json: { count: 0 } }))
    await page.route('**/api/v1/metering/live/enabled/', route => route.fulfill({ json: { enabled: false } }))
    await page.goto('/tariffs?tariff=42%3AGrid&version=current')
    await expect(page.locator('.detail-pane')).toBeVisible()
    await expect(page.locator('html')).toHaveAttribute('lang', `${language}-CH`)
    await page.evaluate(() => document.fonts.ready)
    const list = page.locator('.tariff-list')
    const header = list.locator('thead')
    const controls = header.getByRole('button')
    const sort = list.getByRole('combobox')
    const rem = await page.evaluate(() => parseFloat(getComputedStyle(document.documentElement).fontSize))
    for (const width of [25 * rem, 50 * rem, 56 * rem - 1, 56 * rem, 56 * rem + 1]) {
      await list.evaluate((element, size) => {
        element.style.boxSizing = 'content-box'
        element.style.width = `${size}px`
      }, width)
      await expect(list).toHaveCSS('width', `${width}px`)
      await expect(list.locator('td.numeric').first()).toBeVisible({ visible: width > 56 * rem })
      await expect(list.locator('td.tariff-table-bands').first()).toBeVisible({ visible: width <= 56 * rem })
      await expect(header).toHaveAttribute('data-card-layout', width <= 56 * rem ? 'true' : 'false')
      // Cards expose the combined band label, hidden in desktop layout.
      await expect(list.getByRole('columnheader')).toHaveCount(width <= 56 * rem ? 7 : 6)
      await expect(controls).toHaveCount(width <= 56 * rem ? 0 : 4)
      await expect(sort).toHaveCount(width <= 56 * rem ? 1 : 0)
      await expect(header.locator('th').first()).toBeVisible()
      if (width <= 56 * rem) {
        await expect(header.locator('th').nth(2)).toHaveCSS('clip-path', 'inset(50%)')
      }
    }
    await controls.first().click()
    await controls.first().click()
    await expect(list.locator('.tariff-select').first()).toHaveText('Local')
    await page.emulateMedia({ forcedColors: 'active' })
    expect(await page.evaluate(() => matchMedia('(forced-colors: active)').matches)).toBe(true)
    await controls.first().focus()
    for (const control of await controls.all()) {
      await expect(control).toBeFocused()
      await expect(control).toBeVisible()
      await page.keyboard.press('Tab')
    }
    await page.screenshot({ path: testInfo.outputPath(`tariff-headers-forced-colors-${language}.png`), fullPage: true })
    await controls.last().focus()
    await list.evaluate(element => element.removeAttribute('style'))
    await expect(controls).toHaveCount(0)
    await expect(sort).toBeFocused()
    await expect(sort).toHaveValue('-name')
    await expect(sort.locator('option')).toHaveCount(9)
    await sort.selectOption('name')
    await expect(list.locator('.tariff-select').first()).toHaveText('Grid')
    await expect(header.locator('th').first()).not.toHaveCSS('cursor', 'pointer')
    await expect(header.locator('th').first()).not.toContainText(/[▲▼]/)
  })
}

test('shared sticky headers and the light raw-metering grid survive fractional zoom', async ({ page }, testInfo) => {
  await mockApi(page, { populated: true })
  await page.route('**/api/v1/metering/held-readings/**', route => route.fulfill({ json: { count: 0, results: [] } }))
  await page.route('**/api/v1/metering/readings/raw-data/**', route => {
    const detail = new URL(route.request().url()).searchParams.has('date')
    return route.fulfill({ json: detail
      ? [{ timestamp: '2026-10-01T05:00:00Z', direction: 'in', energy_kwh: 1, resolution: '15min', import_source: 'test' }]
      : [{ date: '2026-10-01', in_kwh: 1, out_kwh: 0, readings_count: 1 }] })
  })
  await page.goto('/metering/chart?metering_point=mp42')
  await page.locator('.raw-metering-day-toggle').click()
  const operational = page.locator('.raw-metering-days thead th').first()
  const light = page.locator('.raw-metering-grid thead th').nth(1)
  for (const zoom of ['1.1', '1.25']) {
    await page.locator('html').evaluate((element, value) => { element.style.zoom = value }, zoom)
    await operational.scrollIntoViewIfNeeded()
    expect(await operational.evaluate(element => getComputedStyle(element).position)).toBe('sticky')
    expect(await operational.evaluate(element => getComputedStyle(element, '::before').backgroundColor))
      .toBe(await operational.evaluate(element => getComputedStyle(element).backgroundColor))
    expect(await light.evaluate(element => getComputedStyle(element, '::before').content)).toBe('none')
    expect(await light.evaluate(element => getComputedStyle(element).backgroundColor))
      .not.toBe(await operational.evaluate(element => getComputedStyle(element).backgroundColor))
    await page.screenshot({ path: testInfo.outputPath(`metering-headers-zoom-${zoom}.png`), fullPage: true })
  }
  await page.locator('html').evaluate(element => { element.style.zoom = '1' })
  await page.goto('/billing/invoices')
  const sharedHeader = page.locator('main table thead th').first()
  await expect(sharedHeader).toBeVisible()
  await page.locator('html').evaluate(element => { element.style.zoom = '1.25' })
  expect(await sharedHeader.evaluate(element => getComputedStyle(element, '::before').backgroundColor))
    .toBe(await sharedHeader.evaluate(element => getComputedStyle(element).backgroundColor))
  await page.screenshot({ path: testInfo.outputPath('billing-header-zoom-1.25.png'), fullPage: true })
})

test('at 400px the list leaves the tab order and the accessibility tree while the pane is open, and X brings it back', async ({ page }) => {
  await tariffs(page, [grid])
  await page.setViewportSize({ width: 400, height: 850 })
  await page.goto('/tariffs?tariff=42%3AGrid')
  const pane = page.locator('.detail-pane')
  await expect(pane).toBeVisible()
  await expect(page.locator('.detail-split')).toHaveAttribute('data-layout', 'narrow')
  const list = page.locator('.detail-split-list')
  await expect(list).toBeHidden()
  await expect(list).toHaveAttribute('hidden', '')
  // Hidden content is neither focusable nor exposed: no tariff row button is reachable by Tab.
  const session = await page.context().newCDPSession(page)
  const { nodes } = await session.send('Accessibility.getFullAXTree')
  await session.detach()
  expect(nodes.filter(node => !node.ignored && node.role?.value === 'columnheader')).toHaveLength(0)
  const reached = new Set<string>()
  for (let i = 0; i < 40; i++) {
    await page.keyboard.press('Tab')
    reached.add(await page.evaluate(() => document.activeElement?.closest('.detail-split-list') ? 'list' : 'other'))
  }
  expect(reached.has('list')).toBe(false)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await pane.getByRole('button', { name: 'Close', exact: true }).click()
  await expect(pane).toBeHidden()
  await expect(list).toBeVisible()
  await expect(page).not.toHaveURL(/tariff=/)
})

test('the pane is not modal: no inert, no scroll lock, no focus trap, and Escape and Cancel put focus back', async ({ page }) => {
  await tariffs(page, [grid])
  await page.goto('/tariffs?tariff=42%3AGrid')
  const pane = page.locator('.detail-pane')
  await expect(pane).toBeVisible()
  await expect(page.locator('.detail-split')).toHaveAttribute('data-layout', 'wide')
  expect(await page.locator('[inert]').count()).toBe(0)
  expect(await pane.getAttribute('aria-modal')).toBeNull()
  expect(await page.evaluate(() => getComputedStyle(document.body).overflow)).not.toBe('hidden')
  // Tab leaves the pane in both directions instead of cycling inside it.
  const leftPane = new Set<boolean>()
  for (let i = 0; i < 60; i++) {
    await page.keyboard.press('Tab')
    leftPane.add(await page.evaluate(() => !document.activeElement?.closest('.detail-pane')))
  }
  expect(leftPane.has(true)).toBe(true)

  const rename = pane.getByRole('button', { name: 'Rename', exact: true })
  await rename.focus()
  await page.keyboard.press('Enter')
  const field = pane.getByRole('textbox').first()
  // An untouched form: Escape returns to viewing (the pane stays) and focus goes back to Rename.
  await page.keyboard.press('Escape')
  await expect(pane.getByRole('textbox')).toHaveCount(0)
  await expect(pane).toBeVisible()
  await expect(rename).toBeFocused()
  // Cancel does the same.
  await rename.click()
  await pane.getByRole('button', { name: 'Cancel', exact: true }).click()
  await expect(pane.getByRole('textbox')).toHaveCount(0)
  await expect(rename).toBeFocused()
  // A dirty form is guarded: Escape asks, keeping the draft; discarding returns to viewing; a second Escape closes the pane.
  await rename.click()
  await field.fill('Grid renamed')
  // The form reports its draft to the guard one render after the input; a person is never quicker than that.
  await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))))
  await page.keyboard.press('Escape')
  const guard = page.getByRole('alertdialog').or(page.getByRole('dialog')).filter({ hasText: 'Discard changes?' })
  await expect(guard).toBeVisible()
  await guard.getByRole('button', { name: 'Keep editing' }).click()
  await expect(field).toHaveValue('Grid renamed')
  await expect(pane).toBeVisible()
  await field.press('Escape')
  await guard.getByRole('button', { name: 'Discard' }).click()
  await expect(pane.getByRole('textbox')).toHaveCount(0)
  await expect(rename).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(pane).toBeHidden()
  await expect(page).not.toHaveURL(/tariff=/)
})
