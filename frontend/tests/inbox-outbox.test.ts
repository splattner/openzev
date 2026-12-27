import { MantineProvider } from '@mantine/core'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { DeliveredDocument } from '../src/types/api'
import { flush } from './pdf-test-utils'
import { setInputValue } from './helpers/render'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/appSettings', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../src/lib/appSettings')>()),
    useAppSettings: () => ({ settings: undefined, isLoading: false, isError: false }),
}))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/managedZev', () => ({ useManagedZev: () => ({ selectedZevId: 'z1' }) }))
let canWrite = true
vi.mock('../src/lib/communityAccess', () => ({ useCommunityAccess: () => ({ canWriteSelectedCommunity: canWrite }) }))
vi.mock('../src/lib/api/inbox', () => ({
    listInboxDocuments: vi.fn(),
    withdrawInboxDocument: vi.fn(),
    downloadInboxDocument: vi.fn(),
    uploadInboxDocument: vi.fn().mockResolvedValue({ delivered: 1 }),
    issueAnnualStatements: vi.fn().mockResolvedValue({ delivered: 1 }),
}))
vi.mock('../src/lib/api/zev', () => ({
    fetchParticipants: vi.fn(() => Promise.resolve([
        { id: 'p1', zev: 'z1', first_name: 'Anna', last_name: 'A', user: 7, valid_to: null },
        { id: 'p2', zev: 'z1', first_name: 'Ben', last_name: 'B', user: null, valid_to: '2026-12-31' },
    ])),
}))
vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: vi.fn() }))

import { Outbox } from '../src/features/inbox/Outbox'
import * as inboxApi from '../src/lib/api/inbox'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

function doc(overrides: Partial<DeliveredDocument>): DeliveredDocument {
    return {
        id: 'd', zev: 'z1', zev_name: 'Sonnenhof', participant: 'p1', participant_name: 'Anna', kind: 'operator',
        title: 'House rules', document_number: '', period_start: null, period_end: null, file_name: 'rules.pdf',
        size_bytes: 2048, sha256: '', delivered_at: '2026-03-04T10:00:00Z', delivered_by_name: null,
        superseded_at: null, superseded_by: null, withdrawn_at: null, batch_id: null, invoice: null,
        invoice_status: null, contract_issue: null, ...overrides,
    }
}

function render() {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    act(() => root.render(createElement(
        MantineProvider, null,
        createElement(QueryClientProvider, { client: new QueryClient({ defaultOptions: { queries: { retry: false } } }) }, createElement(Outbox)),
    )))
    return { container, unmount: () => { act(() => root.unmount()); container.remove() } }
}

async function settled(page: { container: HTMLElement }, text: string) {
    for (let attempt = 0; attempt < 20 && !page.container.textContent?.includes(text); attempt += 1) await flush()
}

const headers = (container: HTMLElement) =>
    Array.from(container.querySelectorAll('.doc-wide th')).map((cell) => cell.querySelector('button')?.firstChild?.textContent ?? cell.textContent)

describe('Outbox over Swiss New Year', () => {
    const button = (text: string) => [...document.querySelectorAll('button')].find(b => b.textContent === text)!
    const click = (element: HTMLElement) => act(async () => { element.click() })
    const submit = () => document.querySelector<HTMLButtonElement>('.form-modal button[type="submit"]')!
    const year = () => document.querySelectorAll<HTMLSelectElement>('.form-modal select')[1]
    function restore() {
        vi.setSystemTime(new Date('2026-12-31T23:00:00Z'))
        act(() => { window.dispatchEvent(new Event('pageshow')) })
    }
    async function open(dialog: string) {
        vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-31T22:59:59Z') })
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue([])
        const page = render()
        await settled(page, 'Ben B')
        await click(button(`inbox.outbox.${dialog}`))
        return page
    }
    afterEach(() => {
        onlineManager.setOnline(true)
        vi.useRealTimers()
        vi.clearAllMocks()
    })

    it('keeps an offline issue request and its disabled picker on the submitted year', async () => {
        const page = await open('issue')
        try {
            onlineManager.setOnline(false)
            await click(submit())
            await flush()
            expect(inboxApi.issueAnnualStatements).not.toHaveBeenCalled()
            restore()
            expect(year().disabled).toBe(true)
            expect(year().value).toBe('2025')
            await act(async () => { onlineManager.setOnline(true) })
            await flush()
            expect(vi.mocked(inboxApi.issueAnnualStatements).mock.calls[0][0]).toMatchObject({ zev: 'z1', year: 2025 })
        } finally {
            page.unmount()
        }
    })

    it.each(['issue', 'upload'])('keeps the named recipient visible and selected for %s after their last day', async dialog => {
        const page = await open(dialog)
        try {
            if (dialog === 'upload') {
                act(() => {
                    setInputValue(document.querySelector('.form-modal input[type="text"]')!, 'Notice')
                    const file = document.querySelector<HTMLInputElement>('.form-modal input[type="file"]')!
                    Object.defineProperty(file, 'files', { value: [new File(['pdf'], 'notice.pdf', { type: 'application/pdf' })] })
                    file.dispatchEvent(new Event('change', { bubbles: true }))
                })
            }
            await click(document.querySelectorAll<HTMLInputElement>('.form-modal input[type="radio"]')[1])
            const recipients = () => document.querySelectorAll<HTMLInputElement>('.inbox-audience-list input')
            await click(recipients()[1])
            restore()
            expect(recipients()[1].checked).toBe(true)
            expect(submit().disabled).toBe(false)
            if (dialog === 'issue') expect(year().value).toBe('2025')
            await click(submit())
            await flush()
            if (dialog === 'issue') {
                expect(inboxApi.issueAnnualStatements).toHaveBeenCalledWith(expect.objectContaining({ year: 2025, participantIds: ['p2'] }))
            } else {
                expect(vi.mocked(inboxApi.uploadInboxDocument).mock.calls[0][0]).toMatchObject({ audience: 'selected', participantIds: ['p2'] })
            }
        } finally {
            page.unmount()
        }
    })
})

