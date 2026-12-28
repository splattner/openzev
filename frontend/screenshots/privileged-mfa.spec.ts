import { expect, test } from '@playwright/test'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

test('expired passwordless setup leads to independent password recovery', async ({ page }) => {
    await page.route('**/api/v1/**', route => route.fulfill({ json: {
        id: 1, email: 'new@example.test', role: 'user', username: 'new', first_name: '', last_name: '',
        must_change_password: true, has_usable_password: false, memberships: [], privileged_mfa: 'sign_in',
    } }))
    await page.goto('/')
    await page.getByRole('link', { name: 'Forgot your password?' }).click()
    await expect(page).toHaveURL(/\/forgot-password$/)
})

for (const width of [1360, 400]) {
    test(`privileged enrollment isolates the shell and displays recovery codes at ${width}px`, async ({ page }) => {
        await page.setViewportSize({ width, height: 850 })
        const unexpected: string[] = []
        page.on('pageerror', error => unexpected.push(error.message))
        await page.route('**/api/v1/**', route => {
            const path = new URL(route.request().url()).pathname
            if (path === '/api/v1/auth/me/') return route.fulfill({ json: {
                id: 1, email: 'admin@example.test', role: 'admin', username: 'admin', first_name: 'Test',
                last_name: 'Admin', must_change_password: false, preferred_zev: null, memberships: [], privileged_mfa: 'enrol',
            } })
            if (path === '/api/v1/auth/me/mfa/totp/') return route.fulfill({ json: {
                qr_svg: '<svg></svg>', secret: 'EXAMPLE', provisioning_uri: 'otpauth://example',
            } })
            if (path === '/api/v1/auth/me/mfa/totp/confirm/') return route.fulfill({ json: {
                recovery_codes: ['example-one', 'example-two'],
            } })
            unexpected.push(path)
            return route.fulfill({ json: {} })
        })
        await page.goto('/account?tab=security')
        await expect(page.getByRole('heading', { level: 1 })).toHaveText('Set up two-factor authentication')
        await expect(page.getByRole('button', { name: 'Add a passkey' })).toBeVisible()
        await page.getByRole('button', { name: 'Set up two-factor authentication' }).click()
        await page.locator('input[autocomplete="one-time-code"]').fill('123456')
        await page.locator('form button[type="submit"]').click()
        await expect(page.getByTestId('recovery-codes')).toContainText('example-two')
        await expect(page.getByText(/Sign out and sign in again/)).toBeVisible()
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
        expect(unexpected).toEqual([])
    })
}
