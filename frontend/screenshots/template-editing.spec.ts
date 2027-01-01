import { expect, test, type Page } from '@playwright/test'
import { fileURLToPath } from 'node:url'
import { assertPdfLoaded } from './helpers'
import { mockApi } from './page-anatomy-fixtures'

test.use({ storageState: { cookies: [], origins: [] }, locale: 'en' })

const fields = [{
    group_key: 'invoice',
    fields: [{ variable: '{invoice_number}', description_key: 'admin.emailTemplates.fields.invoiceNumber' }],
}]

for (const role of ['manager', 'admin'] as const) {
    test(`Enter in the field search keeps a ${role}’s pending community edits local`, async ({ page }) => {
        const errors = await mockApi(page, { role })
        const writes: unknown[] = []
        await page.route('**/api/v1/zev/zevs/42/', route => {
            const draft = route.request().postDataJSON()
            writes.push(draft)
            return route.fulfill({ json: { id: '42', ...draft } })
        })
        await page.route('**/invoices/email-template/invoice_email/**', route => {
            const language = new URL(route.request().url()).searchParams.get('language')
            return route.fulfill({ json: {
                template_key: 'invoice_email', subject: language === 'de' ? 'Rechnung' : 'Invoice',
                body: 'Text', is_customized: false, fields,
            } })
        })
        await page.goto(role === 'manager' ? '/zev-settings/general' : '/admin/zevs')
        if (role === 'admin') await page.getByRole('button', { name: 'Edit: Review ZEV' }).click()
        await page.locator('[data-zev-field="name"] input').fill('Draft name')
        if (role === 'manager') await page.getByRole('tab', { name: 'Documents & emails' }).click()
        await expect(page.locator('[data-zev-field="email_subject_template"]')).toContainText('Rechnung')
        await page.getByRole('button', { name: 'Insert field' }).click()
        const search = page.getByRole('searchbox', { name: 'Search fields' })
        await search.fill('invoice')
        await search.press('Enter')
        await expect(search).toBeFocused()
        await page.getByRole('button', { name: '{invoice_number}' }).press('Enter')
        await expect(page.locator('[data-zev-field="email_body_template"] textarea')).toHaveValue('Text\n{invoice_number}')
        expect(writes).toEqual([])

        if (role === 'manager') {
            await page.getByRole('button', { name: 'Save', exact: true }).click()
        } else {
            await page.locator('[data-zev-field="name"] input').press('Enter')
        }
        await expect.poll(() => writes).toEqual([expect.objectContaining({
            name: 'Draft name', email_body_template: 'Text\n{invoice_number}',
        })])
        expect(errors).toEqual([])
    })
}

async function templateHub(page: Page) {
    const errors = await mockApi(page)
    const writes: unknown[] = []
    const pending = Promise.withResolvers<void>()
    let invoice = { subject: 'Invoice', body: 'Dear participant', is_customized: false }
    await page.route('**/invoices/email-template/**', async route => {
        const request = route.request()
        const key = new URL(request.url()).pathname.split('/').at(-2)
        if (request.method() === 'PATCH') {
            writes.push(request.postDataJSON())
            await pending.promise
            invoice = { ...request.postDataJSON(), is_customized: true }
        }
        const template = key === 'invoice_email' ? invoice : { subject: 'Welcome', body: 'Hello', is_customized: false }
        await route.fulfill({ json: { template_key: key, ...template, fields, detail: 'Saved' } })
    })
    return {
        errors, writes, pending,
        subject: page.getByRole('textbox', { name: 'Subject:', exact: true }),
        save: page.getByRole('button', { name: 'Save', exact: true }),
        email: page.getByRole('tablist', { name: 'Email' }).getByRole('tab', { name: 'Invoice' }),
        onboarding: page.getByRole('tab', { name: 'Onboarding' }),
        dialog: page.getByRole('dialog', { name: 'Discard changes?' }),
    }
}

async function expectTemplateHubHeader(page: Page) {
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Templates')
    await expect(page).toHaveTitle('Templates · Platform administration – openZEV')
}

test('email edits survive tab changes and browser history when the user stays', async ({ page }) => {
    const { subject, save, email, onboarding, dialog, errors, writes } = await templateHub(page)
    await page.goto('/admin/templates/email')
    await expect(subject).toHaveValue('Invoice')
    await expectTemplateHubHeader(page)
    await expect(save).toBeDisabled()
    await page.getByRole('link', { name: /Accounts/ }).click()
    await expect(page).toHaveURL(/\/admin\/accounts$/)
    await page.goBack()
    await expect(subject).toHaveValue('Invoice')
    await subject.fill('X'.repeat(499))
    await page.getByRole('button', { name: '{invoice_number}' }).click()
    await save.click()
    await expect(subject).toBeFocused()
    await expect(subject).toHaveAccessibleDescription(/500 characters/)
    expect(writes).toEqual([])

    await subject.fill('Draft invoice')
    await onboarding.click()
    await dialog.getByRole('button', { name: 'Keep editing' }).click()
    await expect(subject).toHaveValue('Draft invoice')
    await expect(email).toHaveAttribute('aria-selected', 'true')
    await page.goForward()
    await expect(dialog).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(subject).toHaveValue('Draft invoice')
    expect(errors).toEqual([])
})

