import { MantineProvider } from '@mantine/core'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { setInputValue } from './helpers/render'
import { queryKeys } from '../src/lib/api/queryKeys'
import { deferred, flush } from './pdf-test-utils'
import { waitForCondition } from './helpers/waitForCondition'
import type { DeliveryResult, Participant } from '../src/types/api'
import type { Recipients } from '../src/features/inbox/AudienceFields'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/features/tariffs/ElcomComparison', () => ({ ElcomComparison: () => null }))
vi.mock('../src/lib/appSettings', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../src/lib/appSettings')>()),
    useAppSettings: () => ({ settings: { date_format_short: 'DD.MM.YYYY' }, isLoading: false, isError: false }),
}))
vi.mock('../src/lib/api/inbox', () => ({ uploadInboxDocument: vi.fn(), issueAnnualStatements: vi.fn() }))

import { UploadDocumentDialog } from '../src/features/inbox/UploadDocumentDialog'
import { IssueReportsDialog } from '../src/features/inbox/IssueReportsDialog'
import * as inboxApi from '../src/lib/api/inbox'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

const ready: Recipients = { status: 'ready', participants: [{ id: 'p1', first_name: 'Anna', last_name: 'A' } as Participant] }
const empty: Recipients = { status: 'ready', participants: [] }

function render(Dialog = UploadDocumentDialog, initial: Recipients = ready) {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    const client = new QueryClient()
    const onClose = vi.fn()
    const update = (recipients: Recipients) => act(() => root.render(createElement(
        MantineProvider, null,
        createElement(
            QueryClientProvider, { client },
            createElement(Dialog, { onClose, zevId: 'z1', recipients }),
        ),
    )))
    update(initial)
    return { client, update, onClose, unmount: () => { act(() => root.unmount()); client.clear(); container.remove() } }
}

const close = () => act(() => document.querySelector<HTMLButtonElement>('.form-modal-close')!.click())
const selectAudience = () => act(() => document.querySelectorAll<HTMLInputElement>('input[type="radio"]')[1].click())
const submit = () => document.querySelector('button[type="submit"]') as HTMLButtonElement
const text = () => document.body.textContent ?? ''

function fillUpload() {
    const title = document.querySelector<HTMLInputElement>('input[type="text"]')!
    const input = document.querySelector<HTMLInputElement>('input[type="file"]')!
    const choose = (name: string) => {
        Object.defineProperty(input, 'files', { configurable: true, value: [new File(['sample'], name)] })
        input.dispatchEvent(new Event('change', { bubbles: true }))
    }
    act(() => {
        setInputValue(title, 'House rules')
        choose('notice.pdf')
    })
    return { title, input, choose }
}

