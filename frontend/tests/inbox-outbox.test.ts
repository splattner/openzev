import { MantineProvider } from '@mantine/core'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { DeliveredDocument, Participant } from '../src/types/api'
import { waitForCondition } from './helpers/waitForCondition'
import { setInputValue } from './helpers/render'
import { deferred, flush } from './pdf-test-utils'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/features/tariffs/ElcomComparison', () => ({ ElcomComparison: () => null }))
vi.mock('../src/lib/appSettings', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../src/lib/appSettings')>()),
    useAppSettings: () => ({ settings: { date_format_short: 'DD.MM.YYYY' }, isLoading: false, isError: false }),
}))
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast: vi.fn() }) }))
vi.mock('../src/lib/managedZev', () => ({ useManagedZev: () => ({ selectedZevId: 'z1' }) }))
let canWrite = true
vi.mock('../src/lib/communityAccess', () => ({ useCommunityAccess: () => ({ canWriteSelectedCommunity: canWrite }) }))
vi.mock('../src/lib/api/inbox', () => ({
    listInboxDocuments: vi.fn(),
    issueTariffOverview: vi.fn(),
    withdrawInboxDocument: vi.fn(),
    downloadInboxDocument: vi.fn(),
    uploadInboxDocument: vi.fn().mockResolvedValue({ delivered: 1 }),
    issueAnnualStatements: vi.fn().mockResolvedValue({ delivered: 1 }),
}))
vi.mock('../src/lib/api/zev', () => ({
    fetchParticipants: vi.fn(() => Promise.resolve([
        { id: 'p1', zev: 'z1', first_name: 'Anna', last_name: 'A', user: 7, valid_to: null },
        { id: 'p2', zev: 'z1', first_name: 'Ben', last_name: 'B', user: null, valid_to: null },
    ])),
}))
vi.mock('../src/lib/downloadBlob', () => ({ downloadBlob: vi.fn() }))
import { fetchParticipants } from '../src/lib/api/zev'
import { queryKeys } from '../src/lib/api/queryKeys'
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
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    act(() => root.render(createElement(
        MantineProvider, null,
        createElement(QueryClientProvider, { client }, createElement(Outbox)),
    )))
    return { container, client, unmount: () => { act(() => root.unmount()); client.clear(); container.remove() } }
}

