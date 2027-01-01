import { expect, test } from '@playwright/test'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en-CH' })

for (const expiry of ['before load', 'during entry']) {
    test(`passwordless setup expiring ${expiry} leads to password recovery`, async ({ page }) => {
        const unexpected: string[] = []
        let expired = expiry === 'before load'
        await page.route('**/api/v1/**', route => {
            if (route.request().url().endsWith('/auth/me/set-initial-password/')) {
                expired = true
                return route.fulfill({ status: 403, json: { code: 'privileged_mfa_required' } })
            }
            if (!route.request().url().endsWith('/auth/me/')) unexpected.push(route.request().url())
            return route.fulfill({ json: {
                id: 1, email: 'new@example.test', role: 'user', username: 'new', first_name: '', last_name: '',
                must_change_password: true, has_usable_password: false, memberships: [],
                privileged_mfa: expired ? 'sign_in' : 'password',
                session_context: 'setup', session_remaining_seconds: 90,
            } })
        })
        await page.goto('/')
        if (expiry === 'during entry') {
            await expect(page.getByText(/Your session ends soon/)).toBeVisible()
            await page.locator('input[name="newPassword"]').fill('Example-Only-2026')
            await page.locator('input[name="confirmPassword"]').fill('Example-Only-2026')
            await page.locator('form button[type="submit"]').click()
        }
        const recovery = page.getByRole('link', { name: 'Forgot your password?' })
        await expect(recovery).toBeVisible()
        expect(unexpected).toEqual([])
        await recovery.click()
        await expect(page).toHaveURL(/\/forgot-password$/)
    })
}

test('expired enrolment replaces the factor controls with a new sign-in', async ({ page }) => {
    await page.route('**/api/v1/auth/me/', route => route.fulfill({ json: {
        id: 1, role: 'admin', must_change_password: false, memberships: [], privileged_mfa: 'enrol',
    } }))
    await page.route('**/api/v1/auth/me/mfa/totp/', route =>
        route.fulfill({ status: 403, json: { code: 'privileged_mfa_required' } }))
    await page.goto('/')
    await page.getByRole('button', { name: 'Set up two-factor authentication' }).click()
    await expect(page.getByRole('link', { name: 'Sign in to openZEV' })).toHaveAttribute('href', '/login')
    await expect(page.getByRole('button', { name: 'Add a passkey' })).toHaveCount(0)
})

for (const width of [1360, 400]) {
    test(`privileged enrollment isolates the shell and displays recovery codes at ${width}px`, async ({ page }) => {
        await page.setViewportSize({ width, height: 850 })
        const unexpected: string[] = []
        const setupRequests: string[] = []
        page.on('pageerror', error => unexpected.push(error.message))
        await page.route('**/api/v1/**', route => {
            const path = new URL(route.request().url()).pathname
            if (path === '/api/v1/auth/me/') return route.fulfill({ json: {
                id: 1, email: 'admin@example.test', role: 'admin', username: 'admin', first_name: 'Test',
                last_name: 'Admin', must_change_password: false, preferred_zev: null, memberships: [], privileged_mfa: 'enrol',
                session_context: 'setup', session_remaining_seconds: 90,
            } })
            const proof = route.request().headers()['x-reauth-token']
            if (path === '/api/v1/auth/me/mfa/totp/') {
                if (!proof) {
                    setupRequests.push('challenge')
                    return route.fulfill({ status: 403, json: {
                        code: 'reauth_required', detail: 'Confirm your identity to continue.',
                        params: { user_id: '1', challenge: 'totp-setup', methods: ['password'] },
                    } })
                }
                setupRequests.push('retry')
                expect(proof).toBe('setup-proof')
                return route.fulfill({ json: {
                    qr_svg: '<svg></svg>', secret: 'EXAMPLE', provisioning_uri: 'otpauth://example',
                } })
            }
            expect(proof).toBeUndefined()
            if (path === '/api/v1/auth/me/reauth/') {
                setupRequests.push('verify')
                expect(route.request().postDataJSON()).toEqual({
                    challenge: 'totp-setup', method: 'password', password: 'example-password',
                })
                return route.fulfill({ json: { proof: 'setup-proof' } })
            }
            if (path === '/api/v1/auth/me/mfa/totp/confirm/') return route.fulfill({ json: {
                recovery_codes: ['example-one', 'example-two'],
            } })
            unexpected.push(path)
            return route.fulfill({ json: {} })
        })
        await page.goto('/account?tab=security')
        await expect(page.getByRole('heading', { level: 1 })).toHaveText('Set up two-factor authentication')
        await expect(page.getByText(/Your session ends soon/)).toBeVisible()
        await expect(page.getByRole('button', { name: 'Add a passkey' })).toBeVisible()
        await expect(page.getByRole('button', { name: 'Sign out on all devices' })).toBeVisible()
        await page.getByRole('button', { name: 'Set up two-factor authentication' }).click()
        const dialog = page.getByRole('dialog', { name: 'Confirm your identity' })
        await dialog.getByLabel('Password').fill('example-password')
        await dialog.getByRole('button', { name: 'Confirm', exact: true }).click()
        await page.locator('input[autocomplete="one-time-code"]').fill('123456')
        await page.locator('form button[type="submit"]').click()
        await expect(page.getByTestId('recovery-codes')).toContainText('example-two')
        await expect(page.getByRole('link', { name: 'Sign in to openZEV' })).toHaveAttribute('href', '/login')
        expect(setupRequests).toEqual(['challenge', 'verify', 'retry'])
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
        expect(unexpected).toEqual([])
    })
}
