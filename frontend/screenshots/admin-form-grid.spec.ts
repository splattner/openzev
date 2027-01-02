import { expect, test, type Locator } from '@playwright/test'
import { apiErrors, mockApi } from './page-anatomy-fixtures'

const pageOf = (results: unknown[] = []) => ({ count: results.length, next: null, previous: null, results })
const horizontalOverflow = (element: Locator) => element.evaluate(el => el.scrollWidth - el.clientWidth)
const positions = (fields: Locator) => fields.evaluateAll(elements => elements.map(element => {
    const { x, y, height } = element.getBoundingClientRect()
    return { x, y, height }
}))

test.use({ storageState: { cookies: [], origins: [] }, locale: 'fr-CH' })

test.beforeEach(async ({ page }) => {
    await mockApi(page, { language: 'fr' })
    await page.route('**/api/v1/auth/feature-flags/', route => route.fulfill({ json: [] }))
    await page.route('**/api/v1/auth/oauth/providers/config/', route => route.fulfill({ json: pageOf() }))
})

test.afterEach(async ({ page }) => {
    expect(apiErrors.get(page)).toEqual([])
})

test('feature switches and server overrides fit their own rows at 400px', async ({ page }) => {
    const flags = [
        { id: 1, name: 'analytics_tokens_enabled', enabled: false, controlled_by_env: false },
        { id: 2, name: 'supplementary_energy_data_enabled', enabled: true, controlled_by_env: true },
        { id: 3, name: 'mcp_server_enabled', enabled: false, controlled_by_env: false },
    ]
    await page.route('**/api/v1/auth/feature-flags/', route => route.fulfill({ json: flags }))
    await page.route('**/api/v1/auth/feature-flags/1/', route => {
        flags[0].enabled = route.request().postDataJSON().enabled
        return route.fulfill({ json: flags[0] })
    })
    await page.setViewportSize({ width: 400, height: 900 })
    await page.goto('/admin/system-settings?tab=features')
    const table = page.locator('.feature-flags .table-scroll')
    const switches = table.locator('input[type="checkbox"]')
    await expect(switches).toHaveCount(flags.length)
    await expect(table.getByRole('columnheader')).toHaveCount(3)
    await expect(table.getByRole('row')).toHaveCount(flags.length + 1)
    await expect(table.getByRole('cell')).toHaveCount(flags.length * 3)
    await page.evaluate(() => document.fonts.ready)
    expect(await horizontalOverflow(table)).toBeLessThanOrEqual(0)
    for (const row of await table.locator('tbody tr').all()) {
        const control = await row.locator('input').boundingBox()
        const bounds = await row.boundingBox()
        const description = await row.locator('td').nth(1).boundingBox()
        expect(control!.y).toBeGreaterThanOrEqual(description!.y + description!.height)
        expect(control!.x).toBeGreaterThanOrEqual(0)
        expect(control!.x + control!.width).toBeLessThanOrEqual(400)
        expect(control!.y + control!.height).toBeLessThanOrEqual(bounds!.y + bounds!.height)
    }
    await expect(switches.nth(1)).toBeDisabled()
    await expect(switches.nth(1)).toHaveAccessibleDescription(/FEATURE_SUPPLEMENTARY_ENERGY_DATA_ENABLED/)
    await expect(switches.first()).toHaveAccessibleName(flags[0].name)
    await switches.first().press('Space')
    await expect(switches.first()).toBeChecked()
    await expect(switches.first()).toHaveAccessibleName(flags[0].name)
})

