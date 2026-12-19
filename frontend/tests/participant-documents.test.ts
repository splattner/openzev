import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { act } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { MemoryRouter, Route, Routes } from 'react-router-dom'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (k: string) => k }),
}))

const mockAuth = vi.fn()
const mockManagedZev = vi.fn()

vi.mock('../src/lib/auth', () => ({
    useAuth: () => mockAuth(),
}))

vi.mock('../src/lib/managedZev', () => ({
    useManagedZev: () => mockManagedZev(),
    useOptionalManagedZev: () => mockManagedZev(),
}))

// The owner's yearly download still goes through the live endpoint; the participant's documents are
// what was issued to their inbox (#862). The inbox mock below forwards to these two so every document
// request, and its abort signal, stays observable here.
vi.mock('../src/lib/api/invoices', () => ({
    downloadAnnualStatement: vi.fn(() => Promise.resolve(new Blob())),
    downloadFinancialSummary: vi.fn(() => Promise.resolve(new Blob())),
}))

vi.mock('../src/lib/api/inbox', () => ({
    listInboxDocuments: vi.fn(),
    downloadInboxDocument: vi.fn(),
}))

vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }),
    formatShortDate: (date: string) => date,
}))

vi.mock('../src/lib/downloadBlob', () => ({
    downloadBlob: vi.fn(),
}))

import { ReportsPage } from '../src/pages/ReportsPage'
import { queryKeys } from '../src/lib/api/queryKeys'
import * as invoicesApi from '../src/lib/api/invoices'
import * as inboxApi from '../src/lib/api/inbox'
import { downloadBlob } from '../src/lib/downloadBlob'
import { deferred, flush, pdfBlob } from './pdf-test-utils'

globalThis.IS_REACT_ACT_ENVIRONMENT = true

/** The issued statement and summary of each of the last years, addressed to the account's participation. */
function issuedDocuments() {
    const thisYear = new Date().getFullYear()
    return Array.from({ length: 5 }, (_, index) => thisYear - index).flatMap((year) => [
        ['annual_statement', 'statement', 'annual-statement'],
        ['financial_summary', 'summary', 'financial-summary'],
    ].map(([kind, idPrefix, filePrefix]) => ({
        id: `${idPrefix}-${year}`, kind, participant: 'p1', zev: 'zev-1', zev_name: 'Demo',
        period_start: `${year}-01-01`, period_end: `${year}-12-31`, delivered_at: `${year + 1}-01-15T10:00:00Z`,
        superseded_at: null, withdrawn_at: null, file_name: `${filePrefix}-${year}.pdf`, title: `${kind} ${year}`,
    })))
}

function useIssuedDocuments() {
    vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue(issuedDocuments() as never)
    vi.mocked(inboxApi.downloadInboxDocument).mockImplementation(((id: string, signal?: AbortSignal) => {
        const [kind, year] = id.split('-')
        return kind === 'statement'
            ? invoicesApi.downloadAnnualStatement({ year: Number(year) }, signal)
            : invoicesApi.downloadFinancialSummary({ year: Number(year) }, signal)
    }) as never)
}

const OWN_PARTICIPATION = { memberships: [{ zev: 'zev-1', zev_name: 'Demo', participants: [{ id: 'p1' }] }] }

function renderReportsPage(component = ReportsPage, documents: unknown[] = issuedDocuments()) {
    const container = document.createElement('div')
    document.body.appendChild(container)
    // What the list request answers when the page asks again in the background.
    vi.mocked(inboxApi.listInboxDocuments).mockResolvedValue(documents as never)
    const client = new QueryClient()
    // The issued documents are already loaded, as when the participant opens the page again: these
    // tests are about the preview lifecycle, not about the list request.
    client.setQueryData(
        queryKeys.inbox.list('mine', { kinds: ['annual_statement', 'financial_summary'] }),
        documents,
    )
    const root = createRoot(container)
    const render = (target = component) => createElement(
        MemoryRouter,
        null,
        createElement(
            MantineProvider,
            null,
            createElement(QueryClientProvider, { client }, createElement(target)),
        ),
    )
    act(() => {
        root.render(render())
    })
    return {
        container,
        rerender: (target = component) => act(() => root.render(render(target))),
        unmount: () => {
            act(() => root.unmount())
            container.remove()
        },
    }
}

