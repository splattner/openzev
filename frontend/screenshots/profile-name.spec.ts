import { expect, test, type Page } from '@playwright/test'
import { apiErrors, mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH', hasTouch: true })
test.afterEach(({ page }) => expect(apiErrors.get(page)).toEqual([]))

async function mockAccount(page: Page, expectedFailures?: Set<string>) {
  await mockApi(page, { role: 'manager', expectedFailures })
  await page.route('**/api/v1/auth/me/credentials/', route => route.fulfill({ json: { credentials: [] } }))
  await page.route('**/api/v1/{auth/oauth/providers,auth/me/social-accounts}/', route => route.fulfill({ json: [] }))
}

test('profile save updates the shell and survives remount without replacing newer edits', async ({ page }) => {
  await mockAccount(page)
  const pending = Promise.withResolvers<void>()
  await page.route('**/api/v1/auth/me/', async route => {
    if (route.request().method() !== 'PATCH') return route.fallback()
    await pending.promise
    return route.fulfill({ json: { id: 1, first_name: 'Jana', last_name: 'User' } })
  })
  await page.goto('/account')
  const first = page.locator('input[name="first_name"]')
  const last = page.locator('input[name="last_name"]')
  await first.fill('Jana')
  await page.getByRole('button', { name: 'Update Profile' }).click()
  await last.fill('Newer draft')
  pending.resolve()
  await expect(page.locator('.user-meta')).toHaveText('Jana User')
  await page.getByRole('tab', { name: 'Security' }).click()
  await page.getByRole('tab', { name: 'Profile' }).click()
  await expect(first).toHaveValue('Jana')
  await expect(last).toHaveValue('Newer draft')
  await page.locator('aside a[href="/participants"]').click()
  await page.getByRole('dialog', { name: 'Discard changes?' }).getByRole('button', { name: 'Discard', exact: true }).click()
  await expect(page.locator('main h1')).toHaveText('Participants')
  await page.locator('.user-menu-trigger').click()
  await page.locator('a.user-menu-item[href="/account"]').click()
  await expect(first).toHaveValue('Jana')
  await expect(last).toHaveValue('User')
})

test('only changed fields are submitted and errors stay with the form', async ({ page }) => {
  const expectedFailures = new Set<string>()
  await mockAccount(page, expectedFailures)
  const patches: unknown[] = []
  await page.route('**/api/v1/auth/me/', route => {
    if (route.request().method() !== 'PATCH') return route.fallback()
    expectedFailures.add(route.request().url())
    patches.push(route.request().postDataJSON())
    return route.fulfill({ status: 400, json: patches.length === 1
      ? { first_name: ['Invalid first name'] } : { detail: 'Please try again later' } })
  })
  await page.goto('/account')
  const first = page.locator('input[name="first_name"]')
  const submit = page.getByRole('button', { name: 'Update Profile' })
  await expect(submit).toBeDisabled()
  await first.fill('')
  await submit.click()
  await expect(first).toHaveAccessibleDescription('Invalid first name')
  await first.fill('Jana')
  await submit.click()
  await expect(page.locator('form [role="alert"]')).toHaveText('Please try again later')
  expect(patches).toEqual([{ first_name: '' }, { first_name: 'Jana' }])
})

test('a late validation error does not mark a corrected name invalid or steal focus', async ({ page }) => {
  const expectedFailures = new Set<string>()
  await mockAccount(page, expectedFailures)
  const response = Promise.withResolvers<void>()
  await page.route('**/api/v1/auth/me/', async route => {
    if (route.request().method() !== 'PATCH') return route.fallback()
    expectedFailures.add(route.request().url())
    await response.promise
    return route.fulfill({ status: 400, json: { first_name: ['Invalid first name'] } })
  })
  await page.goto('/account')
  const first = page.locator('input[name="first_name"]')
  const last = page.locator('input[name="last_name"]')
  await first.fill('A'.repeat(151))
  await page.getByRole('button', { name: 'Update Profile' }).click()
  await first.fill('Jana')
  await last.focus()
  response.resolve()
  await expect(page.locator('form [role="alert"]')).toContainText('Your name could not be saved')
  await expect(first).not.toHaveAttribute('aria-invalid', 'true')
  await expect(last).toBeFocused()
})

for (const failure of [false, true]) {
  test(failure ? 'a failed save after remount still notifies the user'
    : 'a second save on a remounted profile only submits the newly edited field', async ({ page }) => {
    const expectedFailures = new Set<string>()
    await mockAccount(page, expectedFailures)
    const firstSave = Promise.withResolvers<void>()
    const requests: unknown[] = []
    const user = { id: 1, first_name: 'Review', last_name: 'User' }
    await page.route('**/api/v1/auth/me/', async route => {
      if (route.request().method() !== 'PATCH') return route.fallback()
      const patch = route.request().postDataJSON()
      requests.push(patch)
      if (requests.length === 1) await firstSave.promise
      if (failure) {
        expectedFailures.add(route.request().url())
        return route.fulfill({ status: 400, json: { first_name: ['Invalid first name'] } })
      }
      return route.fulfill({ json: Object.assign(user, patch) })
    })
    await page.goto('/account')
    const submit = page.getByRole('button', { name: 'Update Profile' })
    await page.locator('input[name="first_name"]').fill('Jana')
    await submit.click()
    await expect.poll(() => requests.length).toBe(1)
    await page.locator('aside a[href="/participants"]').click()
    await page.getByRole('dialog', { name: 'Discard changes?' }).getByRole('button', { name: 'Discard', exact: true }).click()
    await expect(page.locator('main h1')).toHaveText('Participants')
    await page.locator('.user-menu-trigger').click()
    await page.locator('a.user-menu-item[href="/account"]').click()
    await page.locator('input[name="last_name"]').fill('Meier')
    await expect(page.locator('input[name="first_name"]')).toHaveValue('Jana')
    await expect(page.locator('form:has(input[name="last_name"]) button[type="submit"]')).toBeDisabled()
    firstSave.resolve()
    if (failure) {
      await expect(page.locator('.toast-error')).toContainText('Your name could not be saved')
      await expect(page.locator('input[name="first_name"]')).toHaveValue('Review')
      await expect(page.locator('input[name="last_name"]')).toHaveValue('Meier')
      return
    }
    await submit.click()
    await expect(page.locator('.user-meta')).toHaveText('Jana Meier')
    expect(requests).toEqual([{ first_name: 'Jana' }, { last_name: 'Meier' }])
  })
}
