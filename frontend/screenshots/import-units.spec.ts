import { expect, test } from '@playwright/test'
import { apiErrors, mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

for (const width of [1440, 400]) {
  test(`power suggestions need confirmation and edits invalidate the preview at ${width}px`, async ({ page }) => {
    await mockApi(page, { role: 'manager', preferred: '42', populated: true })
    await page.setViewportSize({ width, height: 900 })
    await page.route('**/metering/import/detect-csv/', route => route.fulfill({ json: {
      detected: true, undetected: [], unit_hint: 'kw', settings: {
        has_header: true, delimiter: ',', format_profile: 'standard', timestamp_format: '',
        timestamp_timezone: 'Europe/Zurich', interval_minutes: 30, values_count: 96,
        column_map: { meter_id: 'meter_id', timestamp: 'timestamp', energy_kwh: 'Average [kW]', direction: null, energy_start: null },
      },
    } }))
    await page.route('**/metering/import/preview-csv/', route => route.fulfill({ json: {
      confirmation: 'signed', interval_minutes: 30, rows_total: 1, preview_rows: [], errors: [], missing_meter_ids: [],
      summary: { existing_metering_points: 1, missing_metering_points: 0, rows_previewed: 1, rows_skipped_existing: 0 },
      samples: [{ row: 2, meter_id: 'M1', timestamp: '2026-01-01T00:00:00Z', direction: 'in', source: '4', unit: 'average_kw', energy_kwh: '2.0000' }],
      total_kwh: { in: '2.0000', out: '0.0000' }, change_kwh: { in: '2.0000', out: '0.0000' },
    } }))
    await page.goto('/metering/imports')
    await page.getByRole('button', { name: 'New Import' }).first().click()
    await page.locator('input[type=file]').setInputFiles({
      name: 'power.csv', mimeType: 'text/csv',
      buffer: Buffer.from('meter_id,timestamp,Average [kW]\nM1,2026-01-01 01:00,4\n'),
    })
    await page.getByRole('button', { name: /Next: Config/ }).click()
    await expect(page.getByText(/kW detected/)).toBeVisible()
    const unit = page.locator('.import-units select')
    const start = page.getByRole('button', { name: 'Start import' })
    await expect(unit).toHaveValue('')
    await expect(start).toBeDisabled()
    await unit.selectOption('average_kw')
    await page.getByText('30 minutes', { exact: true }).first().click()
    await page.getByRole('button', { name: 'Load Preview' }).click()
    await expect(page.getByText(/M1 · Consumption · .*4 kW \(interval average\) · 30 min → 2 kWh/)).toBeVisible()
    await expect(page.getByText(/01:00 GMT\+01:00/)).toBeVisible()
    await expect(start).toBeEnabled()
    await unit.selectOption('interval_kwh')
    await expect(start).toBeDisabled()
    expect(apiErrors.get(page)).toEqual([])
  })
}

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