function mockParticipant(id = 7) {
    mockAuth.mockReturnValue({ user: { id, role: 'user', ...OWN_PARTICIPATION } })
    mockManagedZev.mockReturnValue({
        selectedZevId: 'zev-1',
        selectedZev: null,
        relation: 'participant',
        entries: [{ id: 'zev-1', name: 'Demo', relation: 'participant' }],
        managedZevs: [],
        isLoading: false,
    })
}

async function changeYear(select: HTMLSelectElement, value: string) {
    await act(async () => {
        select.value = value
        select.dispatchEvent(new Event('change', { bubbles: true }))
    })
    await flush()
}

async function click(button: HTMLButtonElement) {
    await act(async () => {
        button.click()
    })
    await flush()
}

function findButton(container: HTMLElement, text: string): HTMLButtonElement | undefined {
    return (Array.from(container.querySelectorAll('button')) as HTMLButtonElement[]).find(
        (button) => button.textContent === text,
    )
}

describe('ReportsPage participant entry', () => {
    beforeEach(() => {
        document.body.innerHTML = ''
        vi.clearAllMocks()
        useIssuedDocuments()
    })

    it('year selector defaults to last completed year for participants', async () => {
        mockAuth.mockReturnValue({ user: { id: 7, role: 'user', ...OWN_PARTICIPATION } })
        mockManagedZev.mockReturnValue({
            selectedZevId: 'zev-1',
            selectedZev: null,
            relation: 'participant',
            entries: [{ id: 'zev-1', name: 'Demo', relation: 'participant' }],
            managedZevs: [],
            isLoading: false,
        })

        const { container, unmount } = renderReportsPage()
        await flush()
        const select = container.querySelector('select') as HTMLSelectElement
        expect(select.value).toBe(String(new Date().getFullYear() - 1))
        unmount()
    })

    it('shared year selector drives the participant statement request', async () => {
        mockAuth.mockReturnValue({ user: { id: 7, role: 'user', ...OWN_PARTICIPATION } })
        mockManagedZev.mockReturnValue({
            selectedZevId: 'zev-1',
            selectedZev: null,
            relation: 'participant',
            entries: [{ id: 'zev-1', name: 'Demo', relation: 'participant' }],
            managedZevs: [],
            isLoading: false,
        })
        const targetYear = new Date().getFullYear() - 2
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(pdfBlob())

        const { container, unmount } = renderReportsPage()
        await flush()
        const select = container.querySelector('select') as HTMLSelectElement
        await changeYear(select, String(targetYear))

        expect(invoicesApi.downloadAnnualStatement).toHaveBeenLastCalledWith(
            { year: targetYear },
            expect.any(AbortSignal),
        )
        expect(invoicesApi.downloadFinancialSummary).not.toHaveBeenCalled()
        unmount()
    })

    it('participant renders document tabs with the statement selected, never the owner ZIP flow', async () => {
        mockAuth.mockReturnValue({ user: { id: 7, role: 'user', ...OWN_PARTICIPATION } })
        mockManagedZev.mockReturnValue({
            selectedZevId: 'zev-1',
            selectedZev: null,
            relation: 'participant',
            entries: [{ id: 'zev-1', name: 'Demo', relation: 'participant' }],
            managedZevs: [],
            isLoading: false,
        })
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(pdfBlob())

        const { container, unmount } = renderReportsPage()
        await flush()
        expect(container.textContent).toContain('pages.reports.participantDescription')
        expect(container.textContent).toContain('pages.reports.annualStatement.description')
        expect(container.textContent).not.toContain('pages.reports.annualStatement.ownerDescription')
        expect(container.textContent).not.toContain('pages.reports.annualStatement.prepare')
        expect(container.querySelector('button[aria-label^="pages.reports.annualReport.downloadCsv"]')).toBeNull()

        const tabs = Array.from(container.querySelectorAll('[role="tab"]'))
        expect(tabs.map((tab) => tab.textContent)).toEqual([
            'pages.reports.annualStatement.title',
            'pages.reports.financialSummary.title',
        ])
        expect(tabs[0].getAttribute('aria-selected')).toBe('true')
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalled()
        expect(invoicesApi.downloadFinancialSummary).not.toHaveBeenCalled()
        unmount()
    })
})

