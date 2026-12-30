import { expect, test } from '@playwright/test'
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
