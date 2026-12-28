/**
 * Automated screenshot generation for user-guide documentation.
 *
 * Run:
 *   cd frontend
 *   npm run screenshots
 *
 * Screenshots are saved to: docs/user-guide/screenshots/ as 256-colour PNGs
 *
 * Environment variables:
 *   SCREENSHOT_BASE_URL  – default http://localhost:8080
 *   SCREENSHOT_USER      – default "admin"
 *   SCREENSHOT_PASSWORD  – default "admin1234"
 */
import { test, expect, type Page } from '@playwright/test'
import path from 'path'
import { fileURLToPath } from 'url'
import { BFE_RMP_URLS } from '../src/features/tariffs/dynamicSources'
import type {
  BankImport, BankTransaction, DynamicTariffSource, MeteringPoint, TariffSeries, ZevAccessGrant,
} from '../src/types/api'
import {
  assertPdfLoaded,
  collectBrowserErrors,
  closePdfSidebar,
  findDemoInvoice,
  getAdminToken,
  goToPreviousPeriod,
  hideScrollbarGutter,
  impersonateDemoParticipant,
  navigateTo,
  pinDemoZev,
  quantizePng,
  resetHover,
  resolveDemoZevId,
  screenshotFull as captureFull,
  screenshotViewport as captureViewport,
  API_BASE,
  DEMO_ZEV_NAME,
  MISSING_DEMO_ZEV,
  SECOND_DEMO_ZEV_NAME,
} from './helpers'

const DEMO_ZEV_NAMES = [DEMO_ZEV_NAME, SECOND_DEMO_ZEV_NAME]


const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const SCREENSHOT_DIR = path.resolve(__dirname, '../../docs/user-guide/screenshots')

const screenshotFull = async (page: Page, name: string) => {
  await captureFull(page, SCREENSHOT_DIR, name)
  await quantizePng(path.join(SCREENSHOT_DIR, `${name}.png`))
}
const screenshotViewport = async (page: Page, name: string) => {
  await captureViewport(page, SCREENSHOT_DIR, name)
  await quantizePng(path.join(SCREENSHOT_DIR, `${name}.png`))
}

/**
 * Capture the invoice detail page from the top down to the bottom of `lastCard`,
 * without the sidebar. For a page whose subject is a card above the embedded
 * document, which a full-page capture would bury under a PDF viewer.
 */
async function screenshotAbovePdf(page: Page, name: string, lastCard: string) {
  await expect(page.locator('.skeleton-block:visible')).toHaveCount(0, { timeout: 30_000 })
  await resetHover(page)
  const box = await page.locator(lastCard).boundingBox()
  expect(box, `${lastCard} is not on the page`).toBeTruthy()
  const viewport = page.viewportSize()!
  const contentLeft = await page.locator('.content').evaluate(element => Math.round(element.getBoundingClientRect().left))
  const height = Math.ceil(box!.y + box!.height) + 12
  expect(height, `${name}: card ends below the viewport`).toBeLessThanOrEqual(viewport.height)
  const file = path.join(SCREENSHOT_DIR, `${name}.png`)
  await page.screenshot({ path: file, clip: { x: contentLeft, y: 0, width: viewport.width - contentLeft, height } })
  await quantizePng(file)
}

// Read-only guide fixture. Show the same agency on both screens without granting demo logins any rights.
async function showTeam(page: Page) {
  const zev = await resolveDemoZevId(page)
  const id = '32ceb51a-3c36-49bc-9470-4e0c02c9942a'
  const name = 'Verwaltung Sonnenhof'
  const grant = { role: 'viewer', valid_from: '2026-01-01', valid_to: null }
  const members = ['lea', 'nils'].map((person, index) => ({
    id: String(index), role: index ? 'member' : 'admin', active: true,
    user: { id: 9900 + index, first_name: '', last_name: '', email: `${person}@verwaltung.example`, pending_invitation: false },
  }))
  await page.route('**/api/v1/zev/teams/', route => route.fulfill({ json: [{
    id, name, can_edit: true, members,
    communities: [{ offer: null, zev, name: DEMO_ZEV_NAME, is_disabled: false, grant, links: [] }],
  }] }))
  await page.route(`**/api/v1/zev/zevs/${zev}/team-offers/`, route => route.fulfill({ json: [] }))
  await page.route(url => url.pathname === `/api/v1/zev/zevs/${zev}/access/`, async route => {
    const response = await route.fetch()
    const grants = await response.json() as ZevAccessGrant[]
    await route.fulfill({ response, json: [...grants.filter(row => !row.team), {
      ...grant, zev, id: 'demo-grant', user: null, source: 'grant', is_active: true,
      team: { id, name, members: members.map(member => member.user) },
    }] })
  })
}

/** One page of a list endpoint, whatever its query. */
const mockList = (page: Page, endpoint: string, results: unknown[]) =>
  page.route(url => url.pathname === `/api/v1/invoices/${endpoint}/`, route => route.fulfill({
    json: { count: results.length, next: null, previous: null, results },
  }))

/** Payments of an imported bank file. The demo invoices have none that need a decision. */
async function showBankPayments(page: Page, zev: string) {
  const payment = (values: Partial<BankTransaction>): BankTransaction => ({
    id: values.debtor_name!, zev, booked_on: '2026-11-05', amount: values.remaining!,
    currency: 'CHF', is_reversal: false, remaining: '', reference: '', debtor_name: '', remittance: '', status: 'open',
    reason: 'no_reference', note: '', payments: [], invoice_number: null, resolved_by_name: null,
    created_at: '2026-11-06T08:00:00Z', ...values,
  })
  const bankImport: BankImport = {
    id: 'demo-import', zev, file_name: 'camt.054_20261105.xml',
    booked_count: 9, review_count: 3, reversed_count: 0, duplicate_count: 0, skipped_count: 2,
    created_by_name: 'Paula Producer', created_at: '2026-11-06T08:00:00Z',
  }
  await mockList(page, 'bank-imports', [bankImport])
  await mockList(page, 'bank-transactions', [
    payment({ debtor_name: 'Anna Consumer', remaining: '285.68', remittance: 'Rechnung OZV-00026' }),
    payment({ debtor_name: 'Ben Consumer', amount: '260.14', remaining: '4.25', reason: 'overpaid',
      payments: [{ invoice_id: 'demo-invoice', invoice_number: 'OZV-00027', amount_chf: '255.89' }] }),
    payment({ debtor_name: 'Garage Muster GmbH', remaining: '80.00', remittance: 'Miete Einstellplatz November' }),
  ])
}