test('map fields align with wrapped labels and stack at 400px', async ({ page }) => {
    await page.goto('/admin/system-settings?tab=privacy')
    const grid = page.locator('fieldset:has(> label > input[name="map_tile_url"])')
    const fields = grid.locator('input[name="map_tile_url"], input[name="map_tile_attribution"]')
    await expect(fields).toHaveCount(2)
    await page.evaluate(() => document.fonts.ready)

    for (const width of [510, 390]) {
        await grid.evaluate((element, width) => { element.style.maxWidth = `${width}px` }, width)
        const labels = await grid.locator('label > span:first-child').evaluateAll(spans => spans.map(span => {
            const { top, height } = span.getBoundingClientRect()
            return { top, lines: Math.round(height / parseFloat(getComputedStyle(span).lineHeight)) }
        }))
        expect(labels.map(label => label.lines)).toEqual(width === 510 ? [1, 1] : [1, 2])
        expect(Math.min(...labels.map(label => label.top))).toBeGreaterThanOrEqual((await positions(grid))[0].y - 1)
        const [urlHint, creditHint] = await grid.locator('small').evaluateAll(hints => hints.map(hint => hint.getBoundingClientRect().height))
        expect(urlHint).toBeGreaterThan(creditHint)

        const [url, credit] = await positions(fields)
        expect(credit.x).toBeGreaterThan(url.x)
        expect(Math.abs(url.y - credit.y)).toBeLessThanOrEqual(1)
    }

    await grid.evaluate(element => { element.style.maxWidth = '' })
    await page.setViewportSize({ width: 400, height: 900 })
    const [url, credit] = await positions(fields)
    expect(Math.abs(credit.x - url.x)).toBeLessThanOrEqual(1)
    expect(credit.y).toBeGreaterThan(url.y)
    expect(await horizontalOverflow(grid)).toBeLessThanOrEqual(0)
})

test('a name error leaves the adjacent date picker and select in place', async ({ page }) => {
    await page.goto('/zev-settings/general')
    const name = page.locator('[data-zev-field="name"] input')
    const date = page.locator('[data-zev-field="start_date"] button[data-dates-input]')
    const type = page.locator('[data-zev-field="zev_type"] select')
    const fields = name.or(date).or(type)
    await expect(fields).toHaveCount(3)
    await page.evaluate(() => document.fonts.ready)
    const [{ y, height }] = await positions(name)
    for (const field of await positions(fields)) expect(Math.abs(field.y - y)).toBeLessThanOrEqual(1)

    await name.clear()
    await page.getByRole('button', { name: 'Enregistrer', exact: true }).click()
    await expect(name).toHaveAttribute('aria-invalid', 'true')
    const error = page.locator('[data-zev-field="name"]').getByRole('alert')
    await expect(error).toBeVisible()
    expect((await positions(error))[0].y).toBeGreaterThan(y + height)
    await expect(fields).toHaveCount(3)
    for (const field of await positions(fields)) expect(Math.abs(field.y - y)).toBeLessThanOrEqual(1)
})

test('landowner actions stay centred beside the full building field', async ({ page }) => {
    await page.route('**/zev/zevs/42/access/**', route => route.fulfill({ json: [] }))
    await page.route('**/zev/buildings/**', route => route.fulfill({ json: pageOf([{ id: 'a', zev: '42', name: 'A' }]) }))
    await page.goto('/zev-settings/people')
    await page.getByRole('button', { name: 'Ajouter un propriétaire' }).click()
    const form = page.locator('.zev-access-form')
    const building = form.locator('label').filter({ has: page.getByRole('option', { name: 'A', exact: true }) })
    await expect(building).toBeVisible()
    await page.evaluate(() => document.fonts.ready)
    const [field] = await positions(building)
    const [button] = await positions(form.locator('button[type="submit"]'))
    expect(button.x).toBeGreaterThan(field.x)
    const centre = field.y + field.height / 2
    expect(Math.abs(button.y + button.height / 2 - centre)).toBeLessThanOrEqual(1)
})