describe('ReportsPage participant annual documents', () => {
    let objectUrlCount: number

    beforeEach(() => {
        document.body.innerHTML = ''
        vi.clearAllMocks()
        objectUrlCount = 0
        useIssuedDocuments()
        mockParticipant()
        vi.mocked(invoicesApi.downloadAnnualStatement).mockReset()
        vi.mocked(invoicesApi.downloadFinancialSummary).mockReset()
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(pdfBlob())
        vi.mocked(invoicesApi.downloadFinancialSummary).mockResolvedValue(pdfBlob())
        vi.spyOn(URL, 'createObjectURL').mockImplementation(() => `blob:annual-${++objectUrlCount}`)
        vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
    })

    afterEach(() => {
        vi.restoreAllMocks()
    })

    function statementBlob() {
        return new Blob(['statement'], { type: 'application/pdf' })
    }

    function taxBlob() {
        return new Blob(['tax'], { type: 'application/pdf' })
    }

    function tabs(container: HTMLElement) {
        return Array.from(container.querySelectorAll('[role="tab"]')) as HTMLElement[]
    }

    function selectTab(container: HTMLElement, titleKey: string) {
        const tab = tabs(container).find((candidate) => candidate.textContent === titleKey)!
        expect(tab).toBeTruthy()
        return click(tab as HTMLButtonElement)
    }

    it('loads the annual statement on entry without touching the tax endpoint', async () => {
        const blob = statementBlob()
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(blob)
        const { container, unmount } = renderReportsPage()
        await flush()

        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(1)
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledWith(
            { year: new Date().getFullYear() - 1 },
            expect.any(AbortSignal),
        )
        expect(invoicesApi.downloadFinancialSummary).not.toHaveBeenCalled()

        const region = container.querySelector('#yearly-documents-preview') as HTMLElement
        expect(region).toBeTruthy()
        const label = container.querySelector('label[for="participant-year-select"]') as HTMLLabelElement
        expect(label).toBeTruthy()
        expect(label.textContent).toContain('pages.reports.year')
        expect(container.querySelector('[role="tablist"]')).toBeTruthy()
        expect(container.querySelector('[role="tablist"]')?.getAttribute('aria-label')).toBe(
            'pages.reports.documentTabs',
        )
        const [statementTab, taxTab] = tabs(container)
        expect(statementTab.getAttribute('aria-selected')).toBe('true')
        expect(taxTab.getAttribute('aria-selected')).toBe('false')
        expect(container.querySelector('[role="tabpanel"]')).toBeTruthy()
        const frames = container.querySelectorAll('iframe')
        expect(frames).toHaveLength(1)
        expect(frames[0].getAttribute('title')).toBe('pages.reports.documentTitle')
        expect(container.querySelectorAll('.pdf-frame a[target="_blank"]')).toHaveLength(1)
        expect(findButton(container, 'pdf.download')).toBeTruthy()
        expect(findButton(container, 'pdf.download')!.disabled).toBe(false)

        unmount()
        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:annual-1')
    })

    it('generates the tax overview only on first selection and reuses both documents on revisit', async () => {
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(statementBlob())
        vi.mocked(invoicesApi.downloadFinancialSummary).mockResolvedValue(taxBlob())
        const { container, unmount } = renderReportsPage()
        await flush()
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-1')

        await selectTab(container, 'pages.reports.financialSummary.title')
        await flush()
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledTimes(1)
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-2')
        expect(container.querySelectorAll('iframe')).toHaveLength(1)

        await selectTab(container, 'pages.reports.annualStatement.title')
        await flush()
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(1)
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-1')

        await selectTab(container, 'pages.reports.financialSummary.title')
        await flush()
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledTimes(1)
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-2')
        unmount()
    })

    it('keeps a still-pending document usable when returning before it finishes', async () => {
        const taxGate = deferred<Blob>()
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(statementBlob())
        vi.mocked(invoicesApi.downloadFinancialSummary).mockReturnValue(taxGate.promise)
        const { container, unmount } = renderReportsPage()
        await flush()

        await selectTab(container, 'pages.reports.financialSummary.title')
        await flush()
        expect(container.textContent).toContain('pages.reports.preparingDocument')

        await selectTab(container, 'pages.reports.annualStatement.title')
        await flush()
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-1')

        await act(async () => {
            taxGate.resolve(taxBlob())
            await taxGate.promise
        })
        await flush()
        await selectTab(container, 'pages.reports.financialSummary.title')
        await flush()
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledTimes(1)
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-2')
        unmount()
    })

    it('download and new-tab reuse the displayed blob without further HTTP', async () => {
        const year = new Date().getFullYear() - 1
        const blob = statementBlob()
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(blob)
        const { container, unmount } = renderReportsPage()
        await flush()
        expect(container.querySelector('iframe')).toBeTruthy()

        await click(findButton(container, 'pdf.download')!)
        expect(downloadBlob).toHaveBeenCalledWith(blob, `annual-statement-${year}.pdf`)
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(1)

        const urlsBeforeTab = vi.mocked(URL.createObjectURL).mock.calls.length
        const popup = { opener: window, location: { replace: vi.fn() } }
        const openSpy = vi.spyOn(window, 'open').mockReturnValue(popup as unknown as Window)
        const newTabLink = container.querySelector('.pdf-frame a') as HTMLAnchorElement
        await act(async () => {
            newTabLink.click()
        })
        await flush()
        await flush()

        expect(openSpy).toHaveBeenCalledWith('', '_blank')
        expect(popup.opener).toBeNull()
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(1)
        expect(URL.createObjectURL).toHaveBeenCalledWith(blob)
        expect(vi.mocked(URL.createObjectURL).mock.calls.length).toBe(urlsBeforeTab + 1)
        expect(popup.location.replace).toHaveBeenCalledWith(`blob:annual-${objectUrlCount}`)
        unmount()
    })

    it('year stays enabled while loading; changing it preserves the tab, aborts the old and fetches only the active document', async () => {
        const initialYear = new Date().getFullYear() - 1
        const targetYear = new Date().getFullYear() - 2
        const seenSignals: AbortSignal[] = []
        const first = deferred<Blob>()
        const second = deferred<Blob>()
        vi.mocked(invoicesApi.downloadAnnualStatement).mockImplementation(({ year }, signal) => {
            seenSignals.push(signal!)
            return year === initialYear ? first.promise : second.promise
        })

        const { container, unmount } = renderReportsPage()
        await flush()
        const select = container.querySelector('select') as HTMLSelectElement
        expect(select.disabled).toBe(false)

        await changeYear(select, String(targetYear))
        expect(seenSignals[0].aborted).toBe(true)
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(2)
        expect(invoicesApi.downloadFinancialSummary).not.toHaveBeenCalled()
        expect(tabs(container)[0].getAttribute('aria-selected')).toBe('true')
        expect(URL.revokeObjectURL).not.toHaveBeenCalled()
        expect(container.querySelector('iframe')).toBeNull()
        expect(container.textContent).toContain('pages.reports.preparingDocument')

        await act(async () => {
            first.resolve(statementBlob())
            await first.promise
        })
        await flush()
        expect(URL.createObjectURL).not.toHaveBeenCalled()
        expect(container.querySelector('iframe')).toBeNull()

        await act(async () => {
            second.resolve(statementBlob())
            await second.promise
        })
        await flush()
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-1')
        expect(URL.createObjectURL).toHaveBeenCalledOnce()

        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(statementBlob())
        await changeYear(select, String(initialYear))
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(3)
        unmount()
    })

    it('changing years while Tax Overview is selected preserves the tab and fetches only the tax document', async () => {
        const initialYear = new Date().getFullYear() - 1
        const targetYear = new Date().getFullYear() - 2
        const seenSignals: AbortSignal[] = []
        const pendingTax = deferred<Blob>()
        const nextTax = deferred<Blob>()
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(statementBlob())
        vi.mocked(invoicesApi.downloadFinancialSummary).mockImplementation(({ year }, signal) => {
            seenSignals.push(signal!)
            return year === initialYear ? pendingTax.promise : nextTax.promise
        })

        const { container, unmount } = renderReportsPage()
        await flush()
        await selectTab(container, 'pages.reports.financialSummary.title')
        await flush()
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledTimes(1)
        expect(tabs(container)[1].getAttribute('aria-selected')).toBe('true')

        const select = container.querySelector('select') as HTMLSelectElement
        await changeYear(select, String(targetYear))
        expect(seenSignals[0].aborted).toBe(true)
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledTimes(2)
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenLastCalledWith(
            { year: targetYear },
            expect.any(AbortSignal),
        )
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(1)
        expect(tabs(container)[1].getAttribute('aria-selected')).toBe('true')
        expect(container.querySelector('iframe')).toBeNull()
        expect(container.textContent).toContain('pages.reports.preparingDocument')

        await act(async () => {
            pendingTax.resolve(taxBlob())
            await pendingTax.promise
        })
        await flush()
        expect(container.querySelector('iframe')).toBeNull()

        await act(async () => {
            nextTax.resolve(taxBlob())
            await nextTax.promise
        })
        await flush()
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-2')
        unmount()
    })

    it('tax download reuses the displayed blob without further HTTP', async () => {
        const year = new Date().getFullYear() - 1
        const statement = statementBlob()
        const tax = taxBlob()
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(statement)
        vi.mocked(invoicesApi.downloadFinancialSummary).mockResolvedValue(tax)
        const { container, unmount } = renderReportsPage()
        await flush()
        await selectTab(container, 'pages.reports.financialSummary.title')
        await flush()
        expect(container.querySelector('iframe')).toBeTruthy()

        await click(findButton(container, 'pdf.download')!)
        expect(downloadBlob).toHaveBeenCalledWith(tax, `financial-summary-${year}.pdf`)
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledTimes(1)
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(1)
        unmount()
    })

    it('revisiting a failed tab preserves its error until Retry', async () => {
        vi.mocked(invoicesApi.downloadAnnualStatement).mockRejectedValueOnce(new Error('render failed'))
        vi.mocked(invoicesApi.downloadFinancialSummary).mockResolvedValue(taxBlob())

        const { container, unmount } = renderReportsPage()
        await flush()
        expect(container.textContent).toContain('pages.reports.annualStatement.error')

        await selectTab(container, 'pages.reports.financialSummary.title')
        await flush()
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-1')

        await selectTab(container, 'pages.reports.annualStatement.title')
        await flush()
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(1)
        expect(container.textContent).toContain('pages.reports.annualStatement.error')
        expect(container.querySelector('[role="alert"]')).toBeTruthy()
        expect(container.querySelector('iframe')).toBeNull()
        unmount()
    })

    it('cleans up both loaded documents when the user changes and on unmount', async () => {
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(statementBlob())
        vi.mocked(invoicesApi.downloadFinancialSummary).mockResolvedValue(taxBlob())

        const { container, rerender, unmount } = renderReportsPage()
        await flush()
        await selectTab(container, 'pages.reports.financialSummary.title')
        await flush()
        await selectTab(container, 'pages.reports.annualStatement.title')
        await flush()
        expect(URL.createObjectURL).toHaveBeenCalledTimes(2)

        mockAuth.mockReturnValue({ user: { id: 8, role: 'user', ...OWN_PARTICIPATION } })
        rerender()
        await flush()

        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:annual-1')
        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:annual-2')
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(2)
        expect(tabs(container)[0].getAttribute('aria-selected')).toBe('true')
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-3')

        unmount()
        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:annual-3')
    })

    it('revokes both loaded documents on unmount and when the participant changes role', async () => {
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(statementBlob())
        vi.mocked(invoicesApi.downloadFinancialSummary).mockResolvedValue(taxBlob())

        const unmounted = renderReportsPage()
        await flush()
        await selectTab(unmounted.container, 'pages.reports.financialSummary.title')
        await flush()
        expect(URL.createObjectURL).toHaveBeenCalledTimes(2)
        unmounted.unmount()
        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:annual-1')
        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:annual-2')

        vi.clearAllMocks()
        objectUrlCount = 0
        useIssuedDocuments()
        mockParticipant()
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(statementBlob())
        vi.mocked(invoicesApi.downloadFinancialSummary).mockResolvedValue(taxBlob())
        const roleChange = renderReportsPage()
        await flush()
        await selectTab(roleChange.container, 'pages.reports.financialSummary.title')
        await flush()
        expect(URL.createObjectURL).toHaveBeenCalledTimes(2)

        mockAuth.mockReturnValue({ user: { id: 7, role: 'user', ...OWN_PARTICIPATION } })
        mockManagedZev.mockReturnValue({
            selectedZevId: 'zev-1',
            selectedZev: { id: 'zev-1', name: 'Demo' },
            relation: 'manager',
            managedZevs: [{ id: 'zev-1', name: 'Demo' }],
            isLoading: false,
        })
        roleChange.rerender()
        await flush()
        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:annual-1')
        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:annual-2')
        expect(roleChange.container.querySelector('#yearly-documents-preview')).toBeNull()
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(1)
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledTimes(1)
        roleChange.unmount()
    })

    it('cleans up active and inactive documents when the user changes and on unmount', async () => {
        const taxGate = deferred<Blob>()
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(statementBlob())
        vi.mocked(invoicesApi.downloadFinancialSummary).mockReturnValue(taxGate.promise)

        const { container, rerender, unmount } = renderReportsPage()
        await flush()
        await selectTab(container, 'pages.reports.financialSummary.title')
        await flush()

        mockAuth.mockReturnValue({ user: { id: 8, role: 'user', ...OWN_PARTICIPATION } })
        rerender()
        await flush()

        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:annual-1')
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(2)
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledTimes(1)
        expect(tabs(container)[0].getAttribute('aria-selected')).toBe('true')

        await act(async () => {
            taxGate.resolve(taxBlob())
            await taxGate.promise
        })
        await flush()
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-2')

        unmount()
        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:annual-2')
    })

    it('retry affects only its document, keeps no stale actions, and focuses its status', async () => {
        const statementRetry = deferred<Blob>()
        vi.mocked(invoicesApi.downloadAnnualStatement)
            .mockRejectedValueOnce(new Error('render failed'))
            .mockReturnValueOnce(statementRetry.promise)
        vi.mocked(invoicesApi.downloadFinancialSummary).mockResolvedValue(taxBlob())

        const { container, unmount } = renderReportsPage()
        await flush()

        expect(container.textContent).toContain('pages.reports.annualStatement.error')
        expect(container.querySelector('[role="alert"]')).toBeTruthy()
        expect(container.querySelector('iframe')).toBeNull()
        expect(container.querySelector('.pdf-frame a')).toBeNull()
        expect(findButton(container, 'pdf.download')!.disabled).toBe(true)

        const retryButton = findButton(container, 'common.retry')!
        await click(retryButton)
        await flush()
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(2)
        expect(invoicesApi.downloadFinancialSummary).not.toHaveBeenCalled()
        expect(container.textContent).toContain('pages.reports.preparingDocument')
        expect(container.querySelector('[role="alert"]')).toBeNull()
        expect(document.activeElement?.classList.contains('yearly-document-status')).toBe(true)

        await act(async () => {
            statementRetry.resolve(statementBlob())
            await statementRetry.promise
        })
        await flush()
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-1')
        expect(document.activeElement?.classList.contains('yearly-document-status')).toBe(true)
        expect(document.activeElement?.tagName).not.toBe('BODY')

        await selectTab(container, 'pages.reports.financialSummary.title')
        await flush()
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledTimes(1)
        unmount()
    })

    it('retains the other loaded document while Retry replaces only the failed document', async () => {
        const statementRetry = deferred<Blob>()
        vi.mocked(invoicesApi.downloadAnnualStatement)
            .mockRejectedValueOnce(new Error('render failed'))
            .mockReturnValueOnce(statementRetry.promise)
        vi.mocked(invoicesApi.downloadFinancialSummary).mockResolvedValue(taxBlob())

        const { container, unmount } = renderReportsPage()
        await flush()
        expect(container.querySelector('[role="alert"]')).toBeTruthy()

        await selectTab(container, 'pages.reports.financialSummary.title')
        await flush()
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-1')
        await selectTab(container, 'pages.reports.annualStatement.title')
        await flush()
        expect(container.querySelector('[role="alert"]')).toBeTruthy()

        await click(findButton(container, 'common.retry')!)
        await flush()
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(2)
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledTimes(1)
        expect(container.querySelector('iframe')).toBeNull()

        await act(async () => {
            statementRetry.resolve(statementBlob())
            await statementRetry.promise
        })
        await flush()
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-2')

        await selectTab(container, 'pages.reports.financialSummary.title')
        await flush()
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledTimes(1)
        expect(container.querySelector('iframe')?.getAttribute('src')).toBe('blob:annual-1')
        unmount()
        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:annual-1')
        expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:annual-2')
    })

    it('does not fetch participant documents for a ZEV owner', async () => {
        mockAuth.mockReturnValue({ user: { id: 3, role: 'user' } })
        mockManagedZev.mockReturnValue({
            selectedZevId: 'zev-1',
            selectedZev: { id: 'zev-1', name: 'Demo' },
            relation: 'manager',
            managedZevs: [{ id: 'zev-1' }],
            isLoading: false,
        })

        const { container, unmount } = renderReportsPage()
        await flush()

        expect(findButton(container, 'pages.reports.financialSummary.download')).toBeTruthy()
        expect(container.querySelector('#yearly-documents-preview')).toBeNull()
        expect(invoicesApi.downloadAnnualStatement).not.toHaveBeenCalled()
        unmount()
    })

    it('renders the same documents on both participant routes', async () => {
        async function renderAtPath(path: string) {
            const holder = document.createElement('div')
            document.body.appendChild(holder)
            const root = createRoot(holder)
            const client = new QueryClient()
            client.setQueryData(
                queryKeys.inbox.list('mine', { kinds: ['annual_statement', 'financial_summary'] }),
                issuedDocuments(),
            )
            act(() => {
                root.render(createElement(
                    MemoryRouter,
                    { initialEntries: [path] },
                    createElement(
                        MantineProvider,
                        null,
                        createElement(QueryClientProvider, { client }, createElement(
                            Routes,
                            null,
                            createElement(Route, { path: '/me/statement', element: createElement(ReportsPage) }),
                            createElement(Route, { path: '/reports', element: createElement(ReportsPage) }),
                        )),
                    ),
                ))
            })
            await flush()
            return {
                holder,
                unmount: () => {
                    act(() => root.unmount())
                    holder.remove()
                },
            }
        }

        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(statementBlob())

        const first = await renderAtPath('/me/statement')
        expect(first.holder.querySelector('#yearly-documents-preview')).toBeTruthy()
        expect(first.holder.querySelector('iframe')).toBeTruthy()
        first.unmount()

        vi.clearAllMocks()
        vi.mocked(invoicesApi.downloadAnnualStatement).mockResolvedValue(statementBlob())
        vi.mocked(invoicesApi.downloadFinancialSummary).mockResolvedValue(taxBlob())

        const second = await renderAtPath('/reports')
        expect(second.holder.querySelector('#yearly-documents-preview')).toBeTruthy()
        expect(second.holder.querySelector('iframe')).toBeTruthy()
        expect(invoicesApi.downloadAnnualStatement).toHaveBeenCalledTimes(1)
        second.unmount()
    })
})