const DEMO_DYNAMIC_TARIFF = 'Netznutzung dynamisch'
const SEED_HINT = 'run `manage.py seed_demo` with its default end date before capturing screenshots'

/** Fail early when the seeded dynamic tariff or its prices are missing. */
async function requireDemoDynamicSource(page: Page): Promise<DynamicTariffSource> {
  const headers = { Authorization: `Bearer ${await getAdminToken(page)}` }
  const zevId = await resolveDemoZevId(page)
  const response = await page.request.get(`${API_BASE}/tariffs/tariffs/series/?zev_id=${zevId}`, { headers })
  expect(response.ok(), `Tariff series request failed (${response.status()})`).toBe(true)
  const series = await response.json() as TariffSeries[]
  const tariff = series.find(row => row.name === DEMO_DYNAMIC_TARIFF)?.versions[0]
  expect(tariff?.dynamic_source, `Dynamic demo tariff missing — ${SEED_HINT}`).toBeTruthy()
  const sourceResponse = await page.request.get(`${API_BASE}/tariffs/dynamic-sources/${tariff!.dynamic_source}/`, { headers })
  expect(sourceResponse.ok(), `Dynamic source request failed (${sourceResponse.status()})`).toBe(true)
  const source = await sourceResponse.json() as DynamicTariffSource
  expect(source.point_count, `Dynamic demo prices missing — ${SEED_HINT}`).toBeGreaterThan(0)
  return source
}

// Captures share the setup login and must leave each other's data intact. Put shared fixtures in
// capture.setup.ts.

// Keep this outside the authenticated suite: its beforeEach pins the demo ZEV.
test.describe('Unauthenticated Screenshots', () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test('01-login', async ({ page }) => {
    await navigateTo(page, '/login')
    const cookies = await page.context().cookies(API_BASE)
    expect(cookies.some(cookie => cookie.name === 'openzev_access'),
      'Login capture must stay signed out').toBe(false)
    await page.waitForSelector('form')
    await screenshotFull(page, '01-login')
  })
})