test('ZEV wizard actions fit at 400px from owner details through review', async ({ page }) => {
    await page.setViewportSize({ width: 400, height: 900 })
    await page.goto('/admin/zevs')
    await page.getByRole('button', { name: 'Nouveau RCP' }).click()
    const dialog = page.getByRole('dialog')
    const next = dialog.getByRole('button', { name: 'Suivant', exact: true })
    await dialog.locator('[name="name"]').fill('RCP Test')
    await next.click()
    await dialog.locator('[name="first_name"]').fill('Anne')
    await dialog.locator('[name="last_name"]').fill('Martin')
    await dialog.locator('[name="email"]').fill('anne@example.test')
    await page.evaluate(() => document.fonts.ready)
    expect(await horizontalOverflow(dialog), 'Owner details').toBeLessThanOrEqual(0)

    await next.click()
    await dialog.locator('[name="meter_id"]').fill('MP-1')
    expect(await horizontalOverflow(dialog), 'Metering points').toBeLessThanOrEqual(0)

    await next.click()
    await expect(dialog.getByRole('button', { name: 'Créer le RCP', exact: true })).toBeVisible()
    expect(await horizontalOverflow(dialog), 'Review').toBeLessThanOrEqual(0)
})

test('the translated ZEV wizard actions fit a narrow dialog', async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 900 })
    await page.goto('/admin/zevs')
    await page.getByRole('button', { name: 'Nouveau RCP' }).click()
    const modal = page.getByRole('dialog')
    await modal.locator('input[name="name"]').fill('RCP du Lac')
    await modal.getByRole('button', { name: 'Suivant' }).click()

    const actions = modal.getByRole('button', { name: /^(Annuler|Retour|Suivant)$/ })
    await expect(actions).toHaveCount(3)
    await page.evaluate(() => document.fonts.ready)
    expect(await horizontalOverflow(modal)).toBeLessThanOrEqual(0)
    const dialog = (await modal.boundingBox())!
    for (const action of await actions.all()) {
        const button = (await action.boundingBox())!
        expect(button.x).toBeGreaterThanOrEqual(dialog.x)
        expect(button.x + button.width).toBeLessThanOrEqual(dialog.x + dialog.width)
    }
})

test('VAT create and edit use the same compact form and guard the draft', async ({ page }) => {
    await page.clock.setFixedTime(new Date('2026-12-07T12:00:00Z'))
    const rate = { id: 1, rate: '0.0770', valid_from: '2026-01-01', valid_to: null }
    await page.route('**/api/v1/auth/vat-rates/', route => route.fulfill({ json: pageOf([rate]) }))
    await page.goto('/admin/system-settings?tab=vat')
    await expect(page.getByRole('cell', { name: "7.70\u00a0% En vigueur aujourd'hui", exact: true })).toBeVisible()

    const add = page.getByRole('button', { name: 'Ajouter un taux de TVA' })
    await expect(page.getByRole('spinbutton')).toHaveCount(0)
    await add.click()
    const modal = page.locator('.form-modal')
    const form = modal.locator('form')
    const rateField = form.getByRole('spinbutton')
    const controls = rateField.or(form.locator('button[data-dates-input]'))
    await expect(modal).toHaveAccessibleName('Ajouter un taux de TVA')
    await expect(rateField).toHaveValue('8.1')
    await expect(controls).toHaveCount(3)

    for (const width of [1440, 400]) {
        await page.setViewportSize({ width, height: 900 })
        const [first, second, third] = await positions(controls)
        expect(Math.max(first.x, second.x, third.x) - Math.min(first.x, second.x, third.x)).toBeLessThanOrEqual(1)
        expect(first.y).toBeLessThan(second.y)
        expect(second.y).toBeLessThan(third.y)
        expect(await horizontalOverflow(modal), `VAT dialog at ${width}px`).toBeLessThanOrEqual(0)
    }

    await rateField.click()
    await rateField.fill('8.10001')
    await modal.getByRole('button', { name: 'Créer le taux de TVA' }).click()
    await expect(rateField).toHaveAccessibleDescription(/quatre décimales/)
    await expect(rateField).toBeFocused()

    await rateField.fill('101')
    await modal.getByRole('button', { name: 'Créer le taux de TVA' }).click()
    await expect(rateField).toHaveAttribute('aria-invalid', 'true')
    await expect(rateField).toBeFocused()
    await modal.getByRole('button', { name: 'Annuler', exact: true }).click()
    const discard = page.locator('.confirm-dialog')
    await discard.getByRole('button', { name: 'Continuer la modification' }).click()
    await expect(rateField).toHaveValue('101')
    await modal.getByRole('button', { name: 'Annuler', exact: true }).click()
    await discard.getByRole('button', { name: 'Abandonner' }).click()
    await expect(add).toBeFocused()

    await page.getByRole('button', { name: /^Modifier.*7\.70\s%/ }).click()
    await expect(modal).toHaveAccessibleName('Modifier le taux de TVA')
    await expect(rateField).toHaveValue('7.7')
    await modal.getByRole('button', { name: 'Annuler', exact: true }).click()
    await expect(modal).toHaveCount(0)
})

