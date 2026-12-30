import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider, QueryObserver } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { waitForCondition } from './helpers/waitForCondition'
import { deferred } from './pdf-test-utils'

const api = vi.hoisted(() => {
    const current = { subject: 'Default subject', body: 'Default body', is_customized: false }
    return {
        current,
        currentSession: true,
        fetch: vi.fn(async () => ({ template_key: 'invoice_email', ...current, fields: [] })),
        save: vi.fn(async (_key: string, subject: string, body: string) => {
            Object.assign(current, { subject, body, is_customized: true })
            return { template_key: 'invoice_email', ...current, detail: 'saved' }
        }),
        reset: vi.fn(async () => {
            Object.assign(current, { subject: 'Default subject', body: 'Default body', is_customized: false })
            return { template_key: 'invoice_email', ...current, detail: 'reset' }
        }),
    }
})

const toastSpy = vi.hoisted(() => vi.fn())

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string, options?: { value?: number }) =>
    options?.value === undefined ? key : `${key} ${options.value}` }) }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ isCurrentSession: () => api.currentSession }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: toastSpy }) }))
vi.mock('../src/lib/api/invoices', () => ({
    fetchEmailTemplate: api.fetch,
    updateEmailTemplate: api.save,
    resetEmailTemplate: api.reset,
}))

import { AdminEmailTemplatesPage } from '../src/pages/AdminEmailTemplatesPage'
import { queryKeys } from '../src/lib/api/queryKeys'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const cleanups: (() => void)[] = []
afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => cleanup())
    Object.assign(api.current, { subject: 'Default subject', body: 'Default body', is_customized: false })
    api.currentSession = true
    api.fetch.mockReset()
    api.save.mockReset()
    api.reset.mockReset()
    toastSpy.mockClear()
})

async function renderEditor(client = new QueryClient({ defaultOptions: { queries: { retry: false } } })) {
    const container = document.createElement('div')
    document.body.append(container)
    const root = createRoot(container)
    await act(async () => root.render(createElement(MantineProvider, null,
        createElement(QueryClientProvider, { client },
            createElement(AdminEmailTemplatesPage, { template: 'invoice_email' }),
        ),
    )))
    await waitForCondition(() => !!container.querySelector('.template-source'), 'the template editor')
    function leave() {
        act(() => root.unmount())
        container.remove()
    }
    cleanups.push(() => { if (container.isConnected) leave(); client.clear() })
    return { container, client, leave }
}

function editSubject(subject: HTMLInputElement, value: string) {
    act(() => {
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(subject, value)
        subject.dispatchEvent(new Event('input', { bubbles: true }))
    })
}

function buttonByLabel(scope: ParentNode, label: string) {
    return Array.from(scope.querySelectorAll('button')).find(candidate => candidate.textContent === label)
}

async function clickButton(scope: ParentNode, label: string) {
    const button = buttonByLabel(scope, label)
    if (!button) throw new Error(`Missing button: ${label}`)
    await act(async () => { button.click() })
}

async function respondToReset(container: HTMLElement, action: 'confirm' | 'cancel') {
    await clickButton(container, 'admin.resetBuiltIn')
    const dialog = container.querySelector('[role="dialog"]')
    expect(dialog?.querySelector('h3')?.textContent).toBe('admin.resetBuiltInConfirmTitle')
    expect(api.reset).not.toHaveBeenCalled()
    await clickButton(dialog!, action === 'confirm' ? 'admin.resetBuiltIn' : 'common.cancel')
}

