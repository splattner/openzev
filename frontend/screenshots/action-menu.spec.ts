import { expect, test, type Locator, type Page } from '@playwright/test'
import { navigateTo, pinDemoZev } from './helpers'

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('openzev.language', 'en'))
  expect(await pinDemoZev(page)).toBe(true)
  await navigateTo(page, '/metering/points')
})

const rowMenu = (page: Page) =>
  page.locator('.metering-point-row').first().locator('button.button[aria-haspopup="menu"]')

async function expectActionTooltip(page: Page, action: Locator) {
  const tooltip = page.locator('.action-tooltip:visible')
  await expect(tooltip).toBeVisible()
  await expect(tooltip).toHaveAttribute('aria-hidden', 'true')
  await expect(tooltip).toHaveText((await action.getAttribute('aria-label'))!)
  await expect(action).toHaveAccessibleDescription('')
}

test('a dialog opened with the mouse from a row menu returns focus to its trigger', async ({ page }) => {
  const trigger = rowMenu(page)
  await trigger.click()
  await page.getByRole('menuitem', { name: 'Edit', exact: true }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(trigger).toBeFocused()
})

for (const focus of ['trigger', 'item']) {
  test(`Escape closes a row menu and returns focus to its trigger, focus=${focus}`, async ({ page }) => {
    const trigger = rowMenu(page)
    await trigger.focus()
    await expectActionTooltip(page, trigger)
    await trigger.press('Enter')
    await expect(page.getByRole('menu')).toBeVisible()
    await expect(page.locator('.action-tooltip')).toHaveCount(0)
    await expect(page.getByRole('menuitem', { name: 'Delete data', exact: true })).toHaveClass(/action-menu-item-danger/)
    const escapeTarget = focus === 'trigger' ? trigger : page.getByRole('menuitem', { name: 'Edit', exact: true })
    await escapeTarget.focus()
    await expect(escapeTarget).toBeFocused()
    await page.keyboard.press('Escape')
    await expect(page.getByRole('menu')).toHaveCount(0)
    await expect(trigger).toBeFocused()
  })
}

for (const width of [1440, 400]) {
  test(`metering row controls are reachable with the keyboard at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 1000 })
    const actions = page.locator('td.metering-point-actions').first()
    const chart = actions.getByRole('link', { name: /Chart/ })
    const menu = rowMenu(page)
    await chart.focus()
    await expectActionTooltip(page, chart)
    await menu.hover()
    await expectActionTooltip(page, menu)
    await page.keyboard.press('Escape')
    await expect(page.locator('.action-tooltip')).toHaveCount(0)
    await expect(chart).toBeFocused()
    await page.mouse.move(0, 0)
    await page.keyboard.press('Tab')
    await expect(menu).toBeFocused()
    await expect(menu).toBeInViewport()
    await expectActionTooltip(page, menu)
    await page.screenshot({ path: testInfo.outputPath(`metering-controls-${width}.png`), animations: 'disabled' })
  })

  test(`assignment Edit and Remove are named icons in that order at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 1000 })
    await page.locator('.metering-history-link').first().click()
    const entry = page.locator('.metering-assignment-row').first()
    const name = await entry.locator('strong').innerText()
    const actions = entry.locator('.metering-assignment-actions')
    const buttons = actions.getByRole('button')
    await expect(buttons).toHaveCount(2)
    await expect(buttons.nth(0)).toHaveAccessibleName(`Edit: ${name}`)
    await expect(buttons.nth(1)).toHaveAccessibleName(`Remove assignment for ${name}`)
    await expect(buttons.nth(0)).toHaveText('')
    await expect(buttons.nth(1)).toHaveText('')
    // The click left the pointer over another entry, whose label would take precedence.
    await page.mouse.move(0, 0)
    await buttons.nth(0).focus()
    await page.keyboard.press('Tab')
    await expect(buttons.nth(1)).toBeFocused()
    await expectActionTooltip(page, buttons.nth(1))
    await page.screenshot({ path: testInfo.outputPath(`assignment-actions-${width}.png`), animations: 'disabled' })
    await buttons.nth(1).click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toContainText(name)
    await page.keyboard.press('Escape')
    await expect(dialog).toHaveCount(0)
    await expect(buttons.nth(1)).toBeFocused()
  })
}

test('a row menu taller than a short viewport scrolls instead of running off screen', async ({ page }) => {
  await page.setViewportSize({ width: 900, height: 260 })
  await rowMenu(page).click()
  const menu = page.getByRole('menu')
  await expect(menu).toBeVisible()
  const box = await menu.boundingBox()
  expect(box!.y, 'menu starts above the viewport').toBeGreaterThanOrEqual(0)
  expect(box!.y + box!.height, 'menu ends below the viewport').toBeLessThanOrEqual(260)
  expect(await menu.evaluate((el) => el.scrollHeight > el.clientHeight), 'the entries scroll inside the menu').toBe(true)
})