test.describe('User Guide Screenshots', () => {
  test.beforeEach(async ({ page }) => {
    expect(await pinDemoZev(page), MISSING_DEMO_ZEV).toBe(true)
  })

  test('02-dashboard', async ({ page }) => {
    await navigateTo(page, '/')
    await page.waitForSelector('#billing-periods', { timeout: 15_000 })
    await screenshotFull(page, '02-dashboard')
  })

  test('02d-dashboard-completed-checks', async ({ page }) => {
    await navigateTo(page, '/')
    const checks = page.locator('.overview-period-verified').first()
    const metering = checks.getByText('Messdaten', { exact: true })
    await expect(checks).toBeVisible()
    await expect(checks).not.toHaveAttribute('open')
    await expect(metering).toBeHidden()
    await checks.locator('summary').click()
    await expect(metering).toBeVisible()
    await screenshotFull(page, '02d-dashboard-completed-checks')
  })

  test('02e-grid-balance', async ({ page }) => {
    // Show the guide's 10 − 6 versus 6 kWh example without changing demo readings.
    const date = '2026-01-01'
    const total = {
      expected: 96, matched: 96, missing_boundary: 0, missing_internal: 0, invalid: 0, estimated: 0,
      import_kwh: '6', export_kwh: '0', consumption_kwh: '10', production_kwh: '6',
      residual_kwh: '2', absolute_residual_kwh: '2', deviation_pct: '33.3333', warning: true,
    }
    await page.route('**/metering/zevs/*/grid-balance/**', route => route.fulfill({ json: {
      threshold_pct: '2', minimum_kwh: '1', total, internal: { consumption_kwh: '10', production_kwh: '6' },
      days: [{ ...total, date, meter_ids: ['CH123'], missing_meter_ids: [], invalid_meter_ids: [], missing_directions: {}, first_grid_gap: null }],
    } }))
    await navigateTo(page, `/dashboard?tab=grid-balance&period_start=${date}&period_end=${date}`)
    await expect(page.locator('.grid-day')).toBeVisible()
    await screenshotViewport(page, '02e-grid-balance')
  })

  test('02c-energy-balance', async ({ page }) => {
    await navigateTo(page, '/dashboard')
    await page.waitForSelector('.period-selector', { timeout: 10_000 })
    await Promise.all([
      page.waitForResponse(response => response.url().includes('/dashboard-summary/') && response.ok()),
      goToPreviousPeriod(page),
    ])
    await page.waitForSelector('.sankey-participant-label', { timeout: 15_000 })
    await screenshotFull(page, '02c-energy-balance')
  })

  test('02e-analysis', async ({ page }) => {
    await navigateTo(page, '/dashboard?tab=analysis')
    await expect(page.locator('.analysis-summary')).toBeVisible()
    await expect(page.getByRole('grid')).toBeVisible()
    await screenshotFull(page, '02e-analysis')
  })

  async function openParticipantDashboard(page: Page, route: string) {
    await impersonateDemoParticipant(page)
    await navigateTo(page, route)
    await hideScrollbarGutter(page)
  }

  test('02b-participant-dashboard', async ({ page }) => {
    await openParticipantDashboard(page, '/')
    await page.waitForSelector('.card, .stat-card', { timeout: 10_000 })
    await Promise.all([
      page.waitForResponse(response => response.url().includes('/dashboard-summary/') && response.ok()),
      goToPreviousPeriod(page),
    ])
    await page.waitForSelector('.sankey-participant-label', { timeout: 15_000 })
    await screenshotFull(page, '02b-participant-dashboard')
  })

  async function chooseSavingsPrice(page: Page, preferH4 = false) {
    await page.locator('[name=extra_local_pct]').waitFor()
    const picker = page.getByRole('combobox', { name: 'Preis ohne ZEV', exact: true })
    if (await picker.count()) {
      await picker.click()
      const h4 = page.getByRole('option', { name: /H4 ·/ })
      if (preferH4 && await h4.count()) {
        await h4.click()
        return
      }
      await page.getByRole('option', { name: 'Eigener Preis' }).click()
    }
    await page.getByRole('spinbutton', { name: /Netzpreis ohne ZEV/ }).fill('0.32')
  }

  test('02f-participant-savings', async ({ page }) => {
    const errors = collectBrowserErrors(page)
    await openParticipantDashboard(page, '/dashboard?tab=savings')
    await chooseSavingsPrice(page)
    await page.getByRole('button', { name: 'Ersparnis schätzen' }).click()
    const costs = page.getByRole('table', { name: 'Geschätzte Stromkosten in CHF' })
    await expect(costs.locator('tbody tr')).toHaveCount(3)
    await expect(costs.getByRole('columnheader', { name: 'Zusätzlich gespart' })).toBeVisible()
    await expect(page.getByText('Mit 20 Prozentpunkten mehr lokalem Strom', { exact: true })).toBeVisible()
    await screenshotFull(page, '02f-participant-savings')
    expect(errors).toEqual([])
  })

  test('02g-managed-savings', async ({ page }) => {
    const errors = collectBrowserErrors(page)
    await navigateTo(page, '/dashboard?tab=savings')
    const participant = page.locator('select[name=participant_id]')
    const ben = participant.locator('option').filter({ hasText: /Ben Consumer/ })
    await expect(ben).toHaveCount(2)
    const flat = ben.filter({ hasText: /Wohnung 2|Apartment 2/ })
    await participant.selectOption({ label: await flat.innerText() })
    await chooseSavingsPrice(page, true)
    await page.getByRole('button', { name: 'Ersparnis schätzen' }).click()
    await expect(page.getByRole('table', { name: 'Geschätzte Stromkosten in CHF' })).toBeVisible()
    await expect(page.getByText('Wert des PV-Eigenverbrauchs')).toHaveCount(0)
    await hideScrollbarGutter(page)
    await screenshotFull(page, '02g-managed-savings')
    expect(errors).toEqual([])
  })

  test('03-participants', async ({ page }) => {
    await navigateTo(page, '/participants')
    await page.getByRole('button', { name: /Anna Consumer.*Zuweisungen und Verträge anzeigen/ }).click()
    await expect(page.getByRole('heading', { name: 'Ausgestellte Verträge' })).toBeVisible()
    await page.getByRole('heading', { name: 'Teilnehmer', exact: true }).click()
    await screenshotFull(page, '03-participants')
  })

  // 03b — Participant create form with the allocation weight filled in, so
  // the guide can show how a weighted cost split is entered. Weight 2 is what
  // seed_demo gives most flats.
  test('03b-participant-allocation-weight', async ({ page }) => {
    await navigateTo(page, '/participants')
    await page.waitForSelector('table, .card', { timeout: 10_000 })

    await page
      .getByRole('button', {
        name: /new participant|neuer teilnehmer|nouveau participant|nuovo partecipante/i,
      })
      .click()
    // The modal is up once its footer button is reachable; waiting on the
    // overlay's inline z-index would tie the test to the modal's styling.
    const createButton = page.getByRole('button', { name: /create|erstellen|créer|creare/i })
    await createButton.waitFor({ timeout: 5_000 })

    // The weight input sits inside its label, so it is reachable by the
    // translated label text instead of being "the only numeric input".
    await page
      .getByLabel(/allocation weight|zuteilungsgewicht|attribution|allocazione/i)
      .fill('2')
    // Scroll to the modal's footer so the weight field, its hint text and the
    // action buttons share the frame instead of the field hugging the edge.
    await createButton.scrollIntoViewIfNeeded()
    await page.waitForTimeout(300)
    await screenshotViewport(page, '03b-participant-allocation-weight')
  })

  // 03c — The participant form for an organisation: the type switch, the
  // organisation name and the contact person, and the second name line.
  test('03c-participant-organisation', async ({ page }) => {
    await navigateTo(page, '/participants')
    await page.waitForSelector('table, .card', { timeout: 10_000 })
    await page
      .getByRole('button', {
        name: /new participant|neuer teilnehmer|nouveau participant|nuovo partecipante/i,
      })
      .click()
    await page.locator('select:has(option[value="organisation"])').selectOption('organisation')
    await page.locator('input[name="organisation_name"]').fill('Bäckerei Muster GmbH')
    await page.locator('input[name="first_name"]').fill('Lea')
    await page.locator('input[name="last_name"]').fill('Muster')
    await page.locator('input[name="name_addition"]').fill('Filiale Aarestrasse')
    await page.waitForTimeout(300)
    await screenshotViewport(page, '03c-participant-organisation')
  })

  test('04-metering-points', async ({ page }) => {
    await navigateTo(page, '/metering-points')
    await page.waitForSelector('table, .card', { timeout: 10_000 })
    await expect(page.locator('.metering-history-link').first()).toBeVisible()
    await expect(page.locator('.metering-point-quality .issue-text').first()).toBeVisible()
    await screenshotFull(page, '04-metering-points')
  })

  test('04c-metering-point-inactive', async ({ page }) => {
    // Keep the seeded inventory intact for the other captures.
    await page.route(url => url.pathname === '/api/v1/zev/metering-points/', async route => {
      const response = await route.fetch()
      const body = await response.json() as { results: MeteringPoint[] }
      body.results = body.results.map(point => point.meter_id === 'CH-DEMO-CONS-0003'
        ? { ...point, is_active: false } : point)
      await route.fulfill({ response, json: body })
    })
    await navigateTo(page, '/metering-points')
    const row = page.locator('.metering-point-row.is-inactive')
    await expect(row).toHaveCount(1)
    await expect(row.locator('.metering-point-id > .badge-neutral')).toHaveText('Inaktiv')
    await expect(row.locator('.badge')).toHaveCount(1)
    await screenshotFull(page, '04c-metering-point-inactive')
  })

  // 04b — Metering Points with Assign Participant modal, captured against the
  // seeded unassigned metering point (CH-DEMO-CONS-0003) — no fixture needed.
  test('04b-metering-points-assign', async ({ page }) => {
    await navigateTo(page, '/metering-points')
    await page.waitForSelector('.metering-point-card, table, .card', { timeout: 10_000 })

    const pointCard = page.locator('.metering-point-card').filter({ hasText: 'CH-DEMO-CONS-0003' }).first()
    await expect(pointCard).toBeVisible({ timeout: 10_000 })

    const assignBtn = pointCard.getByRole('button', {
      name: /assign|zuweisen|assigner|assegna/i,
    })
    await assignBtn.click()

    await page.waitForSelector('div[style*="z-index: 1000"]', { timeout: 5_000 })
    await page.waitForTimeout(500)
    await screenshotViewport(page, '04b-metering-points-assign')
  })

  test('05-metering-data', async ({ page }) => {
    await navigateTo(page, '/metering/chart')
    await page.waitForSelector('.card', { timeout: 10_000 })
    // Select the first metering point that can carry readings — skipping the
    // "whole ZEV total" option (value __zev_total__, see
    // ALL_METERING_POINTS_VALUE in MeteringChartPage.tsx), which is the
    // management default and the first option, and would hide the Raw
    // Readings Table this screenshot is meant to show.
    const mpSelect = page.locator('select').first()
    const options = mpSelect.locator('option')
    await expect(mpSelect.locator('option[value]:not([value=""]):not([value="__zev_total__"])').first(),
      `Demo metering points missing — ${SEED_HINT}`).toBeAttached()
    const count = await options.count()
    for (let i = 0; i < count; i++) {
      const label = await options.nth(i).textContent()
      const value = await options.nth(i).getAttribute('value')
      if (value && value !== '__zev_total__' && label) {
        await mpSelect.selectOption(value)
        await page.waitForTimeout(1000)

        // Step back to the last complete period: the current one holds only the
        // days elapsed so far, which makes for a sparse chart.
        await goToPreviousPeriod(page)

        // Safety net if the seeded window ever moves: keep stepping back until a
        // period with readings is found, so the capture never depends on today.
        const prevPeriod = page.locator('button:has(svg[data-icon="arrow-left"])').first()
        for (let attempt = 0; attempt < 5; attempt++) {
          if (await page.locator('.recharts-wrapper').count()) break
          await prevPeriod.click()
          await page.waitForTimeout(1500)
        }
        break
      }
    }

    await page.waitForSelector('.recharts-wrapper', { timeout: 15_000 })
    await page.waitForTimeout(1000)
    await screenshotFull(page, '05-metering-data')
  })

  test('06-zev-settings', async ({ page }) => {
    await navigateTo(page, '/zev-settings')
    await page.waitForSelector('form, .card', { timeout: 10_000 })
    await screenshotFull(page, '06-zev-settings')
  })

  for (const [name, route] of [
    ['06b-zev-billing-settings', '/zev-settings/billing'],
    ['06d-zev-people', '/zev-settings/people'],
    ['08e-billing-emails', '/billing/emails'],
    ['10b-admin-health', '/admin/health'],
  ]) {
    test(name, async ({ page }) => {
      if (name === '06d-zev-people') await showTeam(page)
      await navigateTo(page, route)
      if (name === '06d-zev-people') {
        await page.locator('.team-card').getByText('2 Mitglieder', { exact: true }).click()
        await expect(page.getByText('lea@verwaltung.example')).toBeVisible()
      }
      await expect(page.locator('[role="tab"][aria-selected="true"]')).toBeVisible()
      await screenshotFull(page, name)
    })
  }

  test('06c-zev-documents-settings', async ({ page }) => {
    await navigateTo(page, '/zev-settings/documents')
    await expect(page.locator('[data-zev-field="email_body_template"] textarea')).toBeVisible()
    await page.locator('[data-zev-field="email_body_template"] button').click()
    await expect(page.locator('[data-zev-field="email_body_template"] .zev-email-default-preview')).toBeVisible()
    await screenshotFull(page, '06c-zev-documents-settings')
  })

  test('06e-zev-export', async ({ page }) => {
    await navigateTo(page, '/zev-settings/export')
    await page.getByRole('button', { name: 'ZEV exportieren', exact: true }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog.getByRole('checkbox').first()).toBeVisible()
    await screenshotViewport(page, '06e-zev-export')
  })

  test('07-tariffs', async ({ page }) => {
    await navigateTo(page, '/tariffs')
    await page.waitForSelector('.tariff-table, .empty-state', { timeout: 10_000 })
    await screenshotFull(page, '07-tariffs')
  })

  // 07b — A tariff's detail pane: the version in force, the scheduled change opened
  // beside it and the history with its price chart (the seed schedules the change).
  test('07b-tariff-versions', async ({ page }) => {
    await navigateTo(page, '/tariffs')
    const row = page.getByRole('button', { name: 'Grid Energy HT/NT', expanded: false }).first()
    await row.waitFor({ timeout: 10_000 })
    await row.click()
    const pane = page.locator('.detail-pane')
    await pane.locator('.tariff-version-toggle').click()
    // Waiting on the chart rather than the history: it renders only for a series
    // with more than one version, so it also asserts the seed still has them.
    await pane.locator('.disclosure > summary').last().click()
    await pane.locator('.tariff-price-history').waitFor({ timeout: 10_000 })
    await page.waitForTimeout(1000)  // let Recharts finish laying out
    await screenshotFull(page, '07b-tariff-versions')
  })

  test('07c-tariff-split-key', async ({ page }) => {
    await navigateTo(page, '/tariffs')
    await page.getByRole('button', { name: 'Neuer Tarif' }).first().click()
    const pane = page.locator('.detail-pane')
    await pane.getByLabel('Name', { exact: true }).fill('Verwaltungskosten')
    await pane.getByLabel('Abrechnungsmodus').selectOption('shared_monthly_fee')
    await pane.locator('input[type="number"]').fill('90')
    await pane.getByLabel('Aufteilungsschlüssel').selectOption('weight')
    await screenshotViewport(page, '07c-tariff-split-key')
  })

  // 07e — The same tariff with the scheduled change folded to its line, the way the
  // pane opens from the list's current row.
  test('07e-tariff-scheduled-change', async ({ page }) => {
    await navigateTo(page, '/tariffs')
    const row = page.getByRole('button', { name: 'Grid Energy HT/NT', expanded: false }).first()
    await row.waitFor({ timeout: 10_000 })
    await row.click()
    const pane = page.locator('.detail-pane')
    await expect(pane.locator('.tariff-version-toggle[aria-expanded="false"]'), `Scheduled change missing — ${SEED_HINT}`).toBeVisible()
    await screenshotFull(page, '07e-tariff-scheduled-change')
  })

  // 07f — The create form with its Bands section: an HT/NT tariff with both bands
  // entered before saving. Nothing is saved.
  test('07f-tariff-create-bands', async ({ page }) => {
    await navigateTo(page, '/tariffs')
    await page.getByRole('button', { name: 'Neuer Tarif' }).first().click()
    const pane = page.locator('.detail-pane')
    await pane.getByLabel('Name', { exact: true }).fill('Netzstrom HT/NT')
    const bands = pane.locator('.tariff-draft-bands')
    for (const [type, price, from, to] of [['high', '0.2850', '06:00', '22:00'], ['low', '0.1950', '22:00', '06:00']]) {
      await bands.getByRole('button', { name: 'Tarifperiode hinzufügen' }).click()
      const editor = bands.locator('.tariff-draft-band-editor')
      await editor.locator('select').first().selectOption(type)
      await editor.locator('input[type="number"]').fill(price)
      // The time fields are 24-hour pickers: type the digits, the hour hands over to the minutes.
      for (const [index, time] of [from, to].entries()) {
        await editor.getByRole('spinbutton', { name: 'Stunde' }).nth(index).click()
        await page.keyboard.type(time.replace(':', ''))
      }
      await editor.getByRole('button', { name: 'Tarifperiode übernehmen' }).click()
    }
    await expect(bands.locator('.tariff-period-row')).toHaveCount(2)
    await screenshotFull(page, '07f-tariff-create-bands')
  })

  test('07d-tariff-dynamic-source', async ({ page }) => {
    await requireDemoDynamicSource(page)
    await navigateTo(page, '/tariffs')
    const row = page.getByRole('button', { name: DEMO_DYNAMIC_TARIFF, expanded: false }).first()
    await row.waitFor({ timeout: 10_000 })
    await row.click()
    const pane = page.locator('.detail-pane')
    await expect(pane.locator('.tariff-source-summary'), `Dynamic source details missing — ${SEED_HINT}`).toContainText('https://')
    await pane.locator('.disclosure > summary', { hasText: 'Abgerufene Intervallpreise' }).click()
    await expect(pane.locator('.data-table tbody tr'), `Fetched prices missing — ${SEED_HINT}`).toHaveCount(12)
    await screenshotFull(page, '07d-tariff-dynamic-source')
  })

  // 07g — The combined price progression (SPEC-2026-tariff-progression): the stepped
  // lines per band, what is missing from them, one day's composition and the fixed fees.
  test('07g-tariff-progression', async ({ page }) => {
    await navigateTo(page, '/tariffs/progression')
    await expect(page.locator('.tariff-progression-chart svg').first(), `Progression chart missing — ${SEED_HINT}`).toBeVisible({ timeout: 15_000 })
    await expect(page.locator('.tariff-progression-composition table')).toBeVisible()
    await screenshotFull(page, '07g-tariff-progression')
  })

  test('07h-tariff-feed-in-premium', async ({ page }) => {
    const errors = collectBrowserErrors(page)
    // The demo has no BFE market prices. Mock only the fields the pickers read.
    const results = [
      { id: 'market', api_version: 'bfe_market_price', tariff_type: 'feed_in', enabled: true, label: 'BFE-Marktpreis',
        url: 'https://example.invalid/market', tariff_name: '' },
      { id: 'pv', api_version: 'bfe_rmp', tariff_type: 'feed_in', enabled: true, label: 'BFE Photovoltaik',
        url: BFE_RMP_URLS.quarterly, tariff_name: 'pv' },
    ] satisfies Pick<DynamicTariffSource, 'id' | 'api_version' | 'tariff_type' | 'enabled' | 'label' | 'url' | 'tariff_name'>[]
    await page.route(url => url.pathname === '/api/v1/tariffs/dynamic-sources/', route => route.fulfill({
      json: { count: results.length, next: null, previous: null, results },
    }))
    await page.clock.setFixedTime(new Date('2027-01-01T12:00:00Z'))
    await page.setViewportSize({ width: 1440, height: 1800 })
    await navigateTo(page, '/tariffs')
    await page.getByRole('button', { name: 'Neuer Tarif' }).first().click()
    const pane = page.locator('.detail-pane')
    await pane.getByLabel('Name', { exact: true }).fill('Einspeisung Photovoltaik')
    await pane.getByLabel('Energietyp').selectOption('feed_in')
    await pane.getByLabel('Vergütungsmodell').selectOption('statutory_premium')
    await pane.getByLabel('Marktpreisquelle').selectOption('market')
    await pane.getByLabel('BFE-Referenzmarktpreis (vierteljährlich)').selectOption('pv')
    await pane.getByLabel('PV-Spitzenleistung').fill('24')
    const minimum = pane.getByLabel('Minimalvergütung (CHF/kWh)')
    await expect(minimum).toHaveValue('0.06000')
    await pane.getByLabel('PV-Spitzenleistung').blur()
    await resetHover(page)
    const file = path.join(SCREENSHOT_DIR, '07h-tariff-feed-in-premium.png')
    await pane.screenshot({ path: file })
    await quantizePng(file)
    expect(errors).toEqual([])
  })

  // The fetched-price history modal that once had its own shot is gone: the same
  // content renders inline in the pane 07d already captures.

  test('08-invoices', async ({ page }) => {
    await navigateTo(page, '/billing/invoices')
    await page.waitForSelector('.period-selector', { timeout: 10_000 })
    // The page opens on the last complete period — exactly where seed_demo
    // bills — so no period navigation here (see goToPreviousPeriod docstring).
    await screenshotFull(page, '08-invoices')
  })

  test('08b-invoice-detail', async ({ page }) => {
    const headers = { Authorization: `Bearer ${await getAdminToken(page)}` }
    const invoice = await findDemoInvoice(page.request, headers)
    expect(invoice.pdf_url, 'Invoice PDF missing — capture.setup.ts renders it').toBeTruthy()

    // screenshotFull grows the viewport to the content height, so the embedded
    // PDF viewer — which Chromium only paints inside the viewport — renders.
    await navigateTo(page, `/billing/invoices/${invoice.id}`)
    await page.waitForSelector('.invoice-figures', { timeout: 10_000 })
    await page.waitForSelector('iframe[title]', { timeout: 15_000 })
    await assertPdfLoaded(page)
    await closePdfSidebar(page)
    await screenshotFull(page, '08b-invoice-detail')
  })

  // 08f — Payments card of a partly paid invoice. Cropped above the embedded
  // document: the card is the subject, and the crop keeps the capture
  // independent of whether the invoice's PDF has been rendered.
  test('08f-invoice-payments', async ({ page }) => {
    const headers = { Authorization: `Bearer ${await getAdminToken(page)}` }
    const resp = await page.request.get(`${API_BASE}/invoices/invoices/?status=sent&page_size=100`, { headers })
    expect(resp.ok(), `Invoice list request failed (${resp.status()})`).toBeTruthy()
    const { results } = await resp.json() as {
      results: Array<{ id: string; zev_name: string; paid_chf: string; outstanding_chf: string }>
    }
    const invoice = results.find(row =>
      row.zev_name === DEMO_ZEV_NAME && Number(row.paid_chf) > 0 && Number(row.outstanding_chf) > 0)
    expect(invoice, `No partly paid ${DEMO_ZEV_NAME} invoice — ${SEED_HINT}`).toBeTruthy()

    await navigateTo(page, `/billing/invoices/${invoice!.id}`)
    await page.locator('#invoice-payments-title').waitFor({ timeout: 10_000 })
    await screenshotAbovePdf(page, '08f-invoice-payments', '[aria-labelledby="invoice-payments-title"]')
  })

  // 08g — Credit note card of a reversed invoice: the credit note, where it
  // was used, and the link to the replacement invoice under the title.
  test('08g-invoice-credit-note', async ({ page }) => {
    const headers = { Authorization: `Bearer ${await getAdminToken(page)}` }
    const listCredits = async () => {
      const resp = await page.request.get(`${API_BASE}/invoices/credits/`, { headers })
      expect(resp.ok(), `Credit list request failed (${resp.status()})`).toBeTruthy()
      const { results } = await resp.json() as {
        results: Array<{ kind: string; source_invoice: string; pdf_url: string | null }>
      }
      return results.find(credit => credit.kind === 'reversal')
    }
    let credit = await listCredits()
    expect(credit, `No reversal credit note — ${SEED_HINT}`).toBeTruthy()
    // The credit note PDF is rendered by the Celery worker; its row reads
    // "PDF in preparation" until then.
    for (let attempt = 0; attempt < 10 && !credit?.pdf_url; attempt++) {
      await page.waitForTimeout(1500)
      credit = await listCredits()
    }
    expect(credit?.pdf_url, 'Credit note PDF missing — is the Celery worker running?').toBeTruthy()

    await navigateTo(page, `/billing/invoices/${credit!.source_invoice}`)
    await page.locator('#invoice-credits-title').waitFor({ timeout: 10_000 })
    await screenshotAbovePdf(page, '08g-invoice-credit-note', '[aria-labelledby="invoice-credits-title"]')
  })

  // 08h — Record payment dialog, filled in with a partial amount against the
  // same partly paid invoice 08f shows.
  test('08h-record-payment-dialog', async ({ page }) => {
    const headers = { Authorization: `Bearer ${await getAdminToken(page)}` }
    const resp = await page.request.get(`${API_BASE}/invoices/invoices/?status=sent&page_size=100`, { headers })
    expect(resp.ok(), `Invoice list request failed (${resp.status()})`).toBeTruthy()
    const { results } = await resp.json() as {
      results: Array<{ id: string; zev_name: string; paid_chf: string; outstanding_chf: string }>
    }
    const invoice = results.find(row =>
      row.zev_name === DEMO_ZEV_NAME && Number(row.paid_chf) > 0 && Number(row.outstanding_chf) > 0)
    expect(invoice, `No partly paid ${DEMO_ZEV_NAME} invoice — ${SEED_HINT}`).toBeTruthy()

    await navigateTo(page, `/billing/invoices/${invoice!.id}`)
    await page.locator('#invoice-payments-title').waitFor({ timeout: 10_000 })
    await page.locator('[aria-labelledby="invoice-payments-title"]')
      .getByRole('button', { name: /zahlung erfassen/i }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toBeVisible()
    await dialog.locator('input[type="number"]').fill((Number(invoice!.outstanding_chf) / 2).toFixed(2))
    await dialog.locator('input[type="text"]').last().fill('Zahlung per Überweisung')
    await screenshotViewport(page, '08h-record-payment-dialog')
  })

  // 08n — bank payments, with prepared rows.
  test('08n-bank-payments', async ({ page }) => {
    const zev = await resolveDemoZevId(page)
    expect(zev, MISSING_DEMO_ZEV).toBeTruthy()
    await showBankPayments(page, zev!)
    await navigateTo(page, '/billing/payments')
    await expect(page.getByText('Ben Consumer').first()).toBeVisible()
    await screenshotFull(page, '08n-bank-payments')
  })

  // 08i — Correct invoice dialog on a paid invoice that has no credit note yet,
  // with a reason entered for the default "reverse the invoice" choice.
  test('08i-correct-invoice-dialog', async ({ page }) => {
    const headers = { Authorization: `Bearer ${await getAdminToken(page)}` }
    const invoicesResp = await page.request.get(`${API_BASE}/invoices/invoices/?status=paid&page_size=100`, { headers })
    expect(invoicesResp.ok(), `Invoice list request failed (${invoicesResp.status()})`).toBeTruthy()
    const creditsResp = await page.request.get(`${API_BASE}/invoices/credits/`, { headers })
    expect(creditsResp.ok(), `Credit list request failed (${creditsResp.status()})`).toBeTruthy()
    const { results: invoices } = await invoicesResp.json() as {
      results: Array<{ id: string; zev_name: string; total_chf: string }>
    }
    const { results: credits } = await creditsResp.json() as { results: Array<{ source_invoice: string }> }
    const credited = new Set(credits.map(credit => credit.source_invoice))
    const invoice = invoices.find(row =>
      row.zev_name === DEMO_ZEV_NAME && Number(row.total_chf) > 0 && !credited.has(row.id))
    expect(invoice, `No paid ${DEMO_ZEV_NAME} invoice to correct — ${SEED_HINT}`).toBeTruthy()

    await navigateTo(page, `/billing/invoices/${invoice!.id}`)
    await page.locator('#invoice-credits-title').waitFor({ timeout: 10_000 })
    await page.locator('[aria-labelledby="invoice-credits-title"]')
      .getByRole('button', { name: /rechnung korrigieren/i }).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toBeVisible()
    await dialog.locator('textarea').fill('Falscher Zählerstand, Rechnung neu erstellt')
    await screenshotViewport(page, '08i-correct-invoice-dialog')
  })

  // 08j — the period's one-off charges, under its invoices. The demo bills the
  // seeded charges in the last complete quarter, so the section shows them
  // together with the note that approved invoices freeze the period.
  test('08j-period-charges', async ({ page }) => {
    await navigateTo(page, '/billing/invoices')
    const section = page.locator('.period-charges')
    await expect(section.locator('tbody tr').first(), `Period charges missing — ${SEED_HINT}`).toBeVisible({ timeout: 10_000 })
    await resetHover(page)
    await section.screenshot({ path: path.join(SCREENSHOT_DIR, '08j-period-charges.png') })
    await quantizePng(path.join(SCREENSHOT_DIR, '08j-period-charges.png'))
  })

  test('08k-delivered-documents', async ({ page }) => {
    await navigateTo(page, '/documents')
    await page.waitForSelector('tbody tr', { timeout: 10_000 })
    await page.waitForTimeout(400)
    await screenshotFull(page, '08k-delivered-documents')
  })

  test('08l-my-documents', async ({ page }) => {
    await impersonateDemoParticipant(page, { requireSentInvoice: true })
    await navigateTo(page, '/me/documents')
    await page.waitForSelector('.table-card tbody tr', { timeout: 10_000 })
    await page.waitForTimeout(400)
    await hideScrollbarGutter(page)
    await screenshotFull(page, '08l-my-documents')
  })

  test('09-imports', async ({ page }) => {
    await navigateTo(page, '/metering/imports')
    await expect(page.getByRole('button', { name: /^(Neuer Import|New Import)$/i })).toHaveCount(1)
    await expect(page.locator('tbody tr', { hasText: 'e66-correction' })).toBeVisible()
    await screenshotFull(page, '09-imports')
  })

  // 09b — SDAT-CH import protocol: the seeded correction import shows the
  // guide's structured outcome ("Corrections applied"), observation
  // accounting, stable findings and the delivery identity.
  test('09b-import-protocol', async ({ page }) => {
    await navigateTo(page, '/metering/imports')
    await page.waitForSelector('tbody tr', { timeout: 10_000 })
    const row = page.locator('tbody tr', { hasText: 'e66-correction' })
    await expect(row).toHaveCount(1)
    await row.getByRole('button', {
      name: /open protocol|protokoll/i,
    }).click()
    await page.waitForSelector('div[role="dialog"]', { timeout: 10_000 })
    // At 900px the findings sit below the fold of the scrolling dialog.
    await page.setViewportSize({ width: 1440, height: 1400 })
    await expect(page.locator('#correction-history table')).toBeVisible()
    await page.waitForTimeout(400)
    await screenshotViewport(page, '09b-import-protocol')
  })

  test('10-admin-dashboard', async ({ page }) => {
    await navigateTo(page, '/admin')
    await page.waitForSelector('.card', { timeout: 10_000 })
    await screenshotFull(page, '10-admin-dashboard')
  })

  test('11-admin-accounts', async ({ page }) => {
    await navigateTo(page, '/admin/accounts/users')
    await page.waitForSelector('table, .card', { timeout: 10_000 })
    await screenshotFull(page, '11-admin-accounts')
  })

  test('12-admin-regional-settings', async ({ page }) => {
    await navigateTo(page, '/admin/system-settings?tab=regional')
    await page.waitForSelector('form, .card', { timeout: 10_000 })
    await screenshotFull(page, '12-admin-regional-settings')
  })

  test('13-admin-vat-settings', async ({ page }) => {
    await navigateTo(page, '/admin/system-settings?tab=vat')
    await page.waitForURL('**/admin/system-settings?tab=vat', { timeout: 10_000 })
    await page.waitForSelector('form, table, .card', { timeout: 10_000 })
    await screenshotFull(page, '13-admin-vat-settings')
  })

  test('14-admin-pdf-templates', async ({ page }) => {
    await navigateTo(page, '/admin/pdf-templates')
    await page.waitForSelector('.card, textarea', { timeout: 10_000 })
    await page.waitForSelector('iframe[title]', { timeout: 15_000 })
    await assertPdfLoaded(page)
    await closePdfSidebar(page)
    await screenshotFull(page, '14-admin-pdf-templates')
  })

  test('14b-admin-email-templates', async ({ page }) => {
    await navigateTo(page, '/admin/email-templates')
    await page.waitForSelector('.card, textarea', { timeout: 10_000 })
    await screenshotFull(page, '14b-admin-email-templates')
  })

  // 15 — Admin ZEV List
  // Only the two demo communities: a developer's own ZEVs on the same stack
  // (real names, real addresses) must never end up in the published guide.
  test('15-admin-zevs', async ({ page }) => {
    await page.route(/\/zev\/zevs\/(\?.*)?$/, async (route) => {
      const response = await route.fetch()
      const body = await response.json() as { results?: Array<{ name: string }>, count?: number } | Array<{ name: string }>
      const demo = (zev: { name: string }) => DEMO_ZEV_NAMES.includes(zev.name)
      const filtered = Array.isArray(body)
        ? body.filter(demo)
        : { ...body, results: body.results?.filter(demo), count: body.results?.filter(demo).length }
      await route.fulfill({ response, json: filtered })
    })
    await navigateTo(page, '/admin/zevs')
    await page.waitForSelector('table, .card', { timeout: 10_000 })
    await screenshotFull(page, '15-admin-zevs')
  })

  // 16 — Account: one capture per tab (the tab lives in ?tab=)
  test('16-account-profile', async ({ page }) => {
    await navigateTo(page, '/account?tab=profile')
    // Panels stay mounted (hidden), so wait for a *visible* card, not the first.
    await page.locator('.card:visible').first().waitFor({ timeout: 10_000 })
    await screenshotFull(page, '16-account-profile')
  })

  test('16b-account-security', async ({ page }) => {
    await navigateTo(page, '/account?tab=security')
    await page.locator('.card:visible').first().waitFor({ timeout: 10_000 })
    await screenshotFull(page, '16b-account-security')
  })

  test('16c-account-api-keys', async ({ page }) => {
    await navigateTo(page, '/account?tab=api-keys')
    await page.locator('.card:visible').first().waitFor({ timeout: 10_000 })
    await screenshotFull(page, '16c-account-api-keys')
  })

  test('16d-account-teams', async ({ page }) => {
    await showTeam(page)
    await navigateTo(page, '/account?tab=teams')
    await page.locator('.team-card:visible').first().waitFor({ timeout: 10_000 })
    await screenshotFull(page, '16d-account-teams')
  })

  test('17-admin-invoices', async ({ page }) => {
    await navigateTo(page, '/admin/invoices')
    await page.waitForSelector('.data-table, .card', { timeout: 10_000 })
    // The card is there while the list still loads; wait for the list itself.
    await expect(page.getByText(/werden geladen|loading/i)).toHaveCount(0, { timeout: 15_000 })
    const filters = page.locator('.page-toolbar .list-filters')
    await expect(filters.getByRole('searchbox')).toBeVisible()
    await expect(filters.getByRole('combobox')).toBeVisible()
    const [searchTop, statusTop] = await filters.locator('input, select').evaluateAll((fields) =>
      fields.map((field) => field.getBoundingClientRect().top),
    )
    expect(statusTop).toBe(searchTop)
    await screenshotFull(page, '17-admin-invoices')
  })

  // 17b — Admin Dynamic Price Sources
  // The same disabled synthetic source as the dynamic tariff pane above.
  test('17b-admin-dynamic-sources', async ({ page }) => {
    const source = await requireDemoDynamicSource(page)
    await navigateTo(page, '/admin/dynamic-sources')
    await expect(page.getByRole('row').filter({ hasText: source.label })).toBeVisible()
    await screenshotFull(page, '17b-admin-dynamic-sources')
  })

  test('18-feasibility-calculator', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 1200 })
    await navigateTo(page, '/feasibility')
    await expect(page.locator('.stat-card').first()).toBeVisible()
    await screenshotViewport(page, '18-feasibility-calculator')
  })

  // Mocked: the seed sends no notifications, and real ones would change other captures.
  test('19-notifications', async ({ page }) => {
    const hoursAgo = (hours: number) => new Date(Date.now() - hours * 3_600_000).toISOString()
    const entry = { audience: 'participant', zev: '1', zev_name: DEMO_ZEV_NAME, target_id: '1' }
    const results = [
      {
        ...entry, id: '1', type: 'document.delivered', target_type: 'document', created_at: hoursAgo(2), read_at: null,
        payload: { title: `Jahresabrechnung ${new Date().getFullYear() - 1}` },
      },
      {
        ...entry, id: '2', type: 'document.delivered', target_type: 'document', created_at: hoursAgo(3), read_at: null,
        payload: { title: 'Hausordnung Solaranlage' },
      },
      {
        ...entry, id: '3', type: 'invoice.paid', target_type: 'invoice', created_at: hoursAgo(24 * 9), read_at: hoursAgo(24 * 8),
        payload: { invoice_number: 'OZV-00020' },
      },
    ]
    await page.route(/\/notifications\/unread-count\/$/, route => route.fulfill({ json: { count: 2 } }))
    await page.route(/\/notifications\/(\?.*)?$/, route => route.fulfill({
      json: { count: results.length, next: null, previous: null, results },
    }))
    await impersonateDemoParticipant(page)
    await navigateTo(page, '/me/documents')
    await hideScrollbarGutter(page)
    await page.locator('.notification-bell-trigger').click()
    await expect(page.locator('.notification-item')).toHaveCount(results.length)
    await screenshotViewport(page, '19-notifications')
  })

  // 23 — Reports for the demo ZEV
  test('23-reports', async ({ page }) => {
    await navigateTo(page, '/reports')
    // Demo readings belong to this year; the product defaults to the previous year.
    await page.getByRole('combobox', { name: 'Jahr', exact: true }).selectOption(String(new Date().getFullYear()))
    // The annual report aggregates a year of readings; wait for its figures.
    await page.waitForSelector('.kpi-row', { timeout: 30_000 })
    await screenshotFull(page, '23-reports')
  })

  test('23b-participant-annual-statement', async ({ page }) => {
    await impersonateDemoParticipant(page)
    await navigateTo(page, '/me/statement')
    // The page shows what the community issued: the demo seed issues Anna's statement of the year just ended.
    await page.waitForSelector('#yearly-documents-preview iframe[title]', { timeout: 30_000 })
    await assertPdfLoaded(page)
    await closePdfSidebar(page)
    await screenshotFull(page, '23b-participant-annual-statement')
  })
})
