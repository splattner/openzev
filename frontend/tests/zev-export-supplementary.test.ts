import { act, createElement } from 'react'
import i18n from 'i18next'
import { de } from '../src/i18n/locales/de'
import { api } from '../src/lib/api/client'
import * as downloads from '../src/lib/downloadBlob'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ZevExportModal } from '../src/features/zev/ZevExportModal'
import { DEFAULT_SECTIONS, toggleSection, type TransferSectionName } from '../src/features/zev/transferSections'
import { queryKeys } from '../src/lib/api/queryKeys'
import { exportZevArchive, fetchTransferSections } from '../src/lib/api/zevTransfer'
import { renderWithProviders } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/api/zevTransfer', async importOriginal => ({
    exportZevArchive: vi.fn((await importOriginal<typeof import('../src/lib/api/zevTransfer')>()).exportZevArchive),
    fetchTransferSections: vi.fn(async () => DEFAULT_SECTIONS),
}))

const cleanups: Array<() => void> = []
afterEach(() => {
    cleanups.splice(0).forEach(cleanup => cleanup())
    vi.restoreAllMocks()
})

const byName = (name: TransferSectionName) => DEFAULT_SECTIONS.find((section) => section.name === name)!

describe('supplementary_data section rules', () => {
    it('needs metering points and participants', () => {
        expect(byName('supplementary_data').requires.toSorted()).toEqual(['metering_points', 'participants'])
    })

    it('pulls both in when ticked and goes when either is unticked', () => {
        const ticked = toggleSection(DEFAULT_SECTIONS, [], 'supplementary_data')
        expect(ticked).toEqual(['participants', 'metering_points', 'supplementary_data'])
        expect(toggleSection(DEFAULT_SECTIONS, ticked, 'participants')).toEqual([])
        expect(toggleSection(DEFAULT_SECTIONS, ticked, 'metering_points')).toEqual(['participants'])
    })
})

describe('ZevExportModal', () => {
    const open = async (expectedError?: Error) => {
        const onClose = vi.fn()
        const { client } = await renderWithProviders(
            createElement(ZevExportModal, { isOpen: true, zevId: 'z1', zevName: 'Sonnenhof', onClose }), cleanups)
        const key = queryKeys.zev.transferSections()
        const status = expectedError ? 'error' : 'success'
        await waitForCondition(() => client.getQueryState(key)?.status === status, `transfer sections query ${status}`)
        if (expectedError) expect(client.getQueryState(key)?.error).toBe(expectedError)
        return onClose
    }
    const option = (name: TransferSectionName) => Array.from(document.querySelectorAll('label'))
        .find(label => label.textContent?.includes(`zevTransfer.sections.${name}`))
    const box = (name: TransferSectionName) => option(name)!.querySelector('input')!

    it('leaves participant energy data out by default', async () => {
        await open()

        expect(box('supplementary_data').checked).toBe(false)
        expect(box('readings').checked).toBe(false)
        expect(box('zev').checked).toBe(true)
        expect(document.body.textContent).not.toContain('zevTransfer.supplementaryNote')
    })

    it('shows the notice when supplementary data is selected', async () => {
        await open()

        await act(async () => { box('supplementary_data').click() })

        expect(box('supplementary_data').checked).toBe(true)
        expect(box('metering_points').checked).toBe(true)
        expect(box('participants').checked).toBe(true)
        expect(document.body.textContent).toContain('zevTransfer.supplementaryNote')
    })

    it('blocks dismissal during a slow export and delivers the file once', async () => {
        const pending = Promise.withResolvers<Awaited<ReturnType<typeof exportZevArchive>>>()
        vi.mocked(exportZevArchive).mockReturnValueOnce(pending.promise)
        const download = vi.spyOn(downloads, 'downloadBlob').mockImplementation(() => {})
        const onClose = await open()
        const submit = document.querySelector<HTMLButtonElement>('[role="dialog"] .button-primary')!
        await act(async () => { submit.click() })
        await waitForCondition(() => submit.disabled, 'busy export')
        const cancel = document.querySelector<HTMLButtonElement>('[role="dialog"] .button-secondary')!
        expect(cancel.disabled).toBe(true)
        await act(async () => {
            cancel.click()
            submit.click()
            document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
            document.querySelector<HTMLElement>('.dialog-scrim')!.click()
        })
        expect(onClose).not.toHaveBeenCalled()
        await act(async () => { pending.resolve({ blob: new Blob(), filename: 'community.zip' }) })
        await waitForCondition(() => onClose.mock.calls.length > 0, 'download finished')
        expect(download).toHaveBeenCalledTimes(1)
        expect(onClose).toHaveBeenCalledTimes(1)
    })

    it('aborts a pending request when the export page unmounts', async () => {
        const pending = Promise.withResolvers<Awaited<ReturnType<typeof exportZevArchive>>>()
        vi.mocked(exportZevArchive).mockReturnValueOnce(pending.promise)
        const download = vi.spyOn(downloads, 'downloadBlob').mockImplementation(() => {})
        const onClose = await open()
        await act(async () => { document.querySelector<HTMLButtonElement>('[role="dialog"] .button-primary')!.click() })
        const signal = vi.mocked(exportZevArchive).mock.lastCall?.[2]
        expect(signal?.aborted).toBe(false)
        cleanups.pop()!()
        expect(signal?.aborted).toBe(true)
        await act(async () => { pending.resolve({ blob: new Blob(), filename: 'old.zip' }) })
        expect(download).not.toHaveBeenCalled()
        expect(onClose).not.toHaveBeenCalled()
    })

    it('decodes a JSON blob and keeps the translated error until the selection changes', async () => {
        await i18n.init({ lng: 'de', resources: { de: { translation: de } } })
        await open()
        const body = { code: 'transfer_archive_limit', detail: 'PDF limit.', params: { reason: 'pdfs', limit: 2000 } }
        const data = new Blob([JSON.stringify(body)], { type: 'application/json' })
        vi.spyOn(api, 'get').mockRejectedValueOnce({ isAxiosError: true, response: { data } })
        await act(async () => { box('delivered_documents').click() })
        const submit = Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('zevTransfer.download'))!
        await act(async () => { submit.click() })

        const alert = () => document.querySelector('[role="dialog"] [role="alert"]')
        await waitForCondition(() => !!alert(), 'export failure in the dialog')
        expect(alert()?.textContent).toContain('Maximal 2000 PDFs.')
        expect(box('delivered_documents').checked).toBe(true)
        expect(submit.disabled).toBe(false)
        await act(async () => { box('delivered_documents').click() })
        expect(alert()).toBeNull()
    })

    it('removes the supplementary option when the server omits it', async () => {
        const sections = DEFAULT_SECTIONS.filter(section => section.name !== 'supplementary_data')
        vi.mocked(fetchTransferSections).mockResolvedValueOnce(sections)
        await open()

        await waitForCondition(() => !option('supplementary_data'), 'supplementary option to disappear')
        expect(box('zev').checked).toBe(true)
    })

    it('keeps the local section dependencies when the request fails', async () => {
        const error = new Error('offline')
        vi.mocked(fetchTransferSections).mockRejectedValueOnce(error)
        await open(error)

        expect(box('supplementary_data').checked).toBe(false)
        await act(async () => { box('supplementary_data').click() })
        expect(box('supplementary_data').checked).toBe(true)
        await act(async () => { box('metering_points').click() })
        expect(box('supplementary_data').checked).toBe(false)
        expect(box('supplementary_data').disabled).toBe(true)
    })
})