test('the backup schedule and restore reflow and Back up now opens a compact dialog', async ({ page }) => {
    const destination = 'Sauvegarde hebdomadaire hors site'
    const completedAt = '2026-10-01T04:01:00Z'
    const responses = {
        status: { encrypted: true, encryption_key_fingerprint: 'f17e7dc2', destinations_enabled: 1 },
        schedule: { enabled: true, frequency: 'weekly', hour: 6, minute: 30, day_of_week: 4, timezone: 'Europe/Zurich' },
        destinations: pageOf([{ id: 'disk', name: destination, kind: 'local', enabled: true, path: '/backups/weekly', retention_count: 3 }]),
        jobs: [{
            id: 'backup', scope: 'instance', trigger: 'scheduled', status: 'completed', created_at: completedAt,
            completed_at: completedAt, destination_id: 'disk', destination_name: destination,
            encrypted: true, artifact_available: true, manifest_json: { kind: 'backup', zevs: [{ id: '42', name: 'Review ZEV' }] },
        }],
        restores: [],
    }
    for (const [endpoint, json] of Object.entries(responses)) {
        await page.route(`**/api/v1/backups/${endpoint}/`, route => route.fulfill({ json }))
    }

    await page.setViewportSize({ width: 500, height: 900 })
    await page.goto('/admin/system-settings?tab=backup')
    const select = (name: string) => page.getByRole('combobox', { name, exact: true })
    const formOf = (control: Locator) => page.locator('main form').filter({ has: control })
    const frequency = select('Répétition')
    const backup = select('Sauvegarde')
    await expect(backup.getByRole('option', { name: destination })).toHaveCount(1)
    await page.evaluate(() => document.fonts.ready)

    const forms = { Schedule: formOf(frequency), Restore: formOf(backup) }
    for (const form of Object.values(forms)) {
        await form.evaluate(element => { element.style.maxWidth = '390px' })
    }
    const [frequencyPosition, weekday] = await positions(frequency.or(select('Le')))
    const [backupPosition, restoreCommunity] = await positions(forms.Restore.getByRole('combobox'))
    expect(Math.abs(frequencyPosition.y - weekday.y)).toBeLessThanOrEqual(1)
    expect(weekday.x).toBeGreaterThan(frequencyPosition.x)
    expect(restoreCommunity.y).toBeGreaterThan(backupPosition.y)

    await page.setViewportSize({ width: 400, height: 900 })
    for (const [name, form] of Object.entries(forms)) {
        expect(await horizontalOverflow(form), `${name} at a 400px viewport`).toBeLessThanOrEqual(0)
    }

    await page.getByRole('button', { name: 'Sauvegarder maintenant' }).click()
    const modal = page.getByRole('dialog', { name: 'Sauvegarder maintenant' })
    await modal.getByRole('combobox', { name: 'Ce qui est sauvegardé' }).selectOption('zev')
    const controls = modal.getByRole('combobox')
    await expect(controls).toHaveCount(3)
    const [scopePosition, jobCommunity] = await positions(controls)
    expect(jobCommunity.y).toBeGreaterThan(scopePosition.y)
    expect(await horizontalOverflow(modal), 'Backup job dialog at a 400px viewport').toBeLessThanOrEqual(0)
})
