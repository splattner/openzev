import { expect, test, type Page } from '@playwright/test'
import { apiErrors, mockApi } from './page-anatomy-fixtures'
import type { EmailLog } from '../src/types/api'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })
test.afterEach(({ page }) => expect(apiErrors.get(page) ?? []).toEqual([]))

const context = 'period_start=2026-09-01&period_end=2026-09-30&keep=1'
const failed: EmailLog = {
  id: 'log', invoice: '1', recipient: 'anna@example.test', subject: 'Invoice R-1',
  status: 'failed', created_at: '2026-09-30T10:00:00Z', error_message: 'SMTP delivery refused',
}

async function openHistory(page: Page, access: 'manager' | 'viewer' | 'disabled') {
  const invoice = {
    id: '1', invoice_number: 'R-1', zev: '42', zev_name: 'Review ZEV', participant: 'p1', participant_name: 'Anna',
    period_start: '2026-09-04', period_end: '2026-09-30', status: 'approved', total_chf: '123.45',
    pdf_url: access === 'viewer' ? null : '/stored.pdf', pdf_status: 'ready' as const, allowed_actions: [],
    last_email_status: failed.status, last_email_log_id: failed.id,
  }
  const logs = [failed]
  await mockApi(page, {
    populated: true, role: access === 'viewer' ? 'viewer' : 'manager',
    zevs: [{ id: '42', name: 'Review ZEV', disabled_at: access === 'disabled' ? '2026-10-01T00:00:00Z' : null }],
    invoices: [invoice, { ...invoice, id: '2', invoice_number: 'R-2' }],
    periodRows: [{
      participant_id: 'p1', participant_name: 'Anna', participant_email: failed.recipient,
      participant_kind: 'person', participant_name_addition: '', participant_valid_from: '2026-01-01',
      participant_valid_to: null, party_id: 'party-1', metering_point_labels: [],
      invoice: { ...invoice, email_logs: logs }, generation_eligibility: null, metering_data_complete: true,
      metering_points_total: 1, metering_points_with_data: 1, missing_meter_ids: [],
    }],
  })
  if (access === 'manager') await page.goto('/billing/invoices?' + context)
  await page.goto('/billing/invoices?' + context + '#period')
  const direct = access === 'viewer'
  const opener = page.locator('.invoice-row-actions').getByRole('button', { name: direct ? 'View email history' : 'More', exact: true })
  const dialog = page.getByRole('dialog')
  const open = async () => {
    await opener.click()
    if (!direct) await page.getByRole('menuitem', { name: 'View email history' }).click()
    await expect(dialog).toContainText(failed.error_message!)
    await expect(dialog.getByRole('button', { name: 'Retry' })).toHaveCount(0)
  }
  await open()
  await page.route('**/api/v1/invoices/invoices/1/', route => route.fulfill({ json: { ...invoice, email_logs: logs } }))
  return { invoice, logs, dialog, opener, open }
}

test('a manager can inspect an invoice, retry once and watch delivery finish', async ({ page }) => {
  await page.setViewportSize({ width: 400, height: 900 })
  const { invoice, logs, dialog, opener, open } = await openHistory(page, 'manager')
  await expect(page.locator('.invoice-rows thead th')).toHaveCount(4)
  await page.keyboard.press('Escape')
  await expect(opener).toBeFocused()
  await open()
  expect(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
  await dialog.getByRole('link', { name: 'Go to Emails' }).click()
  await expect(page).toHaveURL('/billing/emails?' + context + '&invoice_id=1#period')
  const table = page.locator('.billing-workflow-table')
  await expect(table.locator('tbody tr')).toHaveCount(1)
  await table.getByRole('button', { name: 'View history' }).click()
  await page.route('**/api/v1/invoices/invoices/1/retry-email/log/', route => route.fulfill({ json: { detail: 'Queued' } }))
  const retry = dialog.getByRole('button', { name: 'Retry', exact: true })
  await retry.click()
  await expect(table).toContainText('Pending')
  await expect(retry).toHaveCount(0)
  invoice.last_email_log_id = 'sent'
  invoice.last_email_status = 'sent'
  logs.unshift({ ...failed, id: 'sent', status: 'sent', error_message: '', created_at: '2026-09-30T10:05:00Z' })
  await expect(dialog.locator('.badge')).toHaveText(['Sent', 'Failed'])
  await expect(retry).toHaveCount(0)
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Clear invoice filter' }).click()
  await expect(table.locator('tbody tr')).toHaveCount(2)
  await page.getByRole('tab', { name: 'Invoices', exact: true }).click()
  await expect(page).toHaveURL('/billing/invoices?' + context + '#period')
  await page.goBack()
  await expect(page).toHaveURL('/billing/invoices?' + context)
})

for (const access of ['viewer', 'disabled'] as const) {
  test('both histories stay read-only for ' + access, async ({ page }) => {
    const { dialog } = await openHistory(page, access)
    await dialog.getByRole('link', { name: 'Go to Emails' }).click()
    await page.getByRole('button', { name: 'View history' }).click()
    await expect(dialog).toContainText(failed.recipient)
    await expect(page.getByRole('button', { name: 'Retry' })).toHaveCount(0)
  })
}