describe('ReportsPage participant: only what was issued is on offer', () => {
    beforeEach(() => {
        document.body.innerHTML = ''
        vi.clearAllMocks()
        useIssuedDocuments()
        mockParticipant()
    })

    const statementsOnly = (...years: number[]) => issuedDocuments().filter(
        (document) => document.kind === 'annual_statement' && years.includes(Number(document.period_start.slice(0, 4))),
    )

    it('offers the years that have a document and no tax overview tab for someone with none', async () => {
        const lastYear = new Date().getFullYear() - 1
        const { container, unmount } = renderReportsPage(ReportsPage, statementsOnly(lastYear - 1, lastYear - 3))
        await flush()

        const select = container.querySelector('select') as HTMLSelectElement
        expect(Array.from(select.options).map((option) => option.value)).toEqual([String(lastYear - 1), String(lastYear - 3)])
        // The default year (last year) has none, so the newest issued year is shown instead.
        expect(select.value).toBe(String(lastYear - 1))
        expect(Array.from(container.querySelectorAll('[role="tab"]')).map((tab) => tab.textContent)).toEqual([
            'pages.reports.annualStatement.title',
        ])
        expect(inboxApi.downloadInboxDocument).toHaveBeenCalledWith(`statement-${lastYear - 1}`, expect.any(AbortSignal))
        unmount()
    })

    it('shows the tax overview tab once a financial summary exists in any year', async () => {
        const thisYear = new Date().getFullYear()
        const documents = [
            ...statementsOnly(thisYear - 1),
            ...issuedDocuments().filter((document) => document.id === `summary-${thisYear - 3}`),
        ]
        const { container, unmount } = renderReportsPage(ReportsPage, documents)
        await flush()

        expect(Array.from(container.querySelectorAll('[role="tab"]')).map((tab) => tab.textContent)).toEqual([
            'pages.reports.annualStatement.title',
            'pages.reports.financialSummary.title',
        ])
        unmount()
    })

    it('keeps the plain year list and says so when nothing was issued', async () => {
        const { container, unmount } = renderReportsPage(ReportsPage, [])
        await flush()

        expect((container.querySelector('select') as HTMLSelectElement).options.length).toBe(5)
        expect(container.textContent).toContain('pages.reports.notIssued')
        unmount()
    })
})
