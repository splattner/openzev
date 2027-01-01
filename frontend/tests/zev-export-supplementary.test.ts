import { act, createElement } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ZevExportModal } from '../src/features/zev/ZevExportModal'
import { DEFAULT_SECTIONS, toggleSection, type TransferSectionName } from '../src/features/zev/transferSections'
import { queryKeys } from '../src/lib/api/queryKeys'
import { exportZevArchive, fetchTransferSections } from '../src/lib/api/zevTransfer'
import { renderWithProviders } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
const pushToast = vi.hoisted(() => vi.fn())
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast }) }))
vi.mock('../src/lib/api/zevTransfer', () => ({
    exportZevArchive: vi.fn(),
    fetchTransferSections: vi.fn(async () => DEFAULT_SECTIONS),
}))

const cleanups: Array<() => void> = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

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
        const { client } = await renderWithProviders(
            createElement(ZevExportModal, { isOpen: true, zevId: 'z1', zevName: 'Sonnenhof', onClose: vi.fn() }), cleanups)
        const key = queryKeys.zev.transferSections()
        const status = expectedError ? 'error' : 'success'
        await waitForCondition(() => client.getQueryState(key)?.status === status, `transfer sections query ${status}`)
        if (expectedError) expect(client.getQueryState(key)?.error).toBe(expectedError)
    }
    const option = (name: TransferSectionName) => Array.from(document.querySelectorAll('label'))
        .find(label => label.textContent?.includes(`zevTransfer.sections.${name}`))
    const box = (name: TransferSectionName) => option(name)!.querySelector('input')!

    it.each([
        [403, 'omit_invoice_evidence', 'supply.export'],
        [400, 'archive_limit', 'supply.archiveLimit'],
        [403, 'permission_denied', 'denied'],
    ])('distinguishes export error %s %s', async (status, code, message) => {
        await open()
        pushToast.mockClear()
        const data = Object.assign(new Blob(), { text: async () => JSON.stringify({ code, detail: 'denied' }) })
        vi.mocked(exportZevArchive).mockRejectedValueOnce({ response: { status, data } })
        const button = Array.from(document.querySelectorAll('button')).find(b => b.textContent?.includes('zevTransfer.download'))!
        await act(async () => { button.click() })
        await waitForCondition(() => pushToast.mock.calls.length > 0, 'archive error toast')
        expect(pushToast).toHaveBeenCalledWith(message, 'error')
    })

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
