import { expect, test, type Locator } from '@playwright/test'
import { apiErrors, mockApi } from './page-anatomy-fixtures'

const pageOf = (results: unknown[] = []) => ({ count: results.length, next: null, previous: null, results })
const horizontalOverflow = (element: Locator) => element.evaluate(el => el.scrollWidth - el.clientWidth)
const positions = (fields: Locator) => fields.evaluateAll(elements => elements.map(element => {
    const { x, y } = element.getBoundingClientRect()
    return { x, y }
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

test('VAT create and edit use the same compact form and guard the draft', async ({ page }) => {
    await page.clock.setFixedTime(new Date('2026-12-07T12:00:00Z'))
    const rate = { id: 1, rate: '0.0770', valid_from: '2026-01-01', valid_to: null }
    await page.route('**/api/v1/auth/vat-rates/', route => route.fulfill({ json: pageOf([rate]) }))
    await page.goto('/admin/system-settings?tab=vat')
    await expect(page.getByRole('cell', { name: "7.70% En vigueur aujourd'hui", exact: true })).toBeVisible()

    const add = page.getByRole('button', { name: 'Ajouter un taux TVA' })
    await expect(page.getByRole('spinbutton')).toHaveCount(0)
    await add.click()
    const modal = page.locator('.form-modal')
    const form = modal.locator('form')
    const rateField = form.getByRole('spinbutton')
    const controls = rateField.or(form.locator('button[data-dates-input]'))
    await expect(modal).toHaveAccessibleName('Ajouter un taux TVA')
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
    await modal.getByRole('button', { name: 'Créer le taux TVA' }).click()
    await expect(rateField).toHaveAccessibleDescription(/quatre décimales/)
    await expect(rateField).toBeFocused()

    await rateField.fill('101')
    await modal.getByRole('button', { name: 'Créer le taux TVA' }).click()
    await expect(rateField).toHaveAttribute('aria-invalid', 'true')
    await expect(rateField).toBeFocused()
    await modal.getByRole('button', { name: 'Annuler', exact: true }).click()
    const discard = page.locator('.confirm-dialog')
    await discard.getByRole('button', { name: 'Continuer la modification' }).click()
    await expect(rateField).toHaveValue('101')
    await modal.getByRole('button', { name: 'Annuler', exact: true }).click()
    await discard.getByRole('button', { name: 'Abandonner' }).click()
    await expect(add).toBeFocused()

    await page.getByRole('button', { name: /^Modifier.*7\.70%/ }).click()
    await expect(modal).toHaveAccessibleName('Modifier le taux TVA')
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