describe('platform email template source', () => {
    it('protects unsaved edits on reload and leaves unchanged or reverted defaults alone', async () => {
        const { container } = await renderEditor()
        const subject = container.querySelector<HTMLInputElement>('.card input')!
        const save = container.querySelector<HTMLButtonElement>('button.button-primary')!
        const canUnload = () => window.dispatchEvent(new Event('beforeunload', { cancelable: true }))
        expect(container.textContent).toContain('admin.platformInvoiceEmailScope')
        expect(save.disabled).toBe(true)
        expect(canUnload()).toBe(true)
        editSubject(subject, 'Draft')
        expect(save.disabled).toBe(false)
        expect(canUnload()).toBe(false)
        editSubject(subject, 'Default subject')
        expect(save.disabled).toBe(true)
        expect(canUnload()).toBe(true)
        save.click()
        expect(api.save).not.toHaveBeenCalled()
    })

    it('clears active and cached translations after a save, even if the active refresh fails', async () => {
        const { container, client } = await renderEditor()
        const german = queryKeys.admin.emailTemplate('invoice_email', 'de')
        const french = queryKeys.admin.emailTemplate('invoice_email', 'fr')
        client.setQueryData(german, { subject: 'Rechnung' })
        client.setQueryData(french, { subject: 'Facture' })
        const preview = new QueryObserver(client, {
            queryKey: german, staleTime: Infinity, queryFn: async () => { throw new Error('offline') },
        })
        const unsubscribe = preview.subscribe(() => {})
        cleanups.unshift(unsubscribe)
        const save = container.querySelector<HTMLButtonElement>('button.button-primary')!
        editSubject(container.querySelector<HTMLInputElement>('.card input')!, 'Custom')
        await act(async () => { save.click() })
        await waitForCondition(() => !!container.textContent?.includes('admin.customInvoiceEmailScope'), 'updated scope')
        expect(container.textContent).not.toContain('admin.platformInvoiceEmailScope')
        expect(save.disabled).toBe(true)
        expect(api.save).toHaveBeenCalledWith('invoice_email', 'Custom', 'Default body')
        expect(client.getQueryData(french)).toBeUndefined()
        expect(preview.getCurrentResult().isError).toBe(true)
        expect(preview.getCurrentResult().data).toBeUndefined()
    })

    it('retains and focuses a subject over the limit, then accepts exactly 500 Unicode characters', async () => {
        const { container } = await renderEditor()
        const subject = container.querySelector<HTMLInputElement>('.card input')!
        const save = container.querySelector<HTMLButtonElement>('button.button-primary')!
        const limit = '📄'.repeat(500)
        editSubject(subject, limit + 'x')
        await act(async () => { save.click() })
        expect(api.save).not.toHaveBeenCalled()
        expect(subject.value).toBe(limit + 'x')
        expect(document.activeElement).toBe(subject)
        expect(subject.getAttribute('aria-invalid')).toBe('true')
        expect(document.getElementById(subject.getAttribute('aria-describedby')!)?.textContent)
            .toBe('pages.zevSettings.validation.emailSubjectTooLong 500')
        editSubject(subject, limit)
        expect(subject.hasAttribute('aria-invalid')).toBe(false)
        await act(async () => { save.click() })
        expect(api.save).toHaveBeenCalledWith('invoice_email', limit, 'Default body')
    })

    it('associates a coded limit rejection from the API with the subject', async () => {
        const { container } = await renderEditor()
        const subject = container.querySelector<HTMLInputElement>('.card input')!
        editSubject(subject, 'Edited subject')
        api.save.mockRejectedValueOnce({ isAxiosError: true, response: { data: {
            code: 'email_template_subject_too_long', params: { limit: 500 }, detail: 'Maximum 500 characters.',
        } } })
        await act(async () => { container.querySelector<HTMLButtonElement>('button.button-primary')!.click() })
        await waitForCondition(() => document.activeElement === subject, 'focus on the rejected subject')
        expect(subject.value).toBe('Edited subject')
        expect(subject.getAttribute('aria-invalid')).toBe('true')
        expect(document.getElementById(subject.getAttribute('aria-describedby')!)?.textContent).toContain('500')
        expect(container.querySelectorAll('[role="alert"]')).toHaveLength(1)
        expect(toastSpy).not.toHaveBeenCalled()

        api.save.mockRejectedValueOnce(new Error('offline'))
        const save = container.querySelector<HTMLButtonElement>('button.button-primary')!
        save.focus()
        await act(async () => { save.click() })
        await waitForCondition(() => !!container.querySelector('.error-banner'), 'the new failure')
        expect(subject.hasAttribute('aria-invalid')).toBe(false)
        expect(document.activeElement).not.toBe(subject)
    })

    it.each([true, false])('reports a late failure only to the original session (current: %s)', async (currentSession) => {
        const pending = deferred<Awaited<ReturnType<typeof api.save>>>()
        api.save.mockReturnValueOnce(pending.promise)
        const { container, client, leave } = await renderEditor()
        const subject = container.querySelector<HTMLInputElement>('.card input')!
        editSubject(subject, 'Draft')
        await act(async () => { container.querySelector<HTMLButtonElement>('button.button-primary')!.click() })
        await waitForCondition(() => subject.disabled, 'a pending save')
        leave()
        api.currentSession = currentSession
        await act(async () => { pending.reject(new Error('late failure')) })
        const reopened = await renderEditor(client)
        if (currentSession) {
            expect(toastSpy).toHaveBeenCalledWith('admin.templateWriteFailed', 'error')
            expect(reopened.container.querySelector('[role="alert"]')?.textContent).toContain('admin.templateWriteFailed')
            await act(async () => { reopened.container.querySelector<HTMLButtonElement>('[role="alert"] button')!.click() })
            await waitForCondition(() => !reopened.container.querySelector('[role="alert"]'), 'dismissed failure')
        } else {
            expect(toastSpy).not.toHaveBeenCalled()
            expect(reopened.container.querySelector('[role="alert"]')).toBeNull()
        }
    })

    it('ignores success from a previous session after departure', async () => {
        const pending = deferred<Awaited<ReturnType<typeof api.save>>>()
        api.save.mockReturnValueOnce(pending.promise)
        const { container, client, leave } = await renderEditor()
        editSubject(container.querySelector<HTMLInputElement>('.card input')!, 'Draft')
        await act(async () => { container.querySelector<HTMLButtonElement>('button.button-primary')!.click() })
        leave()
        api.currentSession = false
        const key = queryKeys.admin.emailTemplate('invoice_email')
        client.setQueryData(key, { subject: 'New session' })
        await act(async () => { pending.resolve({ ...api.current, template_key: 'invoice_email', subject: 'Draft', detail: 'saved' }) })
        expect(client.getQueryData(key)).toEqual({ subject: 'New session' })
        expect(toastSpy).not.toHaveBeenCalled()
    })

    it('shows a pending reset on the correct button after the editor reopens', async () => {
        Object.assign(api.current, { is_customized: true, subject: 'Saved override' })
        const pending = deferred<Awaited<ReturnType<typeof api.reset>>>()
        api.reset.mockReturnValueOnce(pending.promise)
        const { container, client, leave } = await renderEditor()
        await respondToReset(container, 'confirm')
        expect(api.reset).toHaveBeenCalledTimes(1)
        leave()
        const reopened = await renderEditor(client)
        expect(buttonByLabel(reopened.container, 'admin.templateResetting')?.disabled).toBe(true)
        expect(buttonByLabel(reopened.container, 'common.save')?.disabled).toBe(true)
        expect(reopened.container.textContent).not.toContain('common.saving')
        expect(window.dispatchEvent(new Event('beforeunload', { cancelable: true }))).toBe(false)
        await act(async () => { pending.reject(new Error('offline')) })
        await waitForCondition(() => !!reopened.container.querySelector('[role="alert"]'), 'reset failure on return')
        expect(reopened.container.querySelector<HTMLInputElement>('.card input')!.value).toBe('Saved override')
        expect(toastSpy).toHaveBeenCalledWith('admin.templateWriteFailed', 'error')
    })

    it('refetches the catalog if a late update cancels the first request after eviction', async () => {
        const pending = deferred<Awaited<ReturnType<typeof api.save>>>()
        api.save.mockReturnValueOnce(pending.promise)
        const { container, client, leave } = await renderEditor()
        editSubject(container.querySelector<HTMLInputElement>('.card input')!, 'Saved subject')
        await act(async () => { container.querySelector<HTMLButtonElement>('button.button-primary')!.click() })
        leave()
        const queryKey = queryKeys.admin.emailTemplate('invoice_email')
        client.removeQueries({ queryKey })
        const fetch = vi.fn().mockReturnValueOnce(new Promise(() => {})).mockResolvedValue({ fields: [] })
        const reopened = new QueryObserver(client, { queryKey, queryFn: fetch })
        cleanups.unshift(reopened.subscribe(() => {}))
        await act(async () => {
            pending.resolve({ ...api.current, template_key: 'invoice_email', subject: 'Saved subject', detail: 'saved' })
        })
        await waitForCondition(() => reopened.getCurrentResult().isSuccess, 'replacement catalog')
        expect(fetch).toHaveBeenCalledTimes(2)
    })

    it('keeps a dirty editor through refetch, then confirms reset of the saved override', async () => {
        const { container, client } = await renderEditor()
        const subject = container.querySelector<HTMLInputElement>('.card input')!
        expect(container.textContent).toContain('templates.source.builtIn')
        expect(buttonByLabel(container, 'admin.resetBuiltIn')).toBeUndefined()

        editSubject(subject, 'Draft subject')
        await act(async () => client.invalidateQueries())
        expect(subject.value).toBe('Draft subject')
        expect(container.textContent).toContain('templates.source.builtIn')

        await clickButton(container, 'common.save')
        await waitForCondition(() => !!container.textContent?.includes('templates.source.customized'), 'the saved override')

        await respondToReset(container, 'cancel')
        expect(container.querySelector('[role="dialog"]')).toBeNull()
        expect(api.reset).not.toHaveBeenCalled()
        expect(subject.value).toBe('Draft subject')

        await respondToReset(container, 'confirm')
        await waitForCondition(() => !!container.textContent?.includes('templates.source.builtIn'), 'the built-in template')
        expect(api.reset).toHaveBeenCalledTimes(1)
        expect(subject.value).toBe('Default subject')
    })

    it('keeps a successful save and reset after a failed refresh', async () => {
        const { container, client } = await renderEditor()
        const subject = container.querySelector<HTMLInputElement>('.card input')!
        editSubject(subject, 'Saved subject')
        await clickButton(container, 'common.save')
        await waitForCondition(() => !!container.textContent?.includes('templates.source.customized'), 'the saved override')
        api.fetch.mockRejectedValueOnce(new Error('refresh failed'))
        await act(async () => { await client.invalidateQueries() })
        expect(subject.value).toBe('Saved subject')
        expect(container.textContent).toContain('templates.source.customized')

        await respondToReset(container, 'confirm')
        await waitForCondition(() => !!container.textContent?.includes('templates.source.builtIn'), 'the built-in template')
        api.fetch.mockRejectedValueOnce(new Error('refresh failed'))
        await act(async () => { await client.invalidateQueries() })
        expect(subject.value).toBe('Default subject')
        expect(container.textContent).toContain('templates.source.builtIn')
    })

    it('reports a failed save once and retains the draft', async () => {
        const { container } = await renderEditor()
        const subject = container.querySelector<HTMLInputElement>('.card input')!
        editSubject(subject, 'Draft subject')
        api.save.mockRejectedValueOnce(new Error('save failed'))
        await clickButton(container, 'common.save')
        expect(container.querySelectorAll('.error-banner[role="alert"]')).toHaveLength(1)
        expect(toastSpy).not.toHaveBeenCalledWith('common.error', 'error')
        expect(subject.value).toBe('Draft subject')
    })

    it('shows the server validation message without altering template variable names', async () => {
        const { container } = await renderEditor()
        const editor = container.querySelector<HTMLInputElement>('.card input')!
        editSubject(editor, 'Draft subject')
        const draft = editor.value
        const message = 'Template rendering error: Unknown variable participant.emali.'
        api.save.mockRejectedValueOnce({ isAxiosError: true, response: { data: { error: message } } })
        await clickButton(container, 'common.save')
        expect(container.querySelector('[role="alert"]')?.textContent).toBe(message)
        expect(container.querySelectorAll('[role="alert"]')).toHaveLength(1)
        expect(editor.value).toBe(draft)
        expect(toastSpy).not.toHaveBeenCalled()
    })

})
