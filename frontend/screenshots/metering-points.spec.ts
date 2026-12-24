import { expect, test } from '@playwright/test'
import { expectCheckboxGeometry, impersonateDemoParticipant, navigateTo, pinDemoZev } from './helpers'

for (const width of [1440, 400]) {
  test(`metering table semantics and keyboard editors at ${width}px`, async ({ page }, testInfo) => {
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    page.on('console', message => {
      // The existing energy-data endpoint returns 404 while its feature is disabled.
      if (message.location().url.endsWith('/supplementary/sources/eligible/') && message.text().includes('404')) return
      if (message.type() === 'error') errors.push(`${message.text()} ${message.location().url}`)
    })
    await page.setViewportSize({ width, height: 900 })
    await page.addInitScript(() => localStorage.setItem('openzev.language', 'de'))
    expect(await pinDemoZev(page)).toBe(true)
    await navigateTo(page, '/metering/points?sort=last_reading')

    const table = page.getByRole('table').first()
    await expect(table).toBeVisible()
    const snapshot = await table.ariaSnapshot()
    for (const header of ['Messpunkt', 'Zuweisung', 'Gültigkeit', 'Letzte Messung', 'Erste Messung', 'Datenqualität', 'Aktionen']) {
      expect(snapshot).toContain(`columnheader "${header}"`)
    }
    expect(snapshot).toContain('rowgroup:')
    expect(snapshot).toContain('cell')
    await expect(table.getByRole('columnheader')).toHaveCount(7)
    const row = table.locator('.metering-point-row').filter({ has: page.locator('.metering-holder-name') }).first()
    await expect(row.getByRole('cell')).toHaveCount(6)
    const meterId = (await row.locator('.metering-point-id-main strong').innerText()).trim()
    expect(snapshot).toContain(meterId)

    await expect(page.getByRole('checkbox')).toHaveCount(0)
    const listMenu = page.locator('.metering-toolbar').getByRole('button', { name: 'Mehr', exact: true })
    await listMenu.click()
    await expect(page.getByRole('menuitem')).toHaveText(['Auswählen', 'CSV exportieren'])
    await page.getByRole('menuitem', { name: 'Auswählen', exact: true }).click()
    const checkbox = row.getByRole('checkbox', { name: `Messpunkt ${meterId} auswählen`, exact: true })
    const selectAll = page.getByRole('checkbox', { name: 'Alle sichtbaren Messpunkte auswählen' })
    await expect(selectAll).toBeFocused()
    await expectCheckboxGeometry(checkbox)
    await expectCheckboxGeometry(selectAll)

    // Click one pixel inside the label, outside the centred input.
    await row.locator('.checkbox-target').click({ position: { x: 1, y: 12 } })
    await expect(checkbox).toBeChecked()
    await expect(selectAll).toHaveJSProperty('indeterminate', true)
    await expect(row).toHaveClass(/is-selected/)

    await checkbox.press('Space')
    await expect(checkbox).not.toBeChecked()
    await checkbox.press('Space')
    await expect(checkbox).toBeChecked()
    await expect(selectAll).toHaveJSProperty('indeterminate', true)
    await expect(checkbox).toHaveCSS('outline-style', 'solid')
    await expect(row).toHaveClass(/is-selected/)
    await expect(page.getByRole('button', { name: 'Abbrechen', exact: true })).toBeVisible()
    if (width === 1440) await page.screenshot({ path: testInfo.outputPath('metering-selection.png') })
    const change = page.getByRole('button', { name: /^(Deaktivieren|Aktivieren)$/ })
    await change.press('Enter')
    await expect(page.getByRole('dialog', { name: /^1 Messpunkt (de)?aktivieren\?$/ })).toBeVisible()
    if (width === 400) await page.screenshot({ path: testInfo.outputPath('metering-confirmation-mobile.png') })
    await page.keyboard.press('Escape')
    await expect(change).toBeFocused()
    await selectAll.press('Space')
    await expect(selectAll).toBeChecked()
    await expect(page.locator('.metering-point-row input:not(:checked)')).toHaveCount(0)
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
    await selectAll.press('Space')
    await expect(checkbox).not.toBeChecked()

    await selectAll.press('Escape')
    await expect(listMenu).toBeFocused()
    await expect(checkbox).toHaveCount(0)
    await expect(row.locator('.metering-point-id-main button, .metering-holder-name button')).toHaveCount(0)
    const pointMenu = row.getByRole('button', { name: `Aktionen für ${meterId}`, exact: true })
    await pointMenu.focus()
    await pointMenu.press('Enter')
    const menu = page.getByRole('menu')
    await expect(menu).toBeVisible()
    await expect.poll(() => menu.evaluate(element => {
      const bounds = element.getBoundingClientRect()
      return bounds.left >= 0 && bounds.right <= document.documentElement.clientWidth
    })).toBe(true)
    const pointEdit = page.getByRole('menuitem', { name: 'Bearbeiten', exact: true })
    await pointEdit.focus()
    await pointEdit.press('Enter')
    await expect(page.getByRole('dialog').getByLabel('Messpunkt-ID *', { exact: true })).toHaveValue(meterId)
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog')).toHaveCount(0)
    await expect(pointMenu).toBeFocused()

    const single = table.locator('.metering-point-row').filter({ hasText: 'CH-DEMO-CONS-0004' })
    await expect(single.locator('.metering-history-link')).toHaveCount(0)
    const previous = single.locator('.metering-previous')
    await expect(previous).toContainText('von Sonnenberg-Musterlingen')
    const previousMenu = previous.getByRole('button', { name: /Aktionen für die frühere Zuweisung/ })
    await previousMenu.press('Enter')
    await page.getByRole('menuitem', { name: 'Zuweisung bearbeiten' }).press('Enter')
    await expect(page.getByRole('dialog').locator('option:checked').filter({ hasText: 'von Sonnenberg-Musterlingen' })).toHaveCount(1)
    await page.keyboard.press('Escape')
    await expect(previousMenu).toBeFocused()

    const history = table.getByRole('button', { name: /Verlauf \(20\).*CH-DEMO-CONS-0006/ })
    await history.press('Enter')
    const pane = page.getByRole('region', { name: 'Frühere Zuweisungen' })
    await expect(pane.getByRole('heading')).toBeFocused()
    await expect(table).toBeVisible({ visible: width === 1440 })
    await expect(pane.locator('.metering-assignment-row')).toHaveCount(20)
    if (width === 1440) {
      // The last reading and its quality join the history once the sheet has room for them.
      await expect(row.locator('.metering-point-quality')).toBeHidden()
      await page.setViewportSize({ width: 1920, height: 900 })
      await expect(row.locator('.metering-point-last')).toBeVisible()
      await expect(row.locator('.metering-point-quality')).toBeVisible()
      await expect(row.locator('.metering-point-first')).toBeHidden()
      await page.setViewportSize({ width, height: 900 })
    }
    const entry = pane.locator('.metering-assignment-row').first()
    const participantName = (await entry.locator('strong').innerText()).trim()
    const assignmentPeriod = await entry.locator('.metering-assignment-main > .muted').innerText()
    const [assignmentFrom, assignmentTo] = assignmentPeriod.split(' – ')
    const assignmentEdit = entry.getByRole('button', { name: `Bearbeiten: ${participantName}`, exact: true })
    await assignmentEdit.focus()
    await assignmentEdit.press('Enter')
    await expect(page.getByRole('dialog').getByRole('combobox', { name: 'Teilnehmer *', exact: true }).locator('option:checked')).toHaveText(participantName)
    await expect(page.getByRole('dialog').getByRole('button', { name: 'Gültig ab *', exact: true })).toHaveText(assignmentFrom)
    await expect(page.getByRole('dialog').getByRole('button', { name: 'Gültig bis', exact: true })).toHaveText(assignmentTo === 'Offen' ? '' : assignmentTo)
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog')).toHaveCount(0)
    await expect(assignmentEdit).toBeFocused()
    await pane.getByRole('searchbox').fill('no matches')
    await expect(entry).toHaveCount(0)
    await pane.getByRole('searchbox').fill('')
    await expect(entry).toBeVisible()
    await page.goBack()
    await expect(history).toBeFocused()
    await expect(page).toHaveURL(/sort=last_reading/)
    await expect(pane).toHaveCount(0)

    const building = table.locator('..').locator('.building-header')
    const buildingName = await building.getByRole('heading').innerText()
    const buildingEdit = building.getByRole('button', { name: `Gebäude bearbeiten: ${buildingName}`, exact: true })
    await buildingEdit.focus()
    await buildingEdit.press('Enter')
    await expect(page.getByRole('dialog').getByRole('textbox', { name: /^Name/ })).toHaveValue(buildingName)
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog')).toHaveCount(0)
    await expect(buildingEdit).toBeFocused()

    const attention = page.getByRole('button', { name: /^Handlungsbedarf/ })
    await expect(attention).toBeVisible()
    const count = Number((await attention.innerText()).match(/\d+/)![0])
    const attentionRows = page.locator('.metering-point-row').filter({ has: page.locator('.metering-point-quality .issue-text, .metering-point-holder .issue-text') })
    await expect(attentionRows).toHaveCount(count)
    await attention.click()
    await expect(page).toHaveURL(/view=attention/)
    await expect(page).toHaveURL(/sort=last_reading/)
    await expect(page.locator('.metering-point-row')).toHaveCount(count)
    await expect(attentionRows).toHaveCount(count)
    await attention.click()
    await expect(page).not.toHaveURL(/view=attention/)
    await expect(row.locator('.metering-point-quality a[href*="tab=quality"]')).toBeVisible()
    await page.screenshot({ path: testInfo.outputPath(`metering-${width}.png`), fullPage: true })
    expect(errors).toEqual([])
  })
}