describe('Outbox table', () => {
    afterEach(() => { vi.clearAllMocks(); canWrite = true })

    it('leaves out the empty Status column when no row has a badge', async () => {
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue([doc({ id: 'a', participant: 'p1' })])
        const page = render()
        await settled(page, 'House rules')

        expect(headers(page.container)).toEqual([
            'inbox.outbox.col.document', 'inbox.outbox.col.participant', 'inbox.outbox.col.delivered', 'inbox.outbox.col.actions',
        ])
        expect(page.container.querySelectorAll('.doc-wide tbody tr td')).toHaveLength(4)
        page.unmount()
    })

    it('shows Status when a row is withdrawn or addressed to someone without an account', async () => {
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue([
            doc({ id: 'a', participant: 'p1' }),
            doc({ id: 'b', participant: 'p2', participant_name: 'Ben' }),
        ])
        const page = render()
        await settled(page, 'inbox.outbox.noAccount')

        expect(headers(page.container)).toContain('inbox.outbox.col.status')
        expect(page.container.querySelectorAll('.doc-wide tbody tr')[0]?.querySelectorAll('td')).toHaveLength(5)
        page.unmount()
    })

    it('lets the action buttons wrap in their cell and keeps inline styles out of the rows', async () => {
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue([doc({ id: 'a' })])
        const page = render()
        await settled(page, 'House rules')

        const actionsCell = page.container.querySelector('.doc-wide tbody td:last-child')
        expect(actionsCell?.classList.contains('doc-actions-col')).toBe(true)
        expect(page.container.querySelectorAll('.doc-wide tbody [style]')).toHaveLength(0)
        page.unmount()
    })

    it('shows one notice sent to several people as one row that opens to the addressees', async () => {
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue([
            doc({ id: 'a', participant: 'p1', participant_name: 'Anna', batch_id: 'b1' }),
            doc({ id: 'b', participant: 'p2', participant_name: 'Ben', batch_id: 'b1' }),
            doc({ id: 'c', participant: 'p1', participant_name: 'Anna', kind: 'invoice', title: 'OZV-1' }),
        ])
        const page = render()
        await settled(page, 'OZV-1')

        const rows = [...page.container.querySelectorAll('.doc-wide tbody tr')]
        expect(rows).toHaveLength(2)
        expect(rows[0].textContent).toContain('inbox.outbox.recipients')
        expect([...rows[0].querySelectorAll('.doc-recipients li')].map((item) => item.textContent)).toEqual([
            'Anna', expect.stringContaining('Ben'),
        ])
        expect(rows[1].textContent).toContain('Anna')
        page.unmount()
    })

    it('shows Withdraw beside Download and hides it for a read-only role', async () => {
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue([doc({ id: 'a' })])
        const page = render()
        await settled(page, 'House rules')

        const row = page.container.querySelector('.doc-wide tbody tr') as HTMLElement
        const labels = [...row.querySelectorAll('button')].map((button) => button.getAttribute('aria-label') ?? button.textContent)
        expect(labels).toEqual(['inbox.downloadLabel', 'inbox.outbox.withdraw'])
        expect(page.container.querySelector('.doc-card-actions')?.textContent).toContain('inbox.outbox.withdraw')
        page.unmount()

        canWrite = false
        const readOnly = render()
        await settled(readOnly, 'House rules')
        expect([...readOnly.container.querySelectorAll('.doc-wide tbody tr button')]).toHaveLength(1)
        readOnly.unmount()
    })
})