describe('UploadDocumentDialog', () => {
    afterEach(() => { vi.clearAllMocks(); onlineManager.setOnline(true) })

    it('keeps the submit button live and names what is missing, by the field, after the first submit', async () => {
        const { unmount } = render()
        expect(submit().disabled).toBe(false)
        expect(text()).not.toContain('inbox.upload.error.title')

        await act(async () => { submit().click() })
        await flush()

        expect(text()).toContain('inbox.upload.error.title')
        expect(text()).toContain('inbox.upload.error.file')
        expect(inboxApi.uploadInboxDocument).not.toHaveBeenCalled()
        unmount()
    })

    it('asks for at least one participant when only chosen ones should receive it', async () => {
        const { unmount } = render()
        const selected = document.querySelectorAll('input[type="radio"]')[1] as HTMLInputElement
        await act(async () => { selected.click() })

        await act(async () => { submit().click() })
        await flush()

        expect(text()).toContain('inbox.audience.required')
        unmount()
    })

    it('shows a server rejection at the file input and clears it for a replacement', async () => {
        vi.mocked(inboxApi.uploadInboxDocument).mockRejectedValueOnce({
            isAxiosError: true,
            response: { status: 400, data: { code: 'inbox_pdf_invalid', detail: 'Invalid PDF.', file: ['Invalid PDF.'] } },
        })
        const { unmount } = render()
        const { title, input, choose } = fillUpload()
        await act(async () => { submit().click() })
        await flush()
        expect(input.getAttribute('aria-invalid')).toBe('true')
        expect(input.closest('label')?.querySelector('[role="alert"]')).toBeTruthy()
        act(() => choose('new.pdf'))
        expect(input.hasAttribute('aria-invalid')).toBe(false)
        expect(title.value).toBe('House rules')
        unmount()
    })

    it('requires an explicit retry after a failed offline submission', async () => {
        const send = vi.mocked(inboxApi.uploadInboxDocument)
        send.mockRejectedValueOnce({ isAxiosError: true })
        const { unmount } = render()
        onlineManager.setOnline(false)
        fillUpload()
        await act(async () => { submit().click() })
        await flush()
        expect(text()).toContain('common.offlineSave')
        expect(document.querySelector<HTMLButtonElement>('.form-modal-close')!.disabled).toBe(false)
        await act(async () => { onlineManager.setOnline(true) })
        await flush()
        expect(send).not.toHaveBeenCalled()
        await act(async () => { submit().click() })
        await flush()
        expect(send).toHaveBeenCalledTimes(1)
        expect(text()).toContain('inbox.upload.problem.unconfirmed')
        unmount()
    })

    it('refreshes the outbox for an uncertain delivery but distinguishes a failed check', async () => {
        const { client, unmount } = render()
        const key = queryKeys.inbox.list('outbox')
        client.setQueryData(key, [])
        vi.mocked(inboxApi.uploadInboxDocument)
            .mockRejectedValueOnce({
                isAxiosError: true,
                response: { status: 503, data: { code: 'inbox_check_unavailable', detail: 'Retry later.' } },
            })
            .mockRejectedValueOnce({ isAxiosError: true, response: { status: 502, data: { file: ['unexpected'] } } })
        const { choose } = fillUpload()
        await act(async () => { submit().click() })
        await flush()
        expect(text()).toContain('inbox.upload.problem.unavailable')
        expect(client.getQueryState(key)?.isInvalidated).toBe(false)
        await act(async () => { submit().click() })
        await flush()
        expect(text()).toContain('inbox.upload.problem.unconfirmed')
        expect(client.getQueryState(key)?.isInvalidated).toBe(true)
        act(() => choose('another.pdf'))
        expect(text()).toContain('inbox.upload.problem.unconfirmed')
        unmount()
    })

    it('guards a pending delivery from dismissal and explains a proxy size limit', async () => {
        const request = deferred<never>()
        vi.mocked(inboxApi.uploadInboxDocument).mockReturnValueOnce(request.promise)
        const { unmount } = render()
        const { input } = fillUpload()
        await act(async () => { submit().click() })
        await flush()
        const close = document.querySelector<HTMLButtonElement>('.form-modal-close')!
        expect(close.disabled).toBe(true)
        expect(input.disabled).toBe(true)
        await act(async () => { request.reject({ isAxiosError: true, response: { status: 413 } }) })
        await flush()
        expect(close.disabled).toBe(false)
        expect(input.closest('label')?.textContent).toContain('inbox.upload.problem.serverLimit')
        unmount()
    })
})

