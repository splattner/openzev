import { expect, test, type Page } from '@playwright/test'
import { apiErrors, mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

const preview = {
  confirmation: 'signed', interval_minutes: 30, rows_total: 1, errors: [], missing_meter_ids: [],
  // Single rows have no sort buttons to bring the last column into view.
  preview_rows: [{ row: 2, meter_id: 'M1', metering_point_exists: true, timestamp: '2026-01-01T00:00:00Z', directions: ['in'], existing_data: false }],
  summary: { existing_metering_points: 1, missing_metering_points: 0, rows_previewed: 1, rows_skipped_existing: 0 },
  samples: [{ row: 2, meter_id: 'M1', timestamp: '2026-01-01T00:00:00Z', direction: 'in', source: '4', unit: 'average_kw', energy_kwh: '2.0000' }],
  total_kwh: { in: '2.0000', out: '0.0000' }, change_kwh: { in: '2.0000', out: '0.0000' },
}

async function configurePower(page: Page, daily = false) {
  await mockApi(page, { role: 'manager', preferred: '42', populated: true })
  await page.route('**/metering/import/detect-csv/', route => route.fulfill({ json: {
    detected: true, undetected: [], unit_hint: 'kw', settings: {
      has_header: true, delimiter: ',', format_profile: daily ? 'daily_15min' : 'standard', timestamp_format: '',
      timestamp_timezone: 'Europe/Zurich', interval_minutes: 30, values_count: daily ? 48 : 96,
      column_map: { meter_id: 'meter_id', timestamp: 'timestamp', energy_kwh: daily ? null : 'Average [kW]', direction: null, energy_start: daily ? '00:00' : null },
    },
  } }))
  await page.goto('/metering/imports')
  await page.getByRole('button', { name: 'New Import' }).click()
  await page.locator('input[type=file]').setInputFiles(Array.from({ length: daily ? 2 : 1 }, (_, index) => ({
    name: 'power.csv', mimeType: 'text/csv',
    buffer: Buffer.from(daily
      ? `meter_id,timestamp,00:00,00:30\nM${index + 1},2026-01-01,4,3\n`
      : 'meter_id,timestamp,Average [kW]\nM1,2026-01-01 01:00,4\n'),
  })))
  await page.getByRole('button', { name: /Next: Config/ }).click()
  await expect(page.getByText(/kW detected/)).toBeVisible()
  const units = page.locator('.import-units select')
  await expect(units.first()).toHaveValue('')
  await expect(page.getByRole('button', { name: 'Start import' })).toBeDisabled()
  for (const unit of await units.all()) await unit.selectOption('average_kw')
  if (!daily) await page.getByText('30 minutes', { exact: true }).first().click()
  return page.getByRole('dialog')
}

test('loading a preview blocks repeat activation and respects a move to Back', async ({ page }) => {
  await page.emulateMedia({ forcedColors: 'active' })
  const dialog = await configurePower(page)
  const pending = Promise.withResolvers<void>()
  let requests = 0
  await page.route('**/metering/import/preview-csv/', async route => {
    requests++
    await pending.promise
    await route.fulfill({ json: preview })
  })
  await dialog.getByRole('button', { name: 'Load Preview' }).press('Enter')
  await page.keyboard.press('Enter')
  const loading = dialog.getByRole('button', { name: /Loading preview/ })
  await expect(loading).toBeFocused()
  await expect(loading).toHaveAttribute('aria-disabled', 'true')
  await expect(loading).not.toHaveAttribute('disabled')
  await page.keyboard.press('Enter')
  await page.keyboard.press('Tab')
  const back = dialog.getByRole('button', { name: 'Back', exact: true })
  await expect(back).toBeFocused()
  pending.resolve()
  await expect(dialog.getByRole('region', { name: 'Preview · power.csv' })).toBeVisible()
  await expect(back).toBeFocused()
  expect(requests).toBe(1)
  expect(apiErrors.get(page)).toEqual([])
})

for (const width of [1440, 400, 320]) {
  for (const daily of [false, true]) {
    test(`keyboard reaches the last ${daily ? 'daily profile' : 'standard'} preview column at ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 })
      const dialog = await configurePower(page, daily)
      await page.route('**/metering/import/preview-csv/', route => route.fulfill({ json: daily ? preview : {
        ...preview, timestamp_position: 'start', preview_rows: [{ ...preview.preview_rows[0], interval_start: '2026-01-01T00:00:00Z' }],
      } }))
      const load = dialog.getByRole('button', { name: 'Load Preview' })
      await load.press('Enter')
      const start = dialog.getByRole('button', { name: 'Start import' })
      await expect(start).toBeEnabled()
      await expect(load).toBeFocused()
      await expect(dialog).toBeInViewport({ ratio: 1 })
      expect(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
      if (width === 1440) await expect(dialog).toHaveCSS('width', '1080px')
      for (const file of daily ? ['power.csv (1)', 'power.csv (2)'] : ['power.csv']) {
        if (daily) await expect(dialog.getByText(file, { exact: true })).toBeVisible()
        await page.keyboard.press('Tab')
        const region = dialog.getByRole('region', { name: `Preview · ${file}`, exact: true })
        await expect(region).toBeFocused()
        await expect(region).toHaveCSS('outline-style', 'solid')
        await expect.poll(() => region.evaluate(el => {
          const style = getComputedStyle(el)
          const ring = parseFloat(style.outlineWidth) + parseFloat(style.outlineOffset)
          return el.getBoundingClientRect().bottom + ring <= el.closest('[role="dialog"]')!.getBoundingClientRect().bottom
        })).toBe(true)
        await expect(region.getByRole('columnheader')).toHaveCount(daily ? 6 : 7)
        if (!daily) await expect(region.getByRole('columnheader', { name: 'Interval (Swiss time)' })).toBeVisible()
        if (width === 1440) {
          expect(await region.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
        } else {
          for (let i = 0; i < 20; i++) await page.keyboard.press('ArrowRight')
        }
        // A fractional table border can extend half a pixel beyond the scrollport.
        await expect(region.getByRole('columnheader', { name: 'Existing data' })).toBeInViewport({ ratio: 0.99 })
        await expect(region.getByRole('cell', { name: 'No', exact: true })).toBeInViewport({ ratio: 0.99 })
      }
      await page.keyboard.press('Tab')
      await expect(dialog.getByRole('button', { name: 'Back', exact: true })).toBeFocused()
      expect(apiErrors.get(page)).toEqual([])
    })
  }
}

test('confirmed power units show the conversion until edited', async ({ page }) => {
  const dialog = await configurePower(page)
  await page.route('**/metering/import/preview-csv/', route => route.fulfill({ json: preview }))
  await dialog.getByRole('button', { name: 'Load Preview' }).click()
  await expect(page.getByText(/M1 · Consumption · .*4 kW \(interval average\) · 30 min → 2 kWh/)).toBeVisible()
  await expect(page.getByText(/01:00 GMT\+01:00/)).toBeVisible()
  const start = dialog.getByRole('button', { name: 'Start import' })
  await expect(start).toBeEnabled()
  await dialog.locator('.import-units select').selectOption('interval_kwh')
  await expect(start).toBeDisabled()
  await expect(dialog.getByRole('region', { name: 'Preview · power.csv' })).toHaveCount(0)
  expect(apiErrors.get(page)).toEqual([])
})

for (const { minutes, unit, hint, label } of [
  { minutes: 30, unit: 'average_kw', hint: 'kw', label: 'kW (interval average) · 30 min' },
  { minutes: 1440, unit: 'interval_kwh', hint: 'kwh', label: 'kWh per interval · 1 day' },
]) {
  test(`reopening an import shows ${unit} in protocol detail`, async ({ page }) => {
    await mockApi(page, { role: 'manager', preferred: '42' })
    const log = {
      id: 'unit-log', zev: '42', source: 'csv', filename: 'meter.csv', created_at: '2026-03-30T00:00:00Z',
      rows_total: 1, rows_imported: 1, rows_skipped: 0, errors: [], warnings: [],
    }
    await page.route('**/metering/import-logs/', route => route.fulfill({ json: {
      count: 1, next: null, previous: null, results: [log],
    } }))
    await page.route('**/metering/import-logs/unit-log/', route => route.fulfill({ json: {
      ...log, reading_changes: [], csv_decision: {
        interval_minutes: minutes, series: [{ key: 'm/in', meter_id: 'M1', direction: 'in', unit, header_unit: hint }],
      },
    } }))
    await page.goto('/metering/imports?import=unit-log')
    await expect(page.getByText('Source units', { exact: true })).toBeVisible()
    await expect(page.getByText(`M1 · Consumption · ${label}`)).toBeVisible()
    expect(apiErrors.get(page)).toEqual([])
  })
}
