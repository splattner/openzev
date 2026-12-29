import { expect, test } from '@playwright/test'
import { apiErrors, mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] } })

test.beforeEach(async ({ page }) => {
  await mockApi(page)
  await page.goto('/zev-settings/general')
  await expect(page.getByRole('textbox', { name: 'Name', exact: true })).toBeVisible()
  await page.evaluate(async (fixturePath) => {
    const { mountFieldStates } = await import(/* @vite-ignore */ fixturePath)
    mountFieldStates()
  }, '/screenshots/fixtures/field-states.tsx')
})

test.afterEach(({ page }) => expect(apiErrors.get(page)).toEqual([]))

test('field states and icon spacing survive native CSS', async ({ page }) => {
  const fixture = page.locator('#field-state-fixture')
  const neutral = fixture.getByRole('textbox', { name: 'Neutral field', exact: true })
  const native = fixture.getByRole('textbox', { name: 'Native reference', exact: true })
  await expect(neutral).toBeVisible()
  const colors = await neutral.evaluate(el => {
    const probe = document.createElement('span')
    el.parentElement!.appendChild(probe)
    const resolve = (token: string) => {
      probe.style.color = `var(${token})`
      return getComputedStyle(probe).color
    }
    const result = {
      border: resolve('--border-strong'),
      ring: resolve('--focus-ring'),
      focus: resolve('--mantine-primary-color-filled'),
      error: resolve('--mantine-color-error'),
      success: resolve('--mantine-color-success'),
      disabled: resolve('--mantine-color-disabled'),
    }
    probe.remove()
    return result
  })
  await expect(neutral).toHaveCSS('border-color', colors.border)
  await native.focus()
  await expect(native).toHaveCSS('outline-color', colors.ring)
  await expect(native).toHaveCSS('outline-width', '2px')
  await page.keyboard.press('Tab')
  await expect(neutral).toBeFocused()
  await expect(neutral).toHaveCSS('border-color', colors.focus)
  const invalid = fixture.getByRole('textbox', { name: 'Invalid field', exact: true })
  await expect(invalid).toHaveCSS('border-color', colors.error)
  await invalid.focus()
  await expect(invalid).toHaveCSS('border-color', colors.error)
  await expect(fixture.getByRole('textbox', { name: 'Invalid notes', exact: true })).toHaveCSS('border-color', colors.error)
  await expect(fixture.getByRole('textbox', { name: 'Successful field', exact: true })).toHaveCSS('border-color', colors.success)
  await expect(fixture.getByRole('textbox', { name: 'Disabled field', exact: true })).toHaveCSS('background-color', colors.disabled)
  await expect(fixture.getByRole('textbox', { name: 'Disabled notes', exact: true })).toBeDisabled()
  await expect(fixture.locator('button[data-dates-input]')).toHaveCSS('border-color', colors.error)
  const insets = await fixture.getByRole('textbox', { name: 'Field with icons', exact: true }).evaluate(el => {
    const css = getComputedStyle(el)
    const sectionWidth = (position: string) => el.parentElement!
      .querySelector(`[data-position="${position}"]`)!.getBoundingClientRect().width
    return {
      left: parseFloat(css.paddingLeft), right: parseFloat(css.paddingRight),
      leftSection: sectionWidth('left'), rightSection: sectionWidth('right'),
    }
  })
  expect(insets.left).toBeGreaterThanOrEqual(insets.leftSection)
  expect(insets.right).toBeGreaterThanOrEqual(insets.rightSection)
  const multiline = fixture.getByRole('textbox', { name: 'Multiline field', exact: true })
  await multiline.focus()
  await expect(multiline).toHaveCSS('border-color', colors.focus)
  expect((await multiline.boundingBox())!.height).toBeGreaterThan(80)
})

test('disabling a fieldset while saving preserves field dimensions', async ({ page }) => {
  const fieldset = page.locator('#field-state-fixture fieldset')
  const fields = fieldset.getByRole('textbox')
  await expect(fieldset).toBeVisible()
  const sizes = () => fields.evaluateAll(elements => elements.map(element => {
    const { width, height } = element.getBoundingClientRect()
    return { width, height }
  }))
  const enabled = await sizes()
  await fieldset.evaluate((element: HTMLFieldSetElement) => { element.disabled = true })
  await expect(fieldset.getByRole('textbox', { name: 'Enabled legend field' })).toBeEnabled()
  await expect(fieldset.getByRole('textbox', { disabled: true })).toHaveCount(5)
  expect(await sizes()).toEqual(enabled)
})