test('the mobile drawer leaves the draft prompt focusable and usable', async ({ page }) => {
    await page.setViewportSize({ width: 400, height: 860 })
    const { subject, dialog, errors } = await templateHub(page)
    await page.goto('/admin/templates/email')
    await expect(subject).toHaveValue('Invoice')
    await subject.fill('Draft invoice')
    const accounts = page.getByRole('link', { name: /Accounts/ })
    const menu = page.getByRole('button', { name: 'Menu', exact: true })
    await menu.click()
    await accounts.click()
    await expect(dialog).toBeFocused()
    await dialog.getByRole('button', { name: 'Keep editing' }).click()
    await expect(dialog).toHaveCount(0)
    await expect(subject).toHaveValue('Draft invoice')
    if (await menu.getAttribute('aria-expanded') === 'false') await menu.click()
    await accounts.click()
    await dialog.getByRole('button', { name: 'Discard' }).click()
    await expect(page).toHaveURL(/\/admin\/accounts$/)
    expect(errors).toEqual([])
})

test('a reopened editor waits for its own save to complete', async ({ page }) => {
    const { subject, save, email, onboarding, dialog, pending, writes, errors } = await templateHub(page)
    await page.goto('/admin/templates/email')
    await expect(subject).toHaveValue('Invoice')
    await subject.fill('Draft invoice')
    await save.click()
    try {
        await expect(subject).toBeDisabled()
        await onboarding.click()
        await expect(dialog).toContainText('may still complete')
        await dialog.getByRole('button', { name: 'Discard' }).click()
        await expect(subject).toHaveValue('Welcome')
        await expect(subject).toBeEnabled()
        await email.click()
        await expect(subject).toBeDisabled()
    } finally {
        pending.resolve()
    }
    await expect(subject).toBeEnabled()
    await expect(subject).toHaveValue('Draft invoice')
    await expect(save).toBeDisabled()
    expect(writes).toEqual([{ subject: 'Draft invoice', body: 'Dear participant' }])
    expect(errors).toEqual([])
})

test('a write failure cancels the discard prompt and returns focus to the draft', async ({ page }) => {
    const { subject, save, onboarding, dialog, pending } = await templateHub(page)
    await page.route('**/invoices/email-template/invoice_email/', async route => {
        if (route.request().method() !== 'PATCH') return route.fallback()
        await pending.promise
        await route.fulfill({ status: 400, json: { error: 'Rejected draft' } })
    })
    await page.goto('/admin/templates/email')
    await expect(subject).toHaveValue('Invoice')
    await subject.fill('Draft invoice')
    await save.click()
    try {
        await onboarding.click()
        await expect(dialog).toContainText('may still complete')
    } finally {
        pending.resolve()
    }
    await expect(dialog).toHaveCount(0)
    await expect(page.getByRole('alert')).toContainText('Rejected draft')
    await expect(subject).toBeFocused()
    await expect(subject).toHaveValue('Draft invoice')
    await onboarding.click()
    await dialog.getByRole('button', { name: 'Discard' }).click()
    await expect(subject).toHaveValue('Welcome')
})

test('a PDF draft survives navigation to the same editor and prompts before switching', async ({ page }) => {
    const { subject, save, email, dialog, errors } = await templateHub(page)
    await page.route('**/invoices/pdf-template/', route => route.fulfill({ json: {
        template_name: 'invoice', content: '<p>Invoice</p>', is_customized: false, fields: [],
    } }))
    await page.route('**/invoices/preview-pdf-template/', route => route.fulfill({
        contentType: 'application/pdf', path: fileURLToPath(new URL('./fixtures/pdf-helper.pdf', import.meta.url)),
    }))
    await page.goto('/admin/templates/pdf')
    await expect(page.locator('iframe.pdf-preview-frame')).toBeVisible()
    await assertPdfLoaded(page)
    await expectTemplateHubHeader(page)
    await expect(save).toBeDisabled()
    await page.getByRole('button', { name: 'Back to editor' }).click()
    const source = page.locator('textarea.template-editor')
    await source.fill('Draft PDF')
    await page.getByRole('link', { name: /Templates/ }).click()
    await expect(page).toHaveURL(/\/admin\/templates$/)
    await expect(dialog).toHaveCount(0)
    await expect(source).toHaveValue('Draft PDF')
    await email.click()
    await dialog.getByRole('button', { name: 'Keep editing' }).click()
    await expect(source).toHaveValue('Draft PDF')
    await email.click()
    await dialog.getByRole('button', { name: 'Discard' }).click()
    await expect(subject).toHaveValue('Invoice')
    expect(errors).toEqual([])
})
