import { describe, it, expect, vi, beforeEach } from 'vitest'
import { createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { act } from 'react'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MantineProvider } from '@mantine/core'
import { MemoryRouter } from 'react-router-dom'
import { setInputValue } from './helpers/render'
import { flush } from './pdf-test-utils'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'en' } }),
}))

const mockAuth = vi.fn()
const mockManagedZev = vi.fn()

vi.mock('../src/components/CivilDateInput', () => ({
    CivilDateInput: ({ value, onChange }: { value: string; onChange: (date: string) => void }) =>
        createElement('input', {
            type: 'date', value, onChange: (event: React.ChangeEvent<HTMLInputElement>) => onChange(event.target.value),
        }),
}))

vi.mock('../src/lib/auth', () => ({
    useAuth: () => mockAuth(),
}))

vi.mock('../src/lib/managedZev', () => ({
    useManagedZev: () => mockManagedZev(),
    useOptionalManagedZev: () => mockManagedZev(),
}))

vi.mock('../src/lib/api/invoices', () => ({
    downloadAncillaryCosts: vi.fn(),
    downloadAnnualStatement: vi.fn(() => Promise.resolve(new Blob())),
    downloadFinancialSummary: vi.fn(() => Promise.resolve(new Blob())),
    fetchAnnualReport: vi.fn(),
}))

vi.mock('../src/lib/api/exports', () => ({
    createAnnualStatementsExport: vi.fn(),
    fetchAnnualStatementExports: vi.fn(() => Promise.resolve([])),
    fetchExportJob: vi.fn(),
    downloadExportJob: vi.fn(() => Promise.resolve(new Blob())),
}))

vi.mock('../src/lib/downloadBlob', () => ({
    downloadBlob: vi.fn(),
}))

import { ReportsPage } from '../src/pages/ReportsPage'
import * as invoicesApi from '../src/lib/api/invoices'
import { queryKeys } from '../src/lib/api/queryKeys'
import { downloadBlob } from '../src/lib/downloadBlob'
import { makeReport, swissYear } from './fixtures/annual-report'

// jsdom does not enable the React act() environment by default; without this
// flag every act() call warns and deferred work is not flushed reliably.
globalThis.IS_REACT_ACT_ENVIRONMENT = true

function renderReportsPage(component = ReportsPage) {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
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
        client,
        rerender: (target = component) => act(() => root.render(render(target))),
        unmount: () => {
            act(() => root.unmount())
            container.remove()
        },
    }
}