async function settled(page: { container: HTMLElement }, text: string) {
    await waitForCondition(() => page.container.textContent?.includes(text) ?? false, text)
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
        vi.mocked(fetchParticipants).mockResolvedValueOnce([
            { id: 'p1', first_name: 'Anna', last_name: 'A', user: 7, valid_to: null },
            { id: 'p2', first_name: 'Ben', last_name: 'B', user: null, valid_to: '2026-12-31' },
        ] as Participant[])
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

    it('keeps the year and requires resubmission after reconnecting', async () => {
        const page = await open('issue')
        try {
            onlineManager.setOnline(false)
            await click(submit())
            await flush()
            expect(inboxApi.issueAnnualStatements).not.toHaveBeenCalled()
            restore()
            expect(year().disabled).toBe(false)
            expect(year().value).toBe('2025')
            await act(async () => { onlineManager.setOnline(true) })
            await flush()
            expect(inboxApi.issueAnnualStatements).not.toHaveBeenCalled()
            await click(submit())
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

    it('blocks a named delivery during a refresh and keeps the other recipient after review', async () => {
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue([])
        const page = render()
        const { container, client } = page
        await settled(page, 'inbox.outbox.allParticipants')
        const issue = container.querySelector<HTMLButtonElement>('.toolbar-actions button')!
        act(() => issue.click())
        const report = container.querySelector<HTMLSelectElement>('form select')!
        act(() => {
            report.value = 'tariff_overview'
            report.dispatchEvent(new Event('change', { bubbles: true }))
        })
        const selected = container.querySelectorAll<HTMLInputElement>('input[type="radio"]')[1]
        act(() => selected.click())
        for (const box of container.querySelectorAll<HTMLInputElement>('.inbox-audience-list input')) act(() => box.click())

        const refresh = deferred<Participant[]>()
        vi.mocked(fetchParticipants).mockReturnValueOnce(refresh.promise)
        const submit = container.querySelector<HTMLButtonElement>('button[type="submit"]')!
        act(() => { void client.invalidateQueries({ queryKey: queryKeys.zev.participants('z1') }) })
        await waitForCondition(() => submit.disabled, 'refresh guard')
        expect(container.querySelectorAll('.inbox-audience-list input:checked')).toHaveLength(2)
        act(() => { submit.form!.dispatchEvent(new Event('submit', { bubbles: true })) })
        expect(inboxApi.issueTariffOverview).not.toHaveBeenCalled()
        refresh.resolve([
            { id: 'p1', valid_to: '2000-01-01' } as Participant,
            { id: 'p2', first_name: 'Ben', valid_to: null } as Participant,
        ])
        await settled(page, 'inbox.audience.changed')
        expect(submit.disabled).toBe(true)
        const remove = container.querySelector<HTMLButtonElement>('form .warning-banner button')!
        act(() => { remove.focus(); remove.click() })
        expect(document.activeElement).toBe(selected)
        expect(selected.checked).toBe(true)
        expect(submit.disabled).toBe(false)
        vi.mocked(inboxApi.issueTariffOverview).mockResolvedValue({ delivered: 1, without_account: 0, documents: [], batch_id: 'b', emailed: 0, without_email: 0 })
        await act(async () => submit.click())
        expect(inboxApi.issueTariffOverview).toHaveBeenCalledWith({ zev: 'z1', asOf: expect.any(String), participantIds: ['p2'], notify: false })
        page.unmount()
    })

    it('keeps deliveries during a failed lookup and restores the participant filter on retry', async () => {
        vi.mocked(fetchParticipants).mockRejectedValueOnce(new Error('lookup failed'))
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue([doc({})])
        const page = render()
        await settled(page, 'common.participantsLoadFailed')
        expect(page.container.textContent).toContain('House rules')
        expect(page.container.textContent).not.toContain('inbox.outbox.allParticipants')
        act(() => page.container.querySelector<HTMLButtonElement>('.notice--retry button')!.click())
        await settled(page, 'inbox.outbox.allParticipants')
        expect(page.container.textContent).toContain('inbox.outbox.allParticipants')
        page.unmount()
    })

    it('clears filters from the no matches state', async () => {
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue([doc({})])
        const page = render()
        await settled(page, 'House rules')
        const participant = page.container.querySelector('select')!
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValueOnce([])
        act(() => {
            participant.value = 'p2'
            participant.dispatchEvent(new Event('change', { bubbles: true }))
        })
        await settled(page, 'inbox.outbox.noMatch')
        act(() => page.container.querySelector<HTMLButtonElement>('.empty-state button')!.click())
        await settled(page, 'House rules')
        expect(participant.value).toBe('')
        expect(page.container.textContent).toContain('House rules')
        page.unmount()
    })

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

    it('shows a small group of recipients inline on both the table and the phone card', async () => {
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue([
            doc({ id: 'a', participant: 'p1', participant_name: 'Anna', batch_id: 'b1' }),
            doc({ id: 'b', participant: 'p2', participant_name: 'Ben', batch_id: 'b1' }),
            doc({ id: 'c', participant: 'p1', participant_name: 'Anna', kind: 'invoice', title: 'OZV-1' }),
        ])
        const page = render()
        await settled(page, 'OZV-1')

        const rows = [...page.container.querySelectorAll('.doc-wide tbody tr')]
        expect(rows).toHaveLength(2)
        expect(page.container.querySelector('details.doc-recipients')).toBeNull()
        expect(page.container.querySelector('.doc-card .doc-recipients')?.textContent).toContain('Ben')
        expect([...rows[0].querySelectorAll('.doc-recipients li')].map((item) => item.textContent)).toEqual([
            'Anna', expect.stringContaining('Ben'),
        ])
        expect(rows[1].textContent).toContain('Anna')
        for (const title of ['.doc-wide tbody td:first-child', '.doc-card-head strong']) {
            const icons = page.container.querySelectorAll(`${title} svg[aria-hidden="true"]`)
            expect(Array.from(icons, icon => icon.getAttribute('data-icon'))).toEqual(['file-lines', 'file-invoice'])
        }
        page.unmount()
    })

    it('makes longer recipient lists expandable on both layouts', async () => {
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue(
            ['Anna', 'Ben', 'Clara', 'Dan'].map((name) => doc({ id: name, participant_name: name, batch_id: 'b1' })),
        )
        const page = render()
        await settled(page, 'House rules')
        for (const layout of ['.doc-wide', '.doc-card']) {
            const group = page.container.querySelector(`${layout} details.doc-recipients`)
            expect(group?.querySelector('summary')?.textContent).toContain('inbox.outbox.recipients')
            expect(group?.querySelectorAll('li')).toHaveLength(4)
        }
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
