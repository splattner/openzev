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

test('French VAT fields stay aligned when help wraps and stack on a narrow form', async ({ page }) => {
    await page.setViewportSize({ width: 900, height: 900 })
    await page.route('**/api/v1/auth/vat-rates/', route => route.fulfill({ json: pageOf([
        { id: 1, rate: '0.0810', valid_from: '2026-01-01', valid_to: null },
    ]) }))
    await page.goto('/admin/system-settings?tab=vat')
    await expect(page.getByRole('cell', { name: '8.10%', exact: true })).toBeVisible()

    const form = page.locator('main form')
    const controls = form.getByRole('spinbutton').or(form.locator('button[data-dates-input]'))
    await expect(controls).toHaveCount(3)
    await page.evaluate(() => document.fonts.ready)

    // Keep the wrap case reproducible when the production translations change.
    const [rateLines, startLines] = await form.locator('label > small').evaluateAll(([rateHelp, startHelp]) => {
        rateHelp.textContent = 'Saisissez directement le pourcentage (exemple : 8.1).'
        startHelp.textContent = 'Premier jour d’application.'
        return [rateHelp, startHelp].map(help => {
            const range = document.createRange()
            range.selectNodeContents(help)
            return new Set(Array.from(range.getClientRects(), rect => rect.top)).size
        })
    })
    expect(rateLines).toBeGreaterThan(startLines)
    const [rate, startDate] = await positions(controls)
    expect(rate.x).toBeLessThan(startDate.x)
    expect(Math.abs(rate.y - startDate.y), 'VAT control top difference in pixels').toBeLessThanOrEqual(1)

    await page.setViewportSize({ width: 1440, height: 900 })
    const [left, middle, right] = await positions(controls)
    expect(Math.max(left.y, middle.y, right.y) - Math.min(left.y, middle.y, right.y)).toBeLessThanOrEqual(1)
    expect(left.x).toBeLessThan(middle.x)
    expect(middle.x).toBeLessThan(right.x)

    await page.setViewportSize({ width: 400, height: 900 })
    const [first, second, third] = await positions(controls)
    expect(Math.max(first.x, second.x, third.x) - Math.min(first.x, second.x, third.x)).toBeLessThanOrEqual(1)
    expect(first.y).toBeLessThan(second.y)
    expect(second.y).toBeLessThan(third.y)
    expect(await horizontalOverflow(form), 'VAT at a 400px viewport').toBeLessThanOrEqual(0)

    await form.evaluate(element => { element.style.maxWidth = '180px' })
    expect(await horizontalOverflow(form), 'VAT in a 180px form').toBeLessThanOrEqual(0)
})

test('the backup schedule fits two columns sooner than jobs and restore', async ({ page }) => {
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
    const scope = select('Ce qui est sauvegardé')
    const frequency = select('Répétition')
    const backup = select('Sauvegarde')
    await scope.selectOption('zev')
    await expect(backup.getByRole('option', { name: destination })).toHaveCount(1)
    await page.evaluate(() => document.fonts.ready)

    // Two compact tracks fit at 390px of form width. Two default or wide tracks need more room.
    const forms = { Schedule: formOf(frequency), Jobs: formOf(scope), Restore: formOf(backup) }
    for (const form of Object.values(forms)) {
        await form.evaluate(element => { element.style.maxWidth = '390px' })
    }
    await expect(forms.Jobs.getByRole('combobox')).toHaveCount(3)
    const [frequencyPosition, weekday] = await positions(frequency.or(select('Le')))
    const [scopePosition, jobCommunity] = await positions(forms.Jobs.getByRole('combobox'))
    const [backupPosition, restoreCommunity] = await positions(forms.Restore.getByRole('combobox'))
    expect(Math.abs(frequencyPosition.y - weekday.y)).toBeLessThanOrEqual(1)
    expect(weekday.x).toBeGreaterThan(frequencyPosition.x)
    expect(jobCommunity.y).toBeGreaterThan(scopePosition.y)
    expect(restoreCommunity.y).toBeGreaterThan(backupPosition.y)

    await page.setViewportSize({ width: 400, height: 900 })
    for (const [name, form] of Object.entries(forms)) {
        expect(await horizontalOverflow(form), `${name} at a 400px viewport`).toBeLessThanOrEqual(0)
    }
})