function mockOwner({ selectedZevId, selectedZev, managedZevs }: {
    selectedZevId: string | null
    selectedZev?: { id: string; name: string } | null
    managedZevs: Array<{ id: string; name?: string }>
}) {
    mockAuth.mockReturnValue({ user: { id: 1, role: 'admin' }, isCurrentSession: () => true })
    mockManagedZev.mockReturnValue({ selectedZevId, selectedZev, managedZevs, isLoading: false, isError: false, refetch: vi.fn() })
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

function csvButton(container: HTMLElement, section: string) {
    return container.querySelector<HTMLButtonElement>(`button[aria-label="pages.reports.annualReport.downloadCsv.${section}"]`)
}

async function waitForReport(container: HTMLElement, selector = '.kpi-row') {
    await vi.waitFor(async () => {
        await flush()
        expect(container.querySelector(selector)).not.toBeNull()
    })
}

describe('ReportsPage role branches', () => {
    beforeEach(() => {
        document.body.innerHTML = ''
        vi.clearAllMocks()
        vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(makeReport())
    })

    it('owner with valid ZEV renders the annual report and all three yearly documents', async () => {
        mockOwner({
            selectedZevId: 'zev-1',
            selectedZev: { id: 'zev-1', name: 'Demo' },
            managedZevs: [{ id: 'zev-1' }],
        })

        const { container, unmount } = renderReportsPage()
        await waitForReport(container)
        expect(container.textContent).toContain('Demo') // ZEV scope eyebrow
        expect(container.textContent).toContain('pages.reports.title')
        expect(container.textContent).toContain('pages.reports.financialSummary.ownerDescription')
        expect(container.textContent).toContain('pages.reports.financialSummary.download')
        expect(container.textContent).toContain('pages.reports.ancillary.download')
        expect(container.textContent).toContain('pages.reports.annualReport.stats.selfConsumptionRate')
        expect(container.textContent).toContain('pages.reports.documentsTitle')
        expect(container.textContent).toContain('pages.reports.annualStatement.ownerDescription')
        expect(findButton(container, 'pages.reports.annualStatement.prepare')).toBeTruthy()
        expect(container.querySelector('a[href="/billing/statements"]')).toBeNull()
        expect(container.textContent).not.toContain('pages.reports.selectZevTitle')
        expect(container.textContent).not.toContain('pages.reports.noZevTitle')
        expect(container.textContent).not.toContain('pages.guest.title')
        expect(container.textContent).not.toContain('pages.zevs.emptyState.title')
        expect(findButton(container, 'pages.reports.financialSummary.download')).toBeTruthy()
        expect(container.querySelector('#yearly-documents-preview')).toBeNull()
        expect(invoicesApi.downloadAnnualStatement).not.toHaveBeenCalled()
        const button = Array.from(container.querySelectorAll('button')).find(
            (candidate) => candidate.textContent === 'pages.reports.financialSummary.download',
        )
        expect(button).toBeTruthy()
        await click(button!)
        expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledWith({ year: swissYear() - 1, zev_id: 'zev-1' })
        unmount()
    })

    it('retries a failed workbook download and discards a late response after switching ZEV', async () => {
        const select = (id: string) => mockOwner({
            selectedZevId: id, selectedZev: { id, name: id }, managedZevs: [{ id: 'one' }, { id: 'two' }],
        })
        select('one')
        const { container, rerender, unmount } = renderReportsPage()
        await waitForReport(container)
        const download = vi.mocked(invoicesApi.downloadAncillaryCosts)
        const pending = Promise.withResolvers<Blob>()
        download.mockRejectedValueOnce(new Error()).mockReturnValueOnce(pending.promise)
        const button = () => findButton(container, 'pages.reports.ancillary.download')!
        await click(button())
        expect(container.textContent).toContain('pages.reports.ancillary.error')
        await click(button())
        const [params, signal] = download.mock.calls[1]
        expect(params).toEqual({ zev_id: 'one', year: swissYear() - 1 })
        select('two')
        rerender()
        await act(async () => pending.resolve(new Blob()))
        expect(signal.aborted).toBe(true)
        expect(downloadBlob).not.toHaveBeenCalled()
        expect(button().disabled).toBe(false)
        unmount()
    })

    it('exports a custom property year and aborts when the dates change', async () => {
        const community = { id: 'one', name: 'Demo' }
        mockOwner({ selectedZevId: community.id, selectedZev: community, managedZevs: [community] })
        const { container, unmount } = renderReportsPage()
        await waitForReport(container)
        const pending = Promise.withResolvers<Blob>()
        const download = vi.mocked(invoicesApi.downloadAncillaryCosts).mockReturnValueOnce(pending.promise)
        const button = findButton(container, 'pages.reports.ancillary.download')!
        const card = button.closest('section')!
        act(() => card.querySelector<HTMLInputElement>('input[type=checkbox]')!.click())
        const [from, to] = card.querySelectorAll<HTMLInputElement>('input[type=date]')
        act(() => setInputValue(from, '2025-07-01'))
        act(() => setInputValue(to, '2026-06-30'))
        await click(button)
        const [params, signal] = download.mock.calls[0]
        expect(params).toEqual({ zev_id: 'one', period_start: '2025-07-01', period_end: '2026-06-30' })
        act(() => setInputValue(to, '2026-07-31'))
        await act(async () => pending.resolve(new Blob()))
        expect(signal.aborted).toBe(true)
        expect(downloadBlob).not.toHaveBeenCalled()
        expect(button.disabled).toBe(false)
        unmount()
    })

    it('resumes an offline tax overview for the original community and year', async () => {
        const managedZevs = [{ id: 'a', name: 'A' }, { id: 'b', name: 'B' }]
        mockOwner({ selectedZevId: 'a', selectedZev: managedZevs[0], managedZevs })
        vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-31T22:59:59Z') })
        const { container, rerender, unmount } = renderReportsPage()
        try {
            onlineManager.setOnline(false)
            await click(findButton(container, 'pages.reports.financialSummary.download')!)
            expect(invoicesApi.downloadFinancialSummary).not.toHaveBeenCalled()
            vi.setSystemTime(new Date('2026-12-31T23:00:00Z'))
            mockOwner({ selectedZevId: 'b', selectedZev: managedZevs[1], managedZevs })
            rerender()
            await act(async () => { onlineManager.setOnline(true) })
            await flush()
            expect(invoicesApi.downloadFinancialSummary).toHaveBeenCalledWith({ year: 2025, zev_id: 'a' })
            expect(downloadBlob).toHaveBeenCalledWith(expect.any(Blob), 'financial-summary-2025.pdf')
        } finally {
            unmount()
            onlineManager.setOnline(true)
            vi.useRealTimers()
        }
    })

    it('owner with several communities still renders the scope eyebrow', async () => {
        mockOwner({
            selectedZevId: 'zev-1',
            selectedZev: { id: 'zev-1', name: 'Demo' },
            managedZevs: [{ id: 'zev-1' }, { id: 'zev-2' }],
        })

        const { container, unmount } = renderReportsPage()
        await flush()
        expect(container.textContent).toContain('Demo')
        expect(container.textContent).toContain('pages.reports.title')
        unmount()
    })

    it('rolls the default forward at Swiss New Year and retains an explicit year, even the oldest', async () => {
        mockOwner({
            selectedZevId: 'zev-1',
            selectedZev: { id: 'zev-1', name: 'Demo' },
            managedZevs: [{ id: 'zev-1' }],
        })
        vi.useFakeTimers({ toFake: ['Date'] })
        vi.setSystemTime(new Date('2026-12-31T22:59:59Z'))
        const { container, unmount } = renderReportsPage()
        try {
            const select = container.querySelector('select')!
            expect(select.value).toBe('2025')
            vi.setSystemTime(new Date('2026-12-31T23:00:00Z'))
            act(() => { window.dispatchEvent(new Event('pageshow')) })
            await flush()
            expect(select.value).toBe('2026')
            expect(invoicesApi.fetchAnnualReport).toHaveBeenLastCalledWith({ zev_id: 'zev-1', year: 2026 })
            act(() => {
                select.value = '2023'
                select.dispatchEvent(new Event('change', { bubbles: true }))
            })
            vi.setSystemTime(new Date('2027-12-31T23:00:00Z'))
            act(() => { window.dispatchEvent(new Event('focus')) })
            expect(select.options[0].value).toBe('2028')
            expect(select.value).toBe('2023')
        } finally {
            unmount()
            vi.useRealTimers()
        }
    })

    it('an admin without a ZEV is pointed at ZEV creation instead of cards', async () => {
        mockOwner({ selectedZevId: null, selectedZev: null, managedZevs: [] })

        const { container, unmount } = renderReportsPage()
        await flush()
        expect(container.textContent).toContain('pages.zevs.emptyState.title')
        expect(container.querySelector('a[href="/admin/zevs"]')).toBeTruthy()
        expect(container.textContent).not.toContain('pages.reports.financialSummary.ownerDescription')
        expect(container.textContent).not.toContain('pages.reports.annualStatement.prepare')
        unmount()
    })

    it('an owner without a ZEV is told the account is not linked', async () => {
        mockAuth.mockReturnValue({ user: { id: 1, role: 'user' } })
        mockManagedZev.mockReturnValue({
            selectedZevId: '',
            selectedZev: null,
            managedZevs: [],
            isLoading: false,
            isError: false,
            refetch: vi.fn(),
        })

        const { container, unmount } = renderReportsPage()
        await flush()
        expect(container.textContent).toContain('pages.guest.title')
        expect(container.textContent).toContain('pages.guest.description')
        expect(container.textContent).not.toContain('pages.reports.financialSummary.ownerDescription')
        unmount()
    })
})

describe('ReportsPage annual report', () => {
    beforeEach(() => {
        document.body.innerHTML = ''
        vi.clearAllMocks()
        mockOwner({
            selectedZevId: 'zev-1',
            selectedZev: { id: 'zev-1', name: 'Demo' },
            managedZevs: [{ id: 'zev-1' }],
        })
    })

    it('requests the selected ZEV and year', async () => {
        vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(makeReport())

        const { unmount } = renderReportsPage()
        await flush()
        expect(invoicesApi.fetchAnnualReport).toHaveBeenCalledWith({ zev_id: 'zev-1', year: swissYear() - 1 })
        unmount()
    })

    it('shows the rates, the trend, and each participant\'s savings', async () => {
        vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(makeReport())

        const { container, unmount } = renderReportsPage()
        await waitForReport(container)
        expect(container.querySelector('a[href="#billed-electricity-costs"]')).toBeNull()
        const kpis = container.querySelector('.kpi-row')!
        expect(kpis.textContent).toContain('40\u00a0%')
        expect(kpis.textContent).toContain('pages.reports.annualReport.hints.previousYear')
        expect(kpis.textContent).toContain('CHF\u00a00.40')
        expect(container.textContent).toContain('pages.reports.annualReport.trend.title')

        const savingsTable = container.querySelector('.participant-table')!
        const rows = Array.from(savingsTable.querySelectorAll('tbody tr'))
        expect(rows.map((row) => row.querySelector('td')?.textContent)).toEqual(['Pia Muster', 'Paul Produzent'])
        expect(rows[0].textContent).toContain('0.80')
        expect(rows[0].textContent).toContain('1.20')
        expect(rows[0].textContent).not.toContain('CHF')
        // No invoices, no savings: the money columns stay empty rather than showing zero.
        expect(rows[1].textContent).toContain('—')
        expect(rows[1].textContent).not.toContain('CHF')
        expect(savingsTable.querySelector('tfoot')?.textContent).toContain('0.40')
        unmount()
    })

    it('exports the selected year for a viewer without another request', async () => {
        mockAuth.mockReturnValue({ user: { id: 2, role: 'user' } })
        mockManagedZev.mockReturnValue({ relation: 'viewer', selectedZevId: 'zev-1', selectedZev: { id: 'zev-1', name: 'Demo' } })
        const fetchReport = vi.mocked(invoicesApi.fetchAnnualReport)
        fetchReport.mockImplementation(async ({ year }) => makeReport({ year }))
        const { container, unmount } = renderReportsPage()
        await waitForReport(container)
        const year = swissYear()
        const select = container.querySelector('select')!
        await act(async () => {
            select.value = String(year)
            select.dispatchEvent(new Event('change', { bubbles: true }))
        })
        await waitForReport(container)
        expect(fetchReport).toHaveBeenLastCalledWith({ zev_id: 'zev-1', year })
        const requests = fetchReport.mock.calls.length
        const download = csvButton(container, 'trend')!
        expect(download.textContent).toBe('')
        await click(download)
        expect(fetchReport).toHaveBeenCalledTimes(requests)
        expect(downloadBlob).toHaveBeenCalledWith(expect.any(Blob), `annual-report-${year}-monthly-energy-zev-1.csv`)
        unmount()
    })

    it.each([
        { section: 'participants', names: ['Anna Solar', 'Paul Produzent', 'Pia Muster'] },
        { section: 'uplift', names: ['Anna Solar', 'Paul Produzent'] },
    ])('downloads the $section table in its visible sort order', async ({ section, names }) => {
        const report = makeReport()
        report.participants.push({ ...report.participants[1], participant_id: 'p-3', participant_name: 'Anna Solar' })
        vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(report)
        const { container, unmount } = renderReportsPage()
        await waitForReport(container)
        const card = csvButton(container, section)!.closest('section')!
        await click(findButton(card, 'pages.reports.annualReport.col.participant')!)
        expect(Array.from(card.querySelectorAll('tbody td:first-child'), cell => cell.textContent)).toEqual(names)
        await click(csvButton(container, section)!)
        const [blob] = vi.mocked(downloadBlob).mock.lastCall!
        const rows = (await blob.text()).trimEnd().split('\r\n').slice(1)
        expect(rows.map(row => row.split(',')[2])).toEqual(names)
        unmount()
    })

    it('withdraws a cached report when corrected readings no longer support a split', async () => {
        vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValueOnce(makeReport()).mockRejectedValueOnce({
            isAxiosError: true, response: { status: 422, data: { code: 'inconsistent_readings', params: { reason: 'interval' } } },
        })
        const { client, container, rerender, unmount } = renderReportsPage()
        await waitForReport(container)
        await act(async () => { await client.invalidateQueries({ queryKey: queryKeys.invoices.annualReportsForZev('zev-1') }) })
        await vi.waitFor(() => expect(container.textContent).toContain('apiErrors.meterIntervals'))
        expect(container.textContent).not.toContain('Pia Muster')
        expect(csvButton(container, 'trend')).toBeFalsy()
        vi.mocked(invoicesApi.fetchAnnualReport).mockRejectedValueOnce(new Error('offline'))
        await act(async () => { await client.invalidateQueries({ queryKey: queryKeys.invoices.annualReportsForZev('zev-1') }) })
        await vi.waitFor(() => expect(container.textContent).toContain('pages.reports.annualReport.error'))
        expect(container.textContent).not.toContain('Pia Muster')
        vi.mocked(invoicesApi.fetchAnnualReport).mockRejectedValueOnce(new Error('still offline'))
        rerender(() => createElement('div'))
        rerender()
        await vi.waitFor(() => expect(container.textContent).toContain('pages.reports.annualReport.error'))
        expect(container.textContent).not.toContain('Pia Muster')
        unmount()
    })

    it('keeps cached figures but hides downloads during refresh and after failure until retry succeeds', async () => {
        const refresh = Promise.withResolvers<ReturnType<typeof makeReport>>()
        vi.mocked(invoicesApi.fetchAnnualReport)
            .mockResolvedValueOnce(makeReport())
            .mockReturnValueOnce(refresh.promise)
            .mockResolvedValue(makeReport())
        const { client, container, unmount } = renderReportsPage()
        await waitForReport(container)
        expect(csvButton(container, 'trend')).toBeTruthy()
        await act(async () => { void client.invalidateQueries({ queryKey: queryKeys.invoices.annualReportsForZev('zev-1') }) })
        await flush()
        expect(csvButton(container, 'trend')).toBeNull()
        expect(container.textContent).toContain('Pia Muster')
        await act(async () => { refresh.reject(new Error('offline')) })
        await waitForReport(container, '.warning-banner')
        expect(container.textContent).toContain('common.refreshError')
        expect(container.textContent).toContain('Pia Muster')
        expect(container.querySelector('button[aria-label^="pages.reports.annualReport.downloadCsv"]')).toBeNull()
        await click(findButton(container, 'common.retry')!)
        await waitForReport(container, '.card-header button')
        expect(csvButton(container, 'trend')).toBeTruthy()
        unmount()
    })

    describe('producer uplift', () => {
        const UPLIFT = {
            local_sold_kwh: '200.00',
            local_chf: '40.00',
            local_rp: '20.00',
            feed_in_chf: '16.00',
            feed_in_rp: '8.00',
            uplift_chf: '24.00',
        }

        function withUplift(uplift: typeof UPLIFT | null, total: string | null) {
            const base = makeReport()
            return makeReport({
                participants: base.participants.map((row) => (row.participant_id === 'p-2' ? { ...row, uplift } : row)),
                uplift_total_chf: total,
            })
        }

        const upliftTable = (container: HTMLElement) => container.querySelectorAll('.participant-table')[1]

        it('shows what local sales earned over the feed-in tariff, per producer and in total', async () => {
            vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(withUplift(UPLIFT, '24.00'))

            const { container, unmount } = renderReportsPage()
            await waitForReport(container)

            expect(container.querySelector('.kpi-row')?.textContent).toContain('pages.reports.annualReport.stats.uplift')
            expect(container.querySelector('.kpi-row')?.textContent).toContain('24.00')
            const rows = Array.from(upliftTable(container).querySelectorAll('tbody tr'))
            expect(rows.map((row) => row.querySelector('td')?.textContent)).toEqual(['Paul Produzent'])
            expect(rows[0].textContent).toContain('40.00')
            expect(rows[0].textContent).toContain('16.00')
            expect(rows[0].textContent).toContain('24.00')
            expect(rows[0].textContent).not.toContain('CHF')
            expect(upliftTable(container).querySelector('tfoot')?.textContent).toContain('24.00')
            unmount()
        })

        it('keeps a negative uplift visible', async () => {
            vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(
                withUplift({ ...UPLIFT, local_chf: '5.00', feed_in_chf: '9.00', uplift_chf: '-4.00' }, '-4.00'),
            )

            const { container, unmount } = renderReportsPage()
            await waitForReport(container)

            expect(upliftTable(container).querySelector('tbody')?.textContent).toMatch(/-\s?4\.00|−\s?4\.00/)
            unmount()
        })

        it('shows dashes, not zero, for a producer whose comparison is unknown', async () => {
            vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(withUplift(null, null))

            const { container, unmount } = renderReportsPage()
            await waitForReport(container)

            const row = upliftTable(container).querySelector('tbody tr')!
            expect(row.querySelector('td')?.textContent).toBe('Paul Produzent')
            expect(row.textContent).toContain('—')
            expect(row.textContent).not.toContain('CHF')
            expect(upliftTable(container).querySelector('tfoot')).toBeNull()
            expect(container.querySelector('.kpi-row')?.textContent).not.toContain('pages.reports.annualReport.stats.uplift')
            unmount()
        })

        it('omits the card when nobody produced', async () => {
            const base = makeReport()
            vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(
                makeReport({ participants: base.participants.filter((row) => row.participant_id === 'p-1') }),
            )

            const { container, unmount } = renderReportsPage()
            await waitForReport(container)

            expect(container.textContent).not.toContain('pages.reports.annualReport.uplift.title')
            expect(csvButton(container, 'uplift')).toBeNull()
            unmount()
        })
    })

    it('renders — and a badge for a net-metered participant, plus the ZEV-wide note', async () => {
        vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(
            makeReport({
                has_behind_meter_generation: true,
                participants: [
                    {
                        participant_id: 'p-2',
                        participant_name: 'Paul Produzent',
                        consumed_kwh: 2,
                        produced_kwh: 10,
                        from_zev_kwh: 0,
                        from_grid_kwh: 2,
                        self_sufficiency_rate: null,
                        has_behind_meter_generation: true,
                        gross_energy: null,
                        savings: null,
                        uplift: null,
                    },
                ],
            }),
        )

        const { container, unmount } = renderReportsPage()
        await waitForReport(container)

        expect(container.textContent).toContain('behindMeter.zevNote')
        const row = container.querySelector('.participant-table tbody tr')!
        expect(row.textContent).toContain('Paul Produzent')
        expect(row.textContent).toContain('behindMeter.badge')
        expect(row.textContent).toContain('—')
        unmount()
    })

    it.each([true, false])('warns about bills spanning years with has_data=%s', async hasData => {
        vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(
            makeReport({ has_data: hasData, excluded_cross_year_invoices: 2 }),
        )
        const { container, unmount } = renderReportsPage()
        await waitForReport(container, hasData ? '.kpi-row' : '.empty-state')
        const link = container.querySelector('a[href="#billed-electricity-costs"]')
        const warning = link?.closest('[role="status"]')?.textContent
        expect(warning).toContain('pages.reports.annualReport.crossYear')
        expect(warning).toContain('pages.reports.annualReport.workbookPeriod')
        const workbook = container.querySelector('#billed-electricity-costs')
        expect(workbook?.querySelector('h3')?.textContent).toBe('pages.reports.ancillary.title')
        expect(workbook?.getAttribute('tabindex')).toBe('-1')
        unmount()
    })

    it('says so when the year has no metering data', async () => {
        vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(makeReport({ has_data: false }))

        const { container, unmount } = renderReportsPage()
        await waitForReport(container, '.empty-state')
        expect(container.textContent).toContain('pages.reports.annualReport.noData')
        expect(container.textContent).toContain('pages.reports.annualReport.noDataHint')
        expect(container.querySelector('button[aria-label^="pages.reports.annualReport.downloadCsv"]')).toBeNull()
        expect(container.querySelector('.kpi-row')).toBeNull()
        // Who can write is pointed at the import that fills the report.
        expect(container.querySelector('a[href="/metering/imports"]')?.textContent).toBe('pages.reports.annualReport.importAction')
        // The yearly documents stay available regardless.
        expect(findButton(container, 'pages.reports.financialSummary.download')).toBeTruthy()
        unmount()
    })

    it('offers a viewer no import link when the year has no metering data', async () => {
        vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(makeReport({ has_data: false }))
        mockAuth.mockReturnValue({ user: { id: 2, role: 'user' } })
        mockManagedZev.mockReturnValue({
            selectedZevId: 'zev-1',
            selectedZev: { id: 'zev-1', name: 'Demo' },
            managedZevs: [{ id: 'zev-1' }],
            relation: 'viewer',
            isLoading: false,
            isError: false,
            refetch: vi.fn(),
        })

        const { container, unmount } = renderReportsPage()
        await waitForReport(container, '.empty-state')
        expect(container.textContent).toContain('pages.reports.annualReport.noData')
        expect(container.querySelector('a[href="/metering/imports"]')).toBeNull()
        unmount()
    })

    it('shows an error when the report cannot be loaded, and the report after a retry', async () => {
        vi.mocked(invoicesApi.fetchAnnualReport).mockRejectedValueOnce(new Error('boom')).mockResolvedValue(makeReport())

        const { container, unmount } = renderReportsPage()
        await waitForReport(container, '[role="alert"]')
        const alert = container.querySelector('[role="alert"]')
        expect(alert?.textContent).toContain('pages.reports.annualReport.error')
        const retry = alert?.querySelector('button')
        expect(retry?.textContent).toBe('common.retry')

        await act(async () => retry?.click())
        await waitForReport(container)
        expect(container.querySelector('[role="alert"]')).toBeNull()
        expect(container.querySelector('.kpi-row')).not.toBeNull()
        unmount()
    })

    it('offers the owner the import link when no participant has readings', async () => {
        vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(makeReport({ participants: [] }))

        const { container, unmount } = renderReportsPage()
        await waitForReport(container, '.empty-state')
        const empty = container.querySelector('.empty-state')!
        expect(empty.textContent).toContain('pages.reports.annualReport.participants.emptyTitle')
        expect(csvButton(container, 'participants')).toBeNull()
        expect(csvButton(container, 'trend')).toBeTruthy()
        // The import link says what to do; a description would repeat it.
        expect(empty.textContent).not.toContain('pages.reports.annualReport.participants.emptyDescription')
        expect(empty.querySelector('a[href="/metering/imports"]')).not.toBeNull()
        unmount()
    })

    it('tells a viewer why no participant is listed, without an import link', async () => {
        vi.mocked(invoicesApi.fetchAnnualReport).mockResolvedValue(makeReport({ participants: [] }))
        mockManagedZev.mockReturnValue({
            selectedZevId: 'zev-1',
            selectedZev: { id: 'zev-1', name: 'Demo' },
            managedZevs: [{ id: 'zev-1' }],
            relation: 'viewer',
            isLoading: false,
            isError: false,
            refetch: vi.fn(),
        })
        mockAuth.mockReturnValue({ user: { id: 2, role: 'user' } })

        const { container, unmount } = renderReportsPage()
        await waitForReport(container, '.empty-state')
        const empty = container.querySelector('.empty-state')!
        expect(empty.textContent).toContain('pages.reports.annualReport.participants.emptyDescription')
        expect(empty.querySelector('a[href="/metering/imports"]')).toBeNull()
        unmount()
    })
})