describe('Delivery recipients', () => {
    afterEach(() => { vi.clearAllMocks(); onlineManager.setOnline(true) })

    for (const Dialog of [UploadDocumentDialog, IssueReportsDialog]) {
        it(`${Dialog.name} blocks sending until lookup recovers and closes cleanly after retry`, async () => {
            const { update, onClose, unmount } = render(Dialog, { status: 'loading' })
            expect(submit().disabled).toBe(true)
            expect(document.querySelector('.skeleton-lines')).not.toBeNull()
            const retry = vi.fn()
            update({ status: 'error', retry, retrying: false })
            expect(text()).toContain('common.participantsLoadFailed')
            expect(submit().disabled).toBe(true)
            expect(document.querySelector('input[type="radio"]')).toBeNull()
            await act(async () => { document.querySelector('form')!.dispatchEvent(new Event('submit', { bubbles: true })) })
            expect(inboxApi.issueAnnualStatements).not.toHaveBeenCalled()
            expect(inboxApi.uploadInboxDocument).not.toHaveBeenCalled()
            const button = document.querySelector<HTMLButtonElement>('.notice--retry button')!
            act(() => {
                button.focus()
                button.dispatchEvent(new Event('pointerdown', { bubbles: true }))
                button.click()
            })
            expect(retry).toHaveBeenCalledOnce()
            update({ status: 'loading' })
            update(ready)
            expect(document.activeElement).toBe(document.querySelector('input[type="radio"]:checked'))
            expect(submit().disabled).toBe(false)
            expect(text()).toContain('inbox.audience.selected')
            close()
            expect(onClose).toHaveBeenCalledOnce()
            unmount()
        })

        it(`${Dialog.name} keeps the selection through a failed refresh and blocks unavailable recipients`, () => {
            const { update, unmount } = render(Dialog)
            selectAudience()
            const checkbox = () => document.querySelector<HTMLInputElement>('.inbox-audience-list input')!
            act(() => checkbox().click())
            update({ status: 'error', retry: vi.fn(), retrying: false })
            expect(submit().disabled).toBe(true)
            update(ready)
            expect(checkbox().checked).toBe(true)
            update({ ...ready, refreshing: true })
            expect(checkbox().checked).toBe(true)
            expect(submit().disabled).toBe(true)
            update({ status: 'paused' })
            expect(text()).toContain('inbox.offline')
            expect(submit().disabled).toBe(true)
            update({ status: 'ready', participants: [{ id: 'p2', first_name: 'Ben' } as Participant] })
            expect(submit().disabled).toBe(true)
            expect(text()).toContain('inbox.audience.changed')
            act(() => document.querySelector<HTMLButtonElement>('.warning-banner button')!.click())
            expect(checkbox().checked).toBe(false)
            expect(text()).not.toContain('inbox.audience.changed')
            expect(document.querySelectorAll<HTMLInputElement>('input[type="radio"]')[1].checked).toBe(true)
            unmount()
        })
    }

    it('requires current participants for uploads and tariffs while annual reports can reach former participants', () => {
        const upload = render(UploadDocumentDialog, empty)
        expect(text()).toContain('inbox.audience.empty')
        expect(submit().disabled).toBe(true)
        upload.unmount()
        const issue = render(IssueReportsDialog, empty)
        expect(text()).toContain('inbox.issue.audienceAll.annual_statement')
        expect(submit().disabled).toBe(false)
        const kind = document.querySelector('select')!
        act(() => {
            kind.value = 'tariff_overview'
            kind.dispatchEvent(new Event('change', { bubbles: true }))
        })
        expect(text()).toContain('inbox.audience.empty')
        expect(submit().disabled).toBe(true)
        issue.unmount()
    })

    it('protects a PDF chosen during lookup even when no title has been entered', () => {
        const { update, onClose, unmount } = render(UploadDocumentDialog, { status: 'loading' })
        const input = document.querySelector<HTMLInputElement>('input[type="file"]')!
        const file = new File(['%PDF-'], 'notice.pdf', { type: 'application/pdf' })
        Object.defineProperty(input, 'files', { value: [file] })
        act(() => { input.dispatchEvent(new Event('change', { bubbles: true })) })
        update(ready)
        close()
        expect(onClose).not.toHaveBeenCalled()
        expect(text()).toContain('common.unsavedChanges.title')
        expect(input.files?.[0]).toBe(file)
        unmount()
    })

    it('protects an email opt-in while the list arrives', () => {
        const { update, onClose, unmount } = render(IssueReportsDialog, { status: 'loading' })
        act(() => document.querySelector<HTMLInputElement>('input[type="checkbox"]')!.click())
        update(ready)
        close()
        expect(onClose).not.toHaveBeenCalled()
        expect(text()).toContain('common.unsavedChanges.title')
        unmount()
    })

    it('requires explicit retry after going offline and releases the guard on success', async () => {
        const delivery = deferred<DeliveryResult>()
        vi.mocked(inboxApi.issueAnnualStatements).mockReturnValueOnce(delivery.promise)
        const { onClose, unmount } = render(IssueReportsDialog)
        selectAudience()
        act(() => document.querySelector<HTMLInputElement>('.inbox-audience-list input')!.click())
        onlineManager.setOnline(false)
        act(() => submit().click())
        expect(text()).toContain('common.offlineSave')
        onlineManager.setOnline(true)
        await flush()
        expect(inboxApi.issueAnnualStatements).not.toHaveBeenCalled()
        act(() => submit().click())
        await waitForCondition(() => submit().disabled, 'busy dialog')
        expect(inboxApi.issueAnnualStatements).toHaveBeenCalledWith(expect.objectContaining({ participantIds: ['p1'] }))
        close()
        expect(onClose).not.toHaveBeenCalled()
        delivery.resolve({ batch_id: 'b', delivered: 1, without_account: 0, emailed: 0, without_email: 0, documents: [] })
        await waitForCondition(() => !!document.querySelector('.inbox-result'), 'delivery result')
        expect(document.activeElement).toBe(document.querySelector('.dialog-actions button'))
        close()
        expect(onClose).toHaveBeenCalledOnce()
        unmount()
    })
})