for (const width of [1440, 1024, 900, 800, 769, 761, 760, 400]) {
  test(`metering sheet geometry with long identifiers and names at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 900 })
    await page.addInitScript(() => {
      localStorage.setItem('openzev.language', 'de')
      localStorage.setItem('openzev.sidebarCollapsed', 'false')
    })
    // Exercise the same layout using long source identifiers/names without changing demo data.
    await page.route(/\/api\/v1\/zev\/metering-points\/(?:\?.*)?$/, async route => {
      const response = await route.fetch()
      const body = await response.json()
      for (const [index, point] of body.results.entries()) point.meter_id = `CH123456789012345678901234567890${String(index).padStart(3, '0')}`
      await route.fulfill({ response, json: body })
    })
    await page.route('**/api/v1/zev/participants/**', async route => {
      const response = await route.fetch()
      const body = await response.json()
      for (const participant of body.results) {
        participant.first_name = 'Alexandra'
        participant.last_name = 'SchneiderMüllerMitEinemSehrLangenUnunterbrochenenFamiliennamen'
      }
      await route.fulfill({ response, json: body })
    })
    expect(await pinDemoZev(page)).toBe(true)
    await navigateTo(page, '/metering/points')
    const table = page.getByRole('table').first()
    const row = table.locator('.metering-point-row').first()
    await expect(row.locator('.metering-point-id-main strong')).toHaveText(/^CH123456789012345678901234567890\d{3}$/)
    await expect(row.locator('.metering-holder-name')).toContainText('Alexandra')
    await expect.poll(() => page.locator('.metering-sheet').evaluateAll(sheets => sheets.every(sheet => {
      const bounds = sheet.getBoundingClientRect()
      return [...sheet.querySelectorAll('.metering-point-row button, .metering-point-row a, .metering-holder-name, .metering-point-id-main')].every(control => {
        const box = control.getBoundingClientRect()
        return box.left >= bounds.left && box.right <= bounds.right && control.scrollWidth <= control.clientWidth
      })
    }))).toBe(true)
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`metering-layout-${width}.png`), fullPage: true })
  })
}

test('participant tables show measurements inline without assignment controls', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('openzev.language', 'de'))
  await impersonateDemoParticipant(page)
  await navigateTo(page, '/metering/points')
  const table = page.getByRole('table').first()
  await expect(table).toBeVisible()
  await expect(table.getByRole('columnheader')).toHaveCount(5)
  await expect(page.locator('.metering-toolbar, .metering-point-row').getByRole('checkbox')).toHaveCount(0)
  await expect(page.locator('.metering-toolbar [aria-haspopup="menu"]')).toHaveCount(0)
  const row = table.locator('.metering-point-row').first()
  await expect(row.getByRole('cell')).toHaveCount(5)
  await expect(row.getByRole('button', { name: /bearbeiten/ })).toHaveCount(0)
  await expect(row.locator('.metering-point-quality a, .metering-history-link')).toHaveCount(0)
  const snapshot = await table.ariaSnapshot()
  expect(snapshot).toContain('columnheader "Datenqualität"')
  expect(snapshot).not.toContain('columnheader "Zuweisung"')
})
