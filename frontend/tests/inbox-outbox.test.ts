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
const pushToast = vi.fn()
vi.mock('../src/lib/toast', () => ({ useToast: () => ({ pushToast }) }))
vi.mock('../src/lib/auth', () => ({ useAuth: () => ({ user: { id: 7 } }) }))
let selectedZevId = 'z1'
vi.mock('../src/lib/managedZev', () => ({ useManagedZev: () => ({ selectedZevId }) }))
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
        invoice_status: null, contract_issue: null, invoice_figures: null, credit_figures: null, ...overrides,
    }
}

function render() {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const rerender = () => act(() => root.render(createElement(
        MantineProvider, null,
        createElement(QueryClientProvider, { client }, createElement(Outbox)),
    )))
    rerender()
    return { container, client, rerender, unmount: () => { act(() => root.unmount()); client.clear(); container.remove() } }
}

async function settled(page: { container: HTMLElement }, text: string) {
    await waitForCondition(() => !!page.container.textContent?.includes(text), text)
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
        // The Swiss date is frozen, so a Date.now-based wait cannot time out.
        for (let i = 0; i < 20 && !page.container.textContent?.includes('Ben B'); i++) await flush()
        expect(page.container.textContent).toContain('Ben B')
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

async function confirmWithdrawal(container: HTMLElement, layout = '.doc-wide') {
    act(() => container.querySelector<HTMLButtonElement>(`${layout} .button-destructive`)!.click())
    await act(async () => { container.querySelector<HTMLButtonElement>('.confirm-dialog .button-danger')!.click() })
    await flush()
}

async function filterParticipant(container: HTMLElement, value: string) {
    const participant = container.querySelector('select')!
    await act(async () => {
        participant.value = value
        participant.dispatchEvent(new Event('change', { bubbles: true }))
    })
    await flush()
}

describe('Outbox table', () => {
    afterEach(() => {
        onlineManager.setOnline(true)
        vi.clearAllMocks()
        selectedZevId = 'z1'
        canWrite = true
    })

    it('replaces a pending first read after an unconfirmed delivery', async () => {
        const old = deferred<DeliveredDocument[]>()
        const fresh = deferred<DeliveredDocument[]>()
        const list = vi.mocked(inboxApi.listInboxDocuments)
        list.mockReturnValueOnce(old.promise).mockReturnValueOnce(fresh.promise)
        vi.mocked(inboxApi.uploadInboxDocument).mockRejectedValueOnce({ isAxiosError: true, response: { status: 502 } })
        const page = render()
        await settled(page, 'inbox.outbox.allParticipants')
        const upload = Array.from(page.container.querySelectorAll('button')).find(button => button.textContent?.includes('inbox.outbox.upload'))!
        await act(async () => { upload.click() })
        const input = document.querySelector<HTMLInputElement>('input[type="file"]')!
        act(() => {
            setInputValue(document.querySelector<HTMLInputElement>('input[type="text"]')!, 'House rules')
            Object.defineProperty(input, 'files', { value: [new File(['sample'], 'rules.pdf')] })
            input.dispatchEvent(new Event('change', { bubbles: true }))
        })
        await act(async () => { document.querySelector<HTMLButtonElement>('button[type="submit"]')!.click() })
        await flush()
        expect(list).toHaveBeenCalledTimes(2)
        await act(async () => { old.resolve([]) })
        await flush()
        expect(page.container.textContent).not.toContain('inbox.outbox.empty.title')
        await act(async () => { fresh.resolve([doc({})]) })
        await settled(page, 'House rules')
        expect(page.container.querySelector('.doc-wide')?.textContent).toContain('House rules')
        page.unmount()
    })

    it('explains an offline first load and stays quiet during a routine refetch', async () => {
        onlineManager.setOnline(false)
        const list = vi.mocked(inboxApi.listInboxDocuments)
        const refresh = deferred<DeliveredDocument[]>()
        list.mockResolvedValueOnce([]).mockReturnValueOnce(refresh.promise)
        const page = render()
        expect(page.container.textContent).toContain('inbox.outbox.offline')
        expect(page.container.textContent).not.toContain('inbox.outbox.empty.title')
        await act(async () => { onlineManager.setOnline(true) })
        await settled(page, 'inbox.outbox.empty.title')
        act(() => { void page.client.refetchQueries({ queryKey: queryKeys.inbox.all }) })
        await flush()
        expect(list).toHaveBeenCalledTimes(2)
        expect(page.container.textContent).not.toContain('inbox.outbox.refreshing')
        expect(page.container.textContent).toContain('inbox.outbox.empty.title')
        await act(async () => { refresh.resolve([]) })
        page.unmount()
    })

    it('withholds a cached empty result while offline and until the outbox refresh finishes', async () => {
        const refresh = deferred<DeliveredDocument[]>()
        const list = vi.mocked(inboxApi.listInboxDocuments)
        list.mockResolvedValueOnce([]).mockReturnValueOnce(refresh.promise)
        const page = render()
        await settled(page, 'inbox.outbox.empty.title')
        expect(page.container.textContent).toContain('inbox.outbox.empty.title')
        onlineManager.setOnline(false)
        await act(async () => { await page.client.invalidateQueries({ queryKey: queryKeys.inbox.all }) })
        await settled(page, 'inbox.outbox.refreshing')
        expect(page.container.textContent).toContain('inbox.outbox.refreshing')
        expect(page.container.textContent).not.toContain('inbox.outbox.empty.title')
        expect(list).toHaveBeenCalledTimes(1)

        await act(async () => { onlineManager.setOnline(true) })
        await flush()
        expect(list).toHaveBeenCalledTimes(2)
        expect(page.container.textContent).toContain('inbox.outbox.refreshing')
        expect(page.container.textContent).not.toContain('inbox.outbox.empty.title')
        await act(async () => { refresh.resolve([doc({ id: 'a' })]) })
        await settled(page, 'House rules')
        expect(page.container.textContent).toContain('House rules')
        expect(page.container.textContent).not.toContain('inbox.outbox.refreshing')
        page.unmount()
    })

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

    it('waits for every withdrawal, shows mixed results in both layouts and retries only remaining recipients', async () => {
        const anna = doc({ id: 'a', batch_id: 'b1' })
        const ben = doc({ id: 'b', participant: 'p2', participant_name: 'Ben', batch_id: 'b1' })
        const withdrawn_at = '2026-03-05T10:00:00Z'
        const delayed = deferred<DeliveredDocument>()
        const list = vi.mocked(inboxApi.listInboxDocuments)
            .mockResolvedValueOnce([anna, ben])
            .mockResolvedValueOnce([anna, { ...ben, withdrawn_at }])
            .mockResolvedValue([{ ...anna, withdrawn_at }, { ...ben, withdrawn_at }])
        const withdraw = vi.mocked(inboxApi.withdrawInboxDocument)
            .mockRejectedValueOnce(new Error('Failed'))
            .mockReturnValueOnce(delayed.promise)
            .mockResolvedValueOnce({ ...anna, withdrawn_at })
        const page = render()
        await settled(page, 'House rules')
        await confirmWithdrawal(page.container)
        expect(withdraw.mock.calls).toEqual([['a'], ['b']])
        expect(list).toHaveBeenCalledTimes(1)
        expect(pushToast).not.toHaveBeenCalled()

        await act(async () => delayed.resolve({ ...ben, withdrawn_at }))
        await settled(page, 'inbox.outbox.notWithdrawn')
        await flush()
        expect(list).toHaveBeenCalledTimes(2)
        expect(pushToast).toHaveBeenCalledWith('inbox.outbox.withdrawUnconfirmed', 'error')
        for (const layout of ['.doc-wide', '.doc-cards']) {
            const section = page.container.querySelector(layout)!
            expect(section.textContent).toContain('inbox.outbox.partiallyWithdrawn')
            const names = [...section.querySelectorAll('.doc-recipients li')].map(item => item.textContent)
            expect(names[0]).toContain('Anna · inbox.outbox.notWithdrawn')
            expect(names[1]).toContain('Ben · inbox.standing.withdrawn')
        }
        await confirmWithdrawal(page.container, '.doc-cards')
        await flush()
        expect(withdraw.mock.calls).toEqual([['a'], ['b'], ['a']])
        expect(list).toHaveBeenCalledTimes(3)
        expect(page.container.querySelector('.button-destructive')).toBeNull()
        expect(pushToast).toHaveBeenLastCalledWith('inbox.outbox.withdrawn', 'success')
        page.unmount()
    })

    it('refreshes even when every response is lost and the server completed the withdrawal', async () => {
        const row = doc({ id: 'a' })
        const list = vi.mocked(inboxApi.listInboxDocuments)
            .mockResolvedValueOnce([row])
            .mockResolvedValue([{ ...row, withdrawn_at: '2026-03-05T10:00:00Z' }])
        vi.mocked(inboxApi.withdrawInboxDocument).mockRejectedValueOnce(new Error('Connection lost'))
        const page = render()
        await settled(page, 'House rules')
        await confirmWithdrawal(page.container)
        await settled(page, 'inbox.standing.withdrawn')
        for (const layout of ['.doc-wide', '.doc-cards']) {
            const section = page.container.querySelector(layout)!
            expect(section.textContent).toContain('House rules')
            expect(section.textContent).toContain('inbox.standing.withdrawn')
        }
        expect(list).toHaveBeenCalledTimes(2)
        expect(page.container.querySelector('.button-destructive')).toBeNull()
        page.unmount()
    })

    it('keeps confirmed recipients visible during a failed refresh and reconciles before retry', async () => {
        const anna = doc({ id: 'a', batch_id: 'b1' })
        const ben = doc({ id: 'b', participant_name: 'Ben', batch_id: 'b1' })
        const withdrawn = { ...anna, withdrawn_at: '2026-03-05T10:00:00Z' }
        vi.mocked(inboxApi.listInboxDocuments)
            .mockResolvedValueOnce([anna, ben])
            .mockRejectedValueOnce(new Error('Refresh failed'))
            .mockResolvedValue([withdrawn, ben])
        vi.mocked(inboxApi.withdrawInboxDocument)
            .mockResolvedValueOnce(withdrawn)
            .mockRejectedValueOnce(new Error('No reply'))
        const page = render()
        await settled(page, 'House rules')
        await confirmWithdrawal(page.container)
        await settled(page, 'common.refreshError')
        for (const layout of ['.doc-wide', '.doc-cards']) {
            const section = page.container.querySelector(layout)!
            expect(section.textContent).toContain('Anna · inbox.standing.withdrawn')
            expect(section.textContent).toContain('Ben · inbox.outbox.withdrawUnknown')
            expect(section.querySelector<HTMLButtonElement>('.button-destructive')!.disabled).toBe(true)
        }
        act(() => page.container.querySelector<HTMLButtonElement>('.warning-banner button')!.click())
        await settled(page, 'inbox.outbox.notWithdrawn')
        expect(page.container.textContent).not.toContain('common.refreshError')
        expect(page.container.querySelector<HTMLButtonElement>('.button-destructive')!.disabled).toBe(false)
        page.unmount()
    })

    it('keeps a lost reply locked in an inactive filter until that filter refreshes', async () => {
        const row = doc({ id: 'a' })
        const delayed = deferred<DeliveredDocument[]>()
        const withdrawn = { ...row, withdrawn_at: '2026-03-05T10:00:00Z' }
        const list = vi.mocked(inboxApi.listInboxDocuments)
            .mockResolvedValueOnce([row]).mockResolvedValueOnce([row]).mockResolvedValueOnce([row])
            .mockResolvedValueOnce([withdrawn]).mockReturnValueOnce(delayed.promise)
        vi.mocked(inboxApi.withdrawInboxDocument).mockRejectedValueOnce(new Error('Lost reply'))
        const page = render()
        await settled(page, 'House rules')
        await filterParticipant(page.container, 'p1')
        await settled(page, 'House rules')
        await filterParticipant(page.container, '')
        await waitForCondition(() => list.mock.calls.length === 3 && !page.client.isFetching(), 'full list')
        await confirmWithdrawal(page.container)
        await settled(page, 'inbox.standing.withdrawn')
        await filterParticipant(page.container, 'p1')
        await settled(page, 'inbox.outbox.withdrawUnknown')
        expect(page.container.querySelector<HTMLButtonElement>('.button-destructive')!.disabled).toBe(true)
        await act(async () => delayed.resolve([withdrawn]))
        await settled(page, 'inbox.standing.withdrawn')
        expect(page.container.querySelector('.button-destructive')).toBeNull()
        page.unmount()
    })

    it('marks only the attempted recipient during a paused refresh', async () => {
        const row = doc({ id: 'a' })
        const prior = [
            doc({ id: 'b', batch_id: 'old', withdrawn_at: '2026-03-05T10:00:00Z' }),
            doc({ id: 'c', batch_id: 'old', participant_name: 'Ben' }),
            doc({ id: 'd', batch_id: 'old', participant_name: 'Carla', superseded_at: '2026-03-05T10:00:00Z' }),
        ]
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue([row, ...prior])
        vi.mocked(inboxApi.withdrawInboxDocument).mockImplementationOnce(async () => {
            onlineManager.setOnline(false)
            throw new Error('Offline')
        })
        const page = render()
        await settled(page, 'House rules')
        await confirmWithdrawal(page.container)
        await settled(page, 'inbox.outbox.withdrawUnknown')
        const rows = page.container.querySelectorAll('.doc-wide tbody tr')
        expect(rows[0].textContent).toContain('inbox.outbox.withdrawUnknown')
        expect(rows[1].textContent).toContain('Ben · inbox.outbox.notWithdrawn')
        expect(rows[1].textContent).toContain('Carla · inbox.standing.superseded')
        expect(rows[1].textContent).not.toContain('inbox.outbox.withdrawUnknown')
        expect(rows[0].querySelector<HTMLButtonElement>('.button-destructive')!.disabled).toBe(true)
        await act(async () => { onlineManager.setOnline(true) })
        await waitForCondition(() => !page.container.querySelector<HTMLButtonElement>('.button-destructive')?.disabled, 'fresh list')
        expect(page.container.textContent).not.toContain('inbox.outbox.withdrawUnknown')
        page.unmount()
    })

    it('disables an open confirmation after a failed read and discards it when recipients change', async () => {
        const row = doc({ id: 'a' })
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValueOnce([row])
            .mockRejectedValueOnce(new Error('Offline'))
            .mockResolvedValueOnce([{ ...row, withdrawn_at: '2026-03-05T10:00:00Z' }])
        const page = render()
        await settled(page, 'House rules')
        act(() => page.container.querySelector<HTMLButtonElement>('.button-destructive')!.click())
        const refresh = () => act(async () => { await page.client.invalidateQueries({ queryKey: ['inbox'] }) })
        await refresh()
        await settled(page, 'common.refreshError')
        const confirm = page.container.querySelector<HTMLButtonElement>('.confirm-dialog .button-danger')!
        expect(confirm.disabled).toBe(true)
        act(() => confirm.click())
        expect(inboxApi.withdrawInboxDocument).not.toHaveBeenCalled()
        await refresh()
        await settled(page, 'inbox.standing.withdrawn')
        expect(page.container.querySelector('.confirm-dialog')).toBeNull()
        page.unmount()
    })

    it('keeps withdrawal feedback in the community that started it', async () => {
        const row = doc({ id: 'a' })
        const delayed = deferred<DeliveredDocument>()
        vi.mocked(inboxApi.listInboxDocuments).mockResolvedValueOnce([row]).mockResolvedValue([])
        vi.mocked(inboxApi.withdrawInboxDocument).mockReturnValueOnce(delayed.promise)
        const page = render()
        await settled(page, 'House rules')
        await confirmWithdrawal(page.container)
        act(() => page.container.querySelector<HTMLButtonElement>('.confirm-dialog .button-secondary')!.click())
        selectedZevId = 'z2'
        page.rerender()
        await act(async () => delayed.resolve({ ...row, withdrawn_at: '2026-03-05T10:00:00Z' }))
        await waitForCondition(() => !page.client.isMutating(), 'withdrawal settled')
        expect(pushToast).not.toHaveBeenCalled()
        page.unmount()
    })

    it('clears other filters and stops older reads only for the denied outbox', async () => {
        const row = doc({ id: 'a' })
        const delayed = deferred<DeliveredDocument[]>()
        const list = vi.mocked(inboxApi.listInboxDocuments)
            .mockResolvedValueOnce([row])
            .mockReturnValueOnce(delayed.promise)
            .mockRejectedValueOnce({ isAxiosError: true, response: { status: 403 } })
            .mockRejectedValueOnce({ isAxiosError: true, response: { status: 500 } })
            .mockResolvedValueOnce([{ ...row, title: 'New delivery' }])
        const page = render()
        await settled(page, 'House rules')
        const otherLists = [
            queryKeys.inbox.list('outbox', { zevId: 'z2', accountId: 7 }),
            queryKeys.inbox.list('outbox', { zevId: 'z1', accountId: 8 }),
            queryKeys.inbox.list('mine', { zevId: 'z1', accountId: 7 }),
        ]
        for (const key of otherLists) page.client.setQueryData(key, 'unchanged')

        act(() => { void page.client.invalidateQueries({ queryKey: queryKeys.inbox.all }) })
        await waitForCondition(() => list.mock.calls.length === 2, 'full list refreshing')
        await filterParticipant(page.container, 'p1')
        await settled(page, 'inbox.failed')
        await act(async () => delayed.resolve([row]))
        await filterParticipant(page.container, '')
        await waitForCondition(() => list.mock.calls.length === 4 && !page.client.isFetching(), 'failed full list')
        expect(page.container.textContent).toContain('inbox.failed')
        expect(page.container.textContent).not.toContain('House rules')
        expect(page.container.querySelector('.doc-wide, .doc-cards')).toBeNull()
        for (const key of otherLists) expect(page.client.getQueryData(key)).toBe('unchanged')

        act(() => page.container.querySelector<HTMLButtonElement>('.error-banner button')!.click())
        await settled(page, 'New delivery')
        page.unmount()
    })

    it('hides cached recipients when the refresh reports lost access', async () => {
        const row = doc({ id: 'a' })
        vi.mocked(inboxApi.listInboxDocuments)
            .mockResolvedValueOnce([row])
            .mockRejectedValueOnce({ isAxiosError: true, response: { status: 403 } })
            .mockRejectedValueOnce({ isAxiosError: true, response: { status: 500 } })
            .mockResolvedValueOnce([{ ...row, title: 'New delivery' }])
        vi.mocked(inboxApi.withdrawInboxDocument).mockResolvedValueOnce({ ...row, withdrawn_at: '2026-03-05T10:00:00Z' })
        const page = render()
        await settled(page, 'House rules')
        await confirmWithdrawal(page.container)
        await settled(page, 'inbox.failed')
        expect(page.container.textContent).toContain('inbox.failed')
        expect(page.container.textContent).not.toContain('House rules')
        expect(page.container.querySelector('.doc-wide, .doc-cards')).toBeNull()
        const retry = () => page.container.querySelector<HTMLButtonElement>('.error-banner button')!.click()
        await act(async () => retry())
        await flush()
        expect(page.container.textContent).toContain('inbox.failed')
        expect(page.container.querySelector('.doc-wide, .doc-cards')).toBeNull()
        act(() => retry())
        await settled(page, 'New delivery')
        expect(page.container.textContent).toContain('New delivery')
        expect(page.container.textContent).not.toContain('House rules')
        page.unmount()
    })
})
