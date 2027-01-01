import { describe, it, expect, vi, afterEach } from 'vitest'
import { createElement, type ReactElement } from 'react'
import { createRoot } from 'react-dom/client'
import { act } from 'react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { MantineProvider } from '@mantine/core'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { GrossEnergy, HourlyProfileEntry, MembershipParticipant, SavingsEstimate, SavingsOptions } from '../src/types/api'
import { savingsPeriods } from '../src/features/dashboard/dashboardShared'
import { setInputValue } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

type ProfileData = HourlyProfileEntry[] | null
type ProfileMock = ProfileData | Promise<ProfileData> | ((args: Record<string, unknown>) => ProfileData | Promise<ProfileData>)

function deferred<T>() {
    let resolve!: (value: T) => void
    const promise = new Promise<T>((resolvePromise) => { resolve = resolvePromise })
    return { promise, resolve }
}

const eligibility = vi.hoisted(() => ({
    eligible: [] as Array<{ metering_point: string; meter_id: string; zev: string; zev_name: string; participant: string; source: string | null }>,
}))

const mockState = vi.hoisted(() => ({
    // The account's relation to the selected community (#761).
    relation: 'manager',
    referenceLabel: 'pages.dashboard.participationId',
    userId: 11,
    selectedZevId: 'z1',
    membershipInterval: 'monthly' as string | undefined,
    secondMembershipInterval: null as string | null,
    secondMembershipSelectable: true,
    summary: null as unknown,
    analysisCalls: [] as Array<{ zev: string; scope: string; date: string; participant?: string }>,
    summaryCalls: [] as Array<Record<string, unknown>>,
    savings: vi.fn(),
    options: null as SavingsOptions | null,
    hourlyProfile: null as ProfileMock,
    hourlyCalls: [] as Array<Record<string, unknown>>,
    participantMemberships: [{ id: 'me', valid_from: '2026-01-01', valid_to: null, live: true }] as MembershipParticipant[],
    membershipsAvailable: true,
}))

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (k: string, options?: { id?: string }) => k === 'pages.dashboard.participationId' ? `${mockState.referenceLabel} ${options?.id}` : k,
        i18n: { language: 'en', changeLanguage: vi.fn() },
    }),
}))

vi.mock('../src/lib/supplementary', async (importOriginal) => {
    const actual = await importOriginal<typeof import('../src/lib/supplementary')>()
    return {
        ...actual,
        useEnergyDataEligibility: () => ({
            isLoading: false,
            featureOn: true,
            eligible: eligibility.eligible,
            historyEligible: eligibility.eligible,
            liveEligible: [],
            canConnect: eligibility.eligible.length > 0,
        }),
    }
})

vi.mock('../src/lib/auth', () => ({
    useAuth: () => ({
        user: {
            id: mockState.userId,
            role: mockState.relation === 'admin' ? 'admin' : 'user',
            memberships: mockState.membershipsAvailable
                ? [
                    ...(mockState.participantMemberships.length ? [{ zev: 'z1', zev_billing_interval: mockState.membershipInterval, participants: mockState.participantMemberships }] : []),
                    ...(mockState.secondMembershipInterval ? [{ zev: 'z2', zev_billing_interval: mockState.secondMembershipInterval, participants: [{ id: 'me-z2', valid_from: '2026-01-01', valid_to: null, live: true }] }] : []),
                ]
                : undefined,
        },
    }),
}))

vi.mock('../src/lib/managedZev', () => {
    const context = {
        useManagedZev: () => ({
            managedZevs: [{ id: 'z1', name: 'Z1' }, { id: 'z2', name: 'Z2' }],
            selectedZevId: mockState.selectedZevId,
            selectedZev:
                mockState.relation === 'participant'
                    ? null
                    : { id: mockState.selectedZevId, name: mockState.selectedZevId.toUpperCase(), billing_interval: 'monthly' },
            relation: mockState.relation,
            entries: (mockState.secondMembershipInterval && mockState.secondMembershipSelectable ? ['z1', 'z2'] : [mockState.selectedZevId]).map((id) => ({
                id, name: id.toUpperCase(), relation: mockState.relation,
            })),
            isLoading: false,
        }),
    }
    return { ...context, useOptionalManagedZev: context.useManagedZev }
})

vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }),
    formatShortDate: (d: string) => d,
}))

vi.mock('../src/lib/api/metering', () => ({
    fetchSavings: mockState.savings,
    fetchSavingsOptions: async ({ zev_id }: { zev_id: string }): Promise<SavingsOptions> => mockState.options ?? {
        participants: [{ id: zev_id === 'z1' ? 'me' : 'me-z2', name: 'Anna', valid_from: '2026-01-01', meters: [] }],
        references: [],
    },
    fetchAnalysisSeries: async (zev: string, scope: string, period: { from: string }, _: string, _signal: AbortSignal, participant?: string) => {
        mockState.analysisCalls.push({ zev, scope, date: period.from, participant })
        return { meta: { zev, scope: 'zev', group_by: scope }, results: [] }
    },
    fetchMeteringDashboardSummary: (args: Record<string, unknown>) => {
        mockState.summaryCalls.push(args ?? {})
        const value =
            typeof mockState.summary === 'function'
                ? (mockState.summary as (a: Record<string, unknown>) => unknown)(args ?? {})
                : mockState.summary
        return Promise.resolve(value)
    },
    fetchHourlyProfile: (args: Record<string, unknown>) => {
        mockState.hourlyCalls.push(args)
        const value = typeof mockState.hourlyProfile === 'function'
            ? mockState.hourlyProfile(args)
            : mockState.hourlyProfile
        return Promise.resolve(value).then((hourly_profile) => ({ hourly_profile }))
    },
}))

vi.mock('../src/lib/api/invoices', () => ({ fetchInvoices: vi.fn(), openInvoicePdf: vi.fn() }))

vi.mock('../src/components/dashboard/HourlyProfileCard', async (importOriginal) => {
    const actual = await importOriginal<typeof import('../src/components/dashboard/HourlyProfileCard')>()
    return { ...actual, HourlyProfileCard: vi.fn(actual.HourlyProfileCard) }
})

import { DashboardPage } from '../src/pages/DashboardPage'
import { ParticipantDashboardBody } from '../src/features/dashboard/ParticipantDashboardBody'
import { ParticipantTableCard } from '../src/components/dashboard/ParticipantTableCard'
import { HourlyProfileCard } from '../src/components/dashboard/HourlyProfileCard'
import { ToastProvider } from '../src/lib/toast'

const cleanups: Array<() => void> = []
afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => cleanup())
    mockState.selectedZevId = 'z1'
    mockState.userId = 11
    mockState.options = null
    mockState.referenceLabel = 'pages.dashboard.participationId'
    vi.clearAllMocks()
    vi.useRealTimers()
    mockState.membershipInterval = 'monthly'
    mockState.secondMembershipInterval = null
    mockState.secondMembershipSelectable = true
    mockState.participantMemberships = [{ id: 'me', valid_from: '2026-01-01', valid_to: null, live: true }]
    mockState.membershipsAvailable = true
    eligibility.eligible = []
})

const gross = (rate: number): GrossEnergy => ({
    source_provider: 'solar_manager', covered_from: '2026-07-01T00:00:00Z', covered_to: '2026-07-04T00:00:00Z', coverage_pct: 100,
    production_kwh: 100, consumption_kwh: 50, import_kwh: 20, export_kwh: 60, self_consumption_kwh: 30,
    self_consumption_rate: 30, self_sufficiency_rate: rate, rates_withheld_reason: null, timeline: [],
})

function managerSummary() {
    return {
        summary_kind: 'zev',
        bucket: 'day',
        zev_totals: { produced_kwh: 100, consumed_kwh: 80, imported_kwh: 20, exported_kwh: 40 },
        timeline: [],
        participant_stats: [
            {
                participant_id: 'p1',
                participant_name: 'Alice',
                has_behind_meter_generation: false,
                total_consumed_kwh: 50,
                total_produced_kwh: 10,
                from_zev_kwh: 35,
                from_grid_kwh: 15,
            },
            {
                participant_id: 'p2',
                participant_name: 'Bob',
                has_behind_meter_generation: false,
                total_consumed_kwh: 30,
                total_produced_kwh: 5,
                from_zev_kwh: 20,
                from_grid_kwh: 10,
            },
        ],
        selected_participant_name: null,
    }
}

function participantSummary(currentParticipantId: string | null) {
    return {
        summary_kind: 'participant',
        bucket: 'day',
        totals: { consumed_from_zev_kwh: 35, imported_from_grid_kwh: 15, total_consumed_kwh: 50 },
        timeline: [],
        zev_totals: { produced_kwh: 100, consumed_kwh: 80, imported_kwh: 20, exported_kwh: 40 },
        zev_participant_stats: [
            {
                participant_id: 'me',
                participant_name: 'Me',
                total_consumed_kwh: 50,
                total_produced_kwh: 10,
                from_zev_kwh: 35,
                from_grid_kwh: 15,
            },
        ],
        current_participant_id: currentParticipantId,
    }
}

// Re-renders the last mounted dashboard, as a community switch in the provider would.
let rerenderDashboard: () => Promise<void> = async () => {}

function DashboardLocation() {
    const location = useLocation()
    return createElement('span', { 'data-dashboard-url': location.pathname + location.search })
}

async function renderDashboard(
    page?: ReactElement, client = new QueryClient({ defaultOptions: { queries: { retry: false } } }), url = '/',
) {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    const render = () =>
        root.render(
            createElement(
                MantineProvider,
                null,
                createElement(
                    QueryClientProvider,
                    { client },
                    // The page header's community switcher confirms through a toast.
                    createElement(ToastProvider, null,
                        createElement(MemoryRouter, { initialEntries: [url] }, page ?? createElement(DashboardPage), createElement(DashboardLocation))),
                ),
            ),
        )
    await act(async () => {
        render()
    })
    rerenderDashboard = async () => {
        await act(async () => {
            render()
        })
    }
    await flush()
    cleanups.push(() => {
        act(() => root.unmount())
        client.clear()
        container.remove()
    })
    return container
}

async function flush() {
    await act(async () => {
        const settled = new Promise<void>((resolve) => setTimeout(resolve, 20))
        if (vi.isFakeTimers()) await vi.advanceTimersByTimeAsync(20)
        await settled
    })
}

function participantSelect(container: HTMLElement) {
    const label = Array.from(container.querySelectorAll('label')).find((label) =>
        label.querySelector('span')?.textContent === 'pages.dashboard.participant',
    )
    const select = label?.querySelector('select')
    expect(select).toBeTruthy()
    return select as HTMLSelectElement
}

function profileHeading(container: HTMLElement) {
    return Array.from(container.querySelectorAll('h3')).find((heading) =>
        heading.textContent?.includes('pages.dashboard.hourlyProfile.title'),
    )
}

function profileNotice(container: HTMLElement, key = 'failed') {
    return Array.from(container.querySelectorAll('[role="alert"]')).find((notice) =>
        notice.textContent?.includes(`pages.dashboard.hourlyProfile.${key}`),
    )
}

async function changeParticipant(container: HTMLElement, id: string) {
    await act(async () => {
        const choice = container.querySelector<HTMLInputElement>(`.dashboard-filter input[value="${id}"]`)
        if (choice) {
            choice.click()
            return
        }
        const select = participantSelect(container)
        select.value = id
        select.dispatchEvent(new Event('change', { bubbles: true }))
    })
}

async function previousPeriod(container: HTMLElement) {
    const button = container.querySelector<HTMLButtonElement>('button[aria-label="pages.invoices.prevPeriod"]')
    expect(button).toBeTruthy()
    await act(async () => button!.click())
}

async function renderProfile(relation: 'participant' | 'manager', client?: QueryClient) {
    mockState.relation = relation
    mockState.summaryCalls = []
    mockState.hourlyCalls = []
    mockState.summary = relation === 'manager'
        ? (args: Record<string, unknown>) => ({
            ...managerSummary(),
            selected_participant_name: args.participantId === 'p1' ? 'Alice' : null,
        })
        : participantSummary('me')
    const container = await renderDashboard(undefined, client)
    if (relation === 'manager') {
        expect(mockState.hourlyCalls).toHaveLength(0)
        await waitForCondition(() => participantSelect(container).querySelector('option[value="p1"]') !== null, 'participant options')
        await changeParticipant(container, 'p1')
        await waitForCondition(() => mockState.hourlyCalls.length === 1, 'selected participant profile request')
    }
    return container
}

describe('dashboard behavior preservation', () => {
    it('sorts the per-participant table by name and numeric consumption', async () => {
        mockState.relation = 'manager'
        mockState.summary = managerSummary()
        const container = await renderDashboard()
        const table = container.querySelector('.participant-table')!
        const names = () => Array.from(table.querySelectorAll('.participant-select')).map(button => button.textContent)
        const sort = async (column: number) => act(async () => table.querySelectorAll('th')[column].querySelector('button')!.click())
        await sort(0)
        await sort(0)
        expect(names()).toEqual(['Bob', 'Alice'])
        await sort(1)
        expect(names()).toEqual(['Alice', 'Bob'])
        await sort(1)
        expect(names()).toEqual(['Bob', 'Alice'])
    })

    function participantTable(stats: Parameters<typeof ParticipantTableCard>[0]['participantStats'] = managerSummary().participant_stats) {
        const container = document.createElement('div')
        document.body.append(container)
        const root = createRoot(container)
        cleanups.push(() => { act(() => root.unmount()); container.remove() })
        const onSelect = vi.fn()
        const draw = (selectedParticipantId: string, ownParticipantIds?: string[]) => act(() => root.render(
            createElement(MantineProvider, null, createElement(ParticipantTableCard, {
                participantStats: stats,
                selectedParticipantId, ownParticipantIds, onSelect,
            })),
        ))
        draw('')
        return { container, onSelect, draw }
    }

    it('keeps locale-aware natural name ordering after the conversion', () => {
        const stats = ['Zulu', 'Änne', 'Group 10', 'Group 2'].map((participant_name, i) => ({
            ...managerSummary().participant_stats[0], participant_id: `p${i}`, participant_name,
        }))
        const { container } = participantTable(stats)
        act(() => container.querySelector<HTMLButtonElement>('th:first-child button')!.click())
        expect(Array.from(container.querySelectorAll('.participant-select'), button => button.textContent))
            .toEqual(['Änne', 'Group 2', 'Group 10', 'Zulu'])
    })

    it('sorts the displayed gross shares and keeps withheld rates last in either direction', () => {
        const base = managerSummary().participant_stats[0]
        const { container } = participantTable([
            { ...base, participant_id: 'low', participant_name: 'Low', has_behind_meter_generation: true, gross_energy: gross(20), from_zev_kwh: 45 },
            { ...base, participant_id: 'missing', participant_name: 'Missing', has_behind_meter_generation: true, gross_energy: null },
            { ...base, participant_id: 'high', participant_name: 'High', has_behind_meter_generation: true, gross_energy: gross(80), from_zev_kwh: 5 },
        ])
        const names = () => Array.from(container.querySelectorAll('.participant-select'), button => button.textContent)
        const header = container.querySelector<HTMLButtonElement>('th:last-child button')!
        act(() => header.click())
        expect(names()).toEqual(['High', 'Low', 'Missing'])
        act(() => header.click())
        expect(names()).toEqual(['Low', 'High', 'Missing'])
    })

    it('keeps participant selection focus when selection and ownership change', () => {
        const { container, onSelect, draw } = participantTable()
        const button = container.querySelector<HTMLButtonElement>('button.participant-select')!
        button.focus()
        act(() => button.click())
        expect(onSelect).toHaveBeenLastCalledWith('p1')
        draw('p1', ['p1'])
        expect(document.activeElement).toBe(button)
        expect(button.getAttribute('aria-pressed')).toBe('true')
        expect(button.parentElement?.textContent).toContain('pages.dashboard.youBadge')
        act(() => button.click())
        expect(onSelect).toHaveBeenLastCalledWith('')
    })

    it('keeps participant selection and the consumption scale across sorted pages', async () => {
        const stats = Array.from({ length: 101 }, (_, i) => ({
            ...managerSummary().participant_stats[0], participant_id: `p${i}`,
            participant_name: `Participant ${i}`, total_consumed_kwh: 100 + i, from_zev_kwh: i, from_grid_kwh: 100,
        }))
        const { container, onSelect } = participantTable(stats)
        await act(async () => container.querySelector<HTMLButtonElement>('th:nth-child(2) button')!.click())
        expect(container.querySelectorAll('tbody tr')).toHaveLength(100)
        const selectFirst = () => container.querySelector<HTMLButtonElement>('button.participant-select')!.click()
        act(selectFirst)
        expect(onSelect).toHaveBeenLastCalledWith('p100')
        act(() => container.querySelector<HTMLButtonElement>('button[aria-label="common.pagination.next"]')!.click())
        expect(container.querySelectorAll('tbody tr')).toHaveLength(1)
        expect(container.querySelector<HTMLElement>('.consumption-bar > span:last-child')?.style.width).toBe('50%')
        expect(container.querySelector('th:nth-child(2) button')).not.toBeNull()
        act(selectFirst)
        expect(onSelect).toHaveBeenLastCalledWith('p0')
    })

    it('splits metered consumption on one scale, separately from own-system figures', () => {
        const [alice, bob] = managerSummary().participant_stats
        const { container } = participantTable([
            { ...alice, total_consumed_kwh: 40, from_zev_kwh: 30, from_grid_kwh: 10 },
            { ...bob, total_consumed_kwh: 20, from_zev_kwh: 5, from_grid_kwh: 15, has_behind_meter_generation: true, gross_energy: gross(60) },
            { ...alice, participant_id: 'p3', participant_name: 'Producer', total_consumed_kwh: 0, from_zev_kwh: 0, from_grid_kwh: 0 },
        ])
        const cells = [...container.querySelectorAll('.consumption-cell')]
        const widths = cells.map(cell =>
            Array.from(cell.querySelectorAll<HTMLElement>('.consumption-bar > span'), part => part.style.width))
        expect(widths).toEqual([['75%', '25%'], ['12.5%', '37.5%'], []])
        expect(container.querySelector('.own-system-legend')?.textContent).toContain('supplementary.rateHint')
        expect(cells[1].querySelector('.consumption-bar[aria-hidden="true"] + .own-system-kwh')).not.toBeNull()
        expect(container.querySelector('.consumption-bar-legend')?.textContent).toContain('pages.dashboard.chart.fromGrid')
    })

    it('omits the bars and colour key when nobody consumed energy', () => {
        const { container } = participantTable(managerSummary().participant_stats.map(row => ({
            ...row, total_consumed_kwh: 0, from_zev_kwh: 0, from_grid_kwh: 0,
        })))
        expect(container.querySelector('.consumption-bar, .consumption-bar-legend, .own-system-legend')).toBeNull()
    })

    it('manager sees the per-participant breakdown table and no metering migration card', async () => {
        mockState.relation = 'manager'
        mockState.summary = managerSummary()
        mockState.summaryCalls = []
        mockState.hourlyProfile = null
        mockState.hourlyCalls = []
        const container = await renderDashboard()
        expect(container.textContent).toContain('pages.dashboard.col.participant')
        expect(container.textContent).toContain('Alice')
        expect(container.textContent).toContain('Bob')
        expect(container.textContent).toContain('pages.dashboard.perParticipant')
        expect(container.textContent).not.toContain('perParticipantMigrated')
        expect(container.querySelector('a[href^="/metering/chart"]')).toBeNull()

        // ZEV-share column: Alice 35/50 = 70%, Bob 20/30 = 66.7%.
        expect(container.textContent).toContain('pages.dashboard.col.fromZevPercent')
        const rows = container.querySelectorAll('tbody tr')
        expect(rows[0].textContent).toContain('70 %')
        expect(rows[1].textContent).toContain('66.7 %')
    })

    it('flagged participant row shows — for the from-ZEV share and the ZEV-wide note appears', async () => {
        mockState.relation = 'manager'
        const base = managerSummary()
        mockState.summary = {
            ...base,
            zev_has_behind_meter_generation: true,
            participant_stats: base.participant_stats.map((participant) => ({
                ...participant,
                has_behind_meter_generation: participant.participant_id === 'p1',
            })),
        }
        mockState.summaryCalls = []
        mockState.hourlyProfile = null
        mockState.hourlyCalls = []
        const container = await renderDashboard()

        const rows = container.querySelectorAll('.participant-table tbody tr')
        expect(rows.length).toBe(2)
        // Alice (p1) is flagged: her from-ZEV share is suppressed, and the badge appears.
        expect(rows[0].textContent).toContain('—')
        expect(rows[0].textContent).toContain('behindMeter.badge')
        const badge = rows[0].querySelector('.badge[title]')!
        expect(badge.querySelector('.visually-hidden')?.textContent).toContain(badge.getAttribute('title'))
        // Bob (p2) is unaffected: his real 66.7 % share still shows, no badge.
        expect(rows[1].textContent).toContain('66.7 %')
        expect(rows[1].textContent).not.toContain('behindMeter.badge')

        expect(container.textContent).toContain('behindMeter.zevNote')
    })

    it('offers closed billing, calendar and rolling periods including leap days', () => {
        expect(savingsPeriods('2024-03-01', 'quarterly')).toEqual({
            previous: { from: '2023-10-01', to: '2023-12-31' },
            year: { from: '2023-01-01', to: '2023-12-31' },
            twelve: { from: '2023-03-01', to: '2024-02-29' },
        })
    })

    const scenarios = {
        baseline: { total_chf: 1.7, grid_kwh: 4, local_kwh: 1, delta_chf: 0, delta_grid_kwh: 0 },
        more_local: null,
        without_zev: { total_chf: 1.6, grid_kwh: 5, local_kwh: 0, delta_chf: -0.1, delta_grid_kwh: 1 },
    }
    const solar = { start: '2026-01-01', end: '2026-01-16', self_kwh: 3, value_chf: 0.96 }
    const estimate = {
        unavailable: null, includes_shared: true, behind_meter: true, minimum_pct: 95, solar: null,
        totals: scenarios,
        months: [{
            month: '2026-01-01', incomplete: false, scenarios, solar: { ...solar, reason: null, coverage_pct: 99 },
        }, {
            month: '2026-02-01', incomplete: true, scenarios: null, solar: {
                start: '2026-02-01', end: '2026-02-15', coverage_pct: 81, reason: 'low_coverage', self_kwh: null, value_chf: null,
            },
        }],
    } satisfies SavingsEstimate

    function savingsTab(container: HTMLElement) {
        return Array.from(container.querySelectorAll<HTMLButtonElement>('[role="tab"]')).find(tab => tab.textContent === 'savings.tab')
    }

    async function submitSavings(container: HTMLElement, resultSelector = '.savings-values') {
        const price = () => container.querySelector<HTMLInputElement>('input[name=grid_chf_per_kwh]')
        await waitForCondition(() => !!price(), 'savings panel')
        expect(mockState.savings).not.toHaveBeenCalled()
        act(() => setInputValue(price()!, '0.32000'))
        act(() => price()!.form!.querySelector<HTMLButtonElement>('button[type=submit]')!.click())
        await waitForCondition(() => !!container.querySelector(resultSelector), 'savings results')
        return price
    }

    it.each([
        ['manager', 'tariff', '/tariffs'],
        ['manager', 'allocation', '/metering/quality?period_start=2026-01-01&period_end=2026-01-31'],
        ['participant', 'no_readings', null],
        ['manager', 'no_readings', '/metering/quality?period_start=2026-01-01&period_end=2026-01-31'],
        ['participant', 'tariff', null],
        ['participant', 'allocation', null],
    ] as const)('limits the %s recovery link for %s to accessible pages', async (role, unavailable, link) => {
        mockState.relation = role
        const missingMonth = unavailable === 'tariff' && role === 'participant'
        mockState.savings.mockResolvedValueOnce({ unavailable, ...(missingMonth && { missing_month: '2026-01-01' }) })
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=savings&period_start=2026-01-01&period_end=2026-01-31')
        await submitSavings(container, '.empty-state')
        const state = container.querySelector('.empty-state')!
        expect(state.textContent?.includes('savings.missingMonth')).toBe(missingMonth)
        expect(state.textContent?.includes('savings.contactManager')).toBe(role === 'participant' && unavailable === 'tariff')
        expect(state.querySelector('a')?.getAttribute('href') ?? null).toBe(link)
    })

    it('requires a personal link for viewers and discards results on revocation', async () => {
        mockState.relation = 'viewer'
        mockState.summary = managerSummary()
        const links = mockState.participantMemberships
        mockState.participantMemberships = []
        const client = new QueryClient()
        const container = await renderDashboard(undefined, client, '/dashboard?tab=savings')
        expect(savingsTab(container)).toBeUndefined()
        expect(container.querySelector('input[name=grid_chf_per_kwh]')).toBeNull()
        mockState.participantMemberships = links
        await rerenderDashboard()
        mockState.savings.mockResolvedValue(estimate)
        await submitSavings(container)
        expect(mockState.savings.mock.calls[0][0].participant_id).toBe('me')
        mockState.savings.mockRejectedValueOnce({ isAxiosError: true, response: { status: 404 } })
        await act(async () => { await client.refetchQueries({ queryKey: ['metering', 'savings'] }) })
        await waitForCondition(() => container.textContent!.includes('savings.denied'), 'revoked access')
        expect(container.querySelector('.savings-values')).toBeNull()
    })

    function selectValue(select: HTMLSelectElement, value: string) {
        act(() => {
            select.value = value
            select.dispatchEvent(new Event('change', { bubbles: true }))
        })
    }

    const sites = [
        { id: 'p1', name: 'Ben', valid_from: '2025-01-01', meters: [{ meter_id: 'M1', location: 'Flat 2' }] },
        { id: 'p2', name: 'Ben', valid_from: '2025-01-01', meters: [{ meter_id: 'M2', location: 'Parking 4' }] },
    ]

    it('distinguishes personal sites with the same start date and submits only the chosen one', async () => {
        mockState.relation = 'participant'
        mockState.participantMemberships = sites.map(({ id, valid_from }) => ({ id, valid_from, valid_to: null, live: true }))
        mockState.options = { participants: sites, references: [] }
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=savings')
        await waitForCondition(() => !!container.querySelector('[name=participant_id]'), 'personal sites')
        const selector = container.querySelector<HTMLSelectElement>('[name=participant_id]')!
        expect(Array.from(selector.options, o => o.text)).toEqual(['Flat 2', 'Parking 4'])
        selectValue(selector, 'p2')
        mockState.savings.mockResolvedValue(estimate)
        await submitSavings(container)
        const params = mockState.savings.mock.calls[0][0]
        expect(params).toMatchObject({ participant_id: 'p2', extra_local_pct: 20 })
        expect(params).not.toHaveProperty('managed')
        selectValue(selector, 'p1')
        expect(container.querySelector('.savings-values')).toBeNull()
    })

    it('uses dates only for ambiguous sites and meter IDs for missing or identical labels', async () => {
        mockState.relation = 'manager'
        mockState.participantMemberships = []
        mockState.options = { references: [], participants: [
            ...sites,
            { ...sites[0], id: 'p3', valid_from: '2026-02-01' },
            { ...sites[1], id: 'p4', meters: [{ meter_id: 'M4', location: 'Parking 4' }] },
            { ...sites[0], id: 'p5', meters: [{ meter_id: 'M5', location: '' }] },
        ] }
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=savings')
        await waitForCondition(() => !!container.querySelector('[name=participant_id]'), 'meter fallback')
        expect(Array.from(container.querySelectorAll('[name=participant_id] option'), o => o.textContent).slice(1)).toEqual([
            'Ben · Flat 2 · 2025-01-01', 'Ben · Parking 4 · M2', 'Ben · Flat 2 · 2026-02-01',
            'Ben · Parking 4 · M4', 'Ben · M5',
        ])
    })

    async function priceOption(picker: HTMLButtonElement, text: string) {
        await act(async () => {
            picker.click()
            // Mantine scrolls the active option into view. jsdom has no layout.
            document.querySelectorAll<HTMLElement>('[role=listbox] [role=option]').forEach(option => {
                option.scrollIntoView = vi.fn()
            })
        })
        expect(picker.getAttribute('aria-expanded')).toBe('true')
        const options = Array.from(document.querySelectorAll<HTMLElement>('[role=listbox] [role=option]'))
        return options.find(option => option.textContent?.includes(text))!
    }

    it('shows every year and price before choosing a profile and clears the estimate after a change', async () => {
        mockState.relation = 'participant'
        mockState.options = {
            participants: [{ id: 'me', name: 'Anna', valid_from: '2025-01-01', meters: [] }],
            references: [{ source: 'C1', annual_kwh: 8000, prices: [
                { year: 2025, chf_per_kwh: '0.32109' }, { year: 2026, chf_per_kwh: '0.31000' },
            ] }],
        }
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=savings&period_start=2025-12-01&period_end=2026-01-31')
        mockState.savings.mockResolvedValue(estimate)
        await submitSavings(container)
        const picker = container.querySelector<HTMLButtonElement>('[name=reference]')!
        expect(picker.textContent).toBe('savings.manual')
        expect(container.textContent).toContain('savings.sourceHint')
        const option = await priceOption(picker, 'savings.profiles.C1')
        expect(option.textContent).toContain('2025 · 0.32109 CHF/kWh')
        expect(option.textContent).toContain('2026 · 0.31 CHF/kWh')
        await act(async () => option.click())
        expect(picker.textContent).toBe(option.textContent)
        expect(container.textContent).toContain('savings.sourceHint')
        expect(container.querySelector('.savings-values')).toBeNull()
        expect(mockState.savings).toHaveBeenCalledTimes(1)
    })

    it.each(['admin', 'manager'])('lets a %s select an official-only estimate and change the suggested profile', async role => {
        mockState.relation = role
        mockState.participantMemberships = []
        const references = [
            { source: 'H3', annual_kwh: 4500, prices: [{ year: 2026, chf_per_kwh: '0.31000' }] },
            { source: 'H4', annual_kwh: 4500, prices: [{ year: 2026, chf_per_kwh: '0.32000' }] },
        ]
        mockState.options = { references, participants: sites }
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=savings')
        const selector = () => container.querySelector<HTMLSelectElement>('[name=participant_id]')
        await waitForCondition(() => !!selector(), 'participant choices')
        expect(selector()!.value).toBe('')
        expect(Array.from(selector()!.options, o => o.text).slice(1)).toEqual(['Ben · Flat 2', 'Ben · Parking 4'])
        const button = selector()!.form!.querySelector<HTMLButtonElement>('button[type=submit]')!
        expect(button.disabled).toBe(true)
        selectValue(selector()!, 'p1')
        const reference = container.querySelector<HTMLButtonElement>('[name=reference]')!
        expect(reference.value).toBe('H4')
        expect(container.textContent).toContain('savings.official')
        const profile = await priceOption(reference, 'savings.profiles.H3')
        await act(async () => profile.click())
        expect(reference.textContent).toContain('2026 · 0.31 CHF/kWh')
        mockState.savings.mockResolvedValue({
            ...estimate, behind_meter: false, reference: references[0],
            months: [{ month: '2026-01-01', incomplete: false, scenarios, solar: null }],
        } satisfies SavingsEstimate)
        act(() => button.click())
        await waitForCondition(() => !!container.querySelector('.savings-values'), 'official comparison')
        expect(mockState.savings.mock.calls[0][0]).toMatchObject({ managed: true, participant_id: 'p1', reference: 'H3' })
        expect(mockState.savings.mock.calls[0][0]).not.toHaveProperty('grid_chf_per_kwh')
        expect(container.querySelector('.savings-solar')).toBeNull()
        selectValue(selector()!, 'p2')
        expect(container.querySelector('.savings-values')).toBeNull()
        const manual = await priceOption(reference, 'savings.manual')
        await act(async () => manual.click())
        expect(container.querySelector('[name=grid_chf_per_kwh]')).not.toBeNull()
        expect(mockState.savings).toHaveBeenCalledTimes(1)
    })

    it('keeps focus on a manager’s explicit choice of the only available site', async () => {
        mockState.relation = 'manager'
        mockState.participantMemberships = []
        mockState.options = { participants: [sites[0]], references: [] }
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=savings')
        await waitForCondition(() => !!container.querySelector('[name=participant_id]'), 'participant choice')
        const selector = container.querySelector<HTMLSelectElement>('[name=participant_id]')!
        expect(selector.value).toBe('')
        selector.focus()
        selectValue(selector, 'p1')
        expect(document.activeElement).toBe(selector)
        expect(selector.value).toBe('p1')
    })

    it('keeps a manager’s own participation personal and shows the rounded H4 price', async () => {
        mockState.relation = 'manager'
        mockState.options = {
            participants: [{ id: 'me', name: 'Anna', valid_from: '2026-01-01', meters: [] }],
            references: [{ source: 'H4', annual_kwh: 4500, prices: [{ year: 2026, chf_per_kwh: '0.30840209332973' }] }],
        }
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=savings')
        await waitForCondition(() => !!container.querySelector('[name=reference]'), 'H4 price')
        const reference = container.querySelector<HTMLButtonElement>('[name=reference]')!
        expect(reference.value).toBe('H4')
        expect(reference.textContent).toContain('2026 · 0.3084 CHF/kWh')
        expect(container.querySelector('[name=participant_id]')).toBeNull()
        expect(container.textContent).toContain('Anna')
        const manual = await priceOption(reference, 'savings.manual')
        await act(async () => manual.click())
        mockState.savings.mockResolvedValue(estimate)
        await submitSavings(container)
        expect(mockState.savings.mock.calls[0][0]).not.toHaveProperty('managed')
        expect(container.querySelector('.savings-solar')).not.toBeNull()
    })

    function setSavingsWidth(width: number) {
        const bounds = vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 0, width, 800))
        cleanups.push(() => bounds.mockRestore())
    }

    async function openDetails(container: HTMLElement, label: string) {
        const summary = Array.from(container.querySelectorAll('summary')).find(el => el.textContent?.includes(label))!
        act(() => summary.click())
        await waitForCondition(() => !!summary.parentElement!.querySelector('table'), label)
        return summary.parentElement!.querySelector('table')!
    }

    it('shows costs and savings by month with totals and opens energy details without refetching', async () => {
        mockState.relation = 'participant'
        setSavingsWidth(1100)
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=savings&period_start=2026-01-01&period_end=2026-02-28')
        const priced = { ...scenarios, more_local: {
            total_chf: 1.55, grid_kwh: 3.5, local_kwh: 1.5, delta_chf: -0.15, delta_grid_kwh: -0.5,
        } }
        mockState.savings.mockResolvedValue({
            ...estimate, behind_meter: false, totals: {
                baseline: { total_chf: 3.4, grid_kwh: 8, local_kwh: 2, delta_chf: 0, delta_grid_kwh: 0 },
                without_zev: { total_chf: 3.2, grid_kwh: 10, local_kwh: 0, delta_chf: -0.2, delta_grid_kwh: 2 },
                more_local: null,
            },
            months: [
                { month: '2026-01-01', incomplete: false, scenarios: priced, solar: null },
                { month: '2026-02-01', incomplete: true, scenarios, solar: null },
            ],
        } satisfies SavingsEstimate)
        await submitSavings(container)
        const costs = container.querySelector('.savings-values')!
        expect(container.querySelector('.savings-comparison [type="radio"]')).toBeNull()
        expect(container.querySelector('.savings-solar')).toBeNull()
        expect(costs.querySelectorAll('tbody tr')).toHaveLength(2)
        expect(Array.from(costs.querySelectorAll('tbody td'), cell => cell.textContent)).toEqual([
            '1.60', '1.70', '−0.10', '1.55', '0.15', '1.60', '1.70', '−0.10', '—', '—',
        ])
        expect(Array.from(costs.querySelectorAll('tfoot td'), cell => cell.textContent)).toEqual([
            '3.20', '3.40', '−0.20', '—', '—',
        ])
        expect(container.textContent).toContain('savings.partial')
        expect(container.textContent).toContain('savings.missingLocal')
        const energy = await openDetails(container, 'savings.energy')
        expect(Array.from(energy.querySelectorAll('tbody tr:first-child td'), cell => cell.textContent)).toEqual([
            '5.0000', '4.0000', '1.0000', '3.5000', '1.5000', '0.5000',
        ])
        expect(costs.isConnected).toBe(true)
        expect(mockState.savings).toHaveBeenCalledTimes(1)
    })

    it('shows extra cost in the narrow comparison and omits it at zero extra points', async () => {
        mockState.relation = 'participant'
        setSavingsWidth(360)
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=savings')
        const baseline = { ...scenarios.baseline, total_chf: 1.5 }
        const priced = {
            baseline, without_zev: { ...scenarios.without_zev, delta_chf: 0.1 },
            more_local: { total_chf: 1.55, grid_kwh: 3.5, local_kwh: 1.5, delta_chf: 0.05, delta_grid_kwh: -0.5 },
        }
        const single = (data: typeof priced) => ({
            ...estimate, behind_meter: false, totals: data, months: [{ month: '2026-01-01', incomplete: false, scenarios: data, solar: null }],
        } satisfies SavingsEstimate)
        mockState.savings.mockResolvedValueOnce(single(priced))
        const price = await submitSavings(container)
        const summary = container.querySelector('.savings-comparison .stat-grid')!
        expect(summary.textContent).toContain('savings.saved')
        expect(summary.textContent).toContain('savings.additionalCost')
        expect(Array.from(summary.querySelectorAll('.stat-figure'), el => el.textContent)).toEqual(['0.10', '0.05'])
        expect(container.querySelector('.savings-values tfoot')).toBeNull()
        expect(container.querySelector('.savings-values tbody td:last-child')!.textContent).toBe('0.10')
        const extra = await openDetails(container, 'savings.higherShare')
        expect(Array.from(extra.querySelectorAll('tbody td'), el => el.textContent)).toEqual(['1.50', '1.55', '−0.05'])
        expect(mockState.savings).toHaveBeenCalledTimes(1)
        expect(container.textContent).toContain('savings.lossHint')

        act(() => setInputValue(container.querySelector<HTMLInputElement>('input[name=extra_local_pct]')!, '0'))
        mockState.savings.mockResolvedValueOnce(single({ ...priced, more_local: baseline }))
        act(() => price()!.form!.querySelector('button')!.click())
        await waitForCondition(() => !!container.querySelector('.savings-values'), 'ZEV comparison only')
        expect(container.querySelectorAll('.savings-comparison .stat-card')).toHaveLength(1)
        expect(container.querySelectorAll('.savings-values tbody td')).toHaveLength(3)
        expect(container.textContent).not.toContain('savings.higherShare')
    })

    it('shows monthly solar coverage and clears results and inputs on a community switch', async () => {
        mockState.relation = 'participant'
        mockState.summary = participantSummary('me')
        mockState.hourlyProfile = null
        mockState.secondMembershipInterval = 'monthly'
        const container = await renderDashboard(undefined, undefined, '/dashboard?period_start=2026-01-01&period_end=2026-02-28')
        act(() => savingsTab(container)!.click())
        mockState.savings.mockResolvedValue(estimate)
        const price = await submitSavings(container)
        expect(mockState.savings.mock.calls[0][0]).toEqual({
            zev_id: 'z1', participant_id: 'me', grid_chf_per_kwh: '0.32000', extra_local_pct: 20,
            date_from: '2026-01-01', date_to: '2026-02-28',
        })
        expect(container.textContent).toContain('savings.extraCost')
        expect(container.textContent).toContain('savings.low')
        expect(container.textContent).toContain('savings.shared')
        const months = container.querySelector('.savings-values')!
        expect(months.textContent).toContain('savings.without')
        expect(months.textContent).toContain('savings.noReadings')
        const selfUse = await openDetails(container, 'savings.selfUse')
        expect(selfUse.textContent).toContain('2026-01-01 – 2026-01-16')
        expect(Array.from(selfUse.querySelectorAll('tbody td'), cell => cell.textContent)).toEqual([
            '99\u00a0%', '3.0000', '0.96', '81\u00a0%', '—', '—',
        ])
        expect(selfUse.textContent).not.toContain('savings.noReadings')
        mockState.selectedZevId = 'z2'
        await rerenderDashboard()
        expect(container.querySelector('.savings-values')).toBeNull()
        await waitForCondition(() => price()?.value === '', 'new community form')
        expect(mockState.savings).toHaveBeenCalledTimes(1)
    })

    it('keeps separate solar windows in the breakdown and shows only measured self-use in the summary', async () => {
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=savings')
        mockState.savings.mockResolvedValue({
            ...estimate, solar: { self_kwh: 6, value_chf: 1.92 },
            months: [
                estimate.months[0],
                { month: '2026-02-01', incomplete: true, scenarios: null, solar: null },
                { month: '2026-03-01', incomplete: false, scenarios, solar: {
                    ...solar, reason: null, coverage_pct: 98, start: '2026-03-01', end: '2026-03-20',
                } },
            ],
        } satisfies SavingsEstimate)
        await submitSavings(container)
        const summary = container.querySelector('.savings-solar')!
        expect(summary.textContent).toContain('CHF 1.92')
        expect(summary.textContent).not.toContain('2026-01-01')
        const detail = await openDetails(container, 'savings.selfUse')
        expect(detail.textContent).toContain('2026-01-01 – 2026-01-16')
        expect(detail.textContent).toContain('2026-03-01 – 2026-03-20')
    })

    it('requires resubmission after date changes and keeps the price', async () => {
        mockState.relation = 'participant'
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=savings')
        mockState.savings.mockResolvedValue({
            ...estimate, months: [{ month: '2026-01-01', incomplete: false, scenarios, solar: {
                reason: 'no_data', start: null, end: null, coverage_pct: null, value_chf: null, self_kwh: null,
            } }],
        } satisfies SavingsEstimate)
        const price = await submitSavings(container)
        expect(container.textContent).toContain('savings.netOnly')
        await previousPeriod(container)
        await flush()
        expect(container.querySelector('.savings-values')).toBeNull()
        expect(price()?.value).toBe('0.32000')
        expect(price()?.form!.querySelector('button')!.disabled).toBe(false)
        expect(mockState.savings).toHaveBeenCalledTimes(1)
    })

    it('keeps the form visible and disables replay beyond 366 days', async () => {
        mockState.relation = 'participant'
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=savings&period_start=2025-01-01&period_end=2026-01-02')
        await waitForCondition(() => container.textContent!.includes('savings.limit'), 'period warning')
        const price = container.querySelector<HTMLInputElement>('input[name=grid_chf_per_kwh]')!
        expect(price.form!.querySelector('button')!.disabled).toBe(true)
        expect(mockState.savings).not.toHaveBeenCalled()
    })

    it.each(['manager', 'participant'])('shares the %s period and scope across balance and analysis', async relation => {
        mockState.relation = relation
        mockState.analysisCalls = []
        mockState.summary = relation === 'manager' ? managerSummary() : participantSummary('me')
        mockState.hourlyProfile = null
        const container = await renderDashboard()
        await previousPeriod(container)
        await flush()
        if (relation === 'manager') {
            await changeParticipant(container, 'p1')
            await flush()
        }
        const date = mockState.summaryCalls.at(-1)?.dateFrom
        const tab = (i: number) => container.querySelectorAll<HTMLButtonElement>('[role="tab"]')[i]
        expect(mockState.analysisCalls).toHaveLength(0)
        act(() => tab(1).click())
        await waitForCondition(() => mockState.analysisCalls.length >= 2, 'shared date and participant')
        const url = container.querySelector('[data-dashboard-url]')?.getAttribute('data-dashboard-url')
        expect(url).toMatch(/^\/dashboard\?/)
        expect(url).toContain('tab=analysis')
        expect(mockState.analysisCalls[0]).toEqual({
            date, zev: 'z1', scope: 'participant', participant: relation === 'manager' ? 'p1' : 'me',
        })
        expect(container.querySelectorAll('.period-selector')).toHaveLength(1)
        const count = mockState.analysisCalls.length
        act(() => container.querySelector<HTMLInputElement>('input[value="year"]')!.click())
        await waitForCondition(() => mockState.analysisCalls.length > count, '52-week comparison')
        expect(mockState.analysisCalls.at(-1)?.date).not.toBe(mockState.analysisCalls[1].date)
        act(() => tab(0).click())
        await flush()
        expect(container.querySelector('.period-selector-range')?.textContent).toContain(date)
        if (relation === 'manager') expect(participantSelect(container).value).toBe('p1')
    })

    it('uses a daily participant list in Analysis and remembers Hourly for Balance', async () => {
        mockState.relation = 'manager'
        mockState.hourlyProfile = null
        mockState.summary = (args: Record<string, unknown>) => args.bucket === 'hour'
            ? Promise.reject({ isAxiosError: true, response: { status: 422, data: { code: 'insufficient_resolution' } } })
            : managerSummary()
        const container = await renderDashboard(undefined, undefined, '/dashboard?period_start=2026-09-01&period_end=2026-09-28')
        const tab = (i: number) => container.querySelectorAll<HTMLButtonElement>('[role="tab"]')[i]
        const resolution = () => container.querySelector<HTMLOptionElement>('option[value="hour"]')!.parentElement as HTMLSelectElement
        act(() => {
            resolution().value = 'hour'
            resolution().dispatchEvent(new Event('change', { bubbles: true }))
        })
        await waitForCondition(() => !!container.textContent?.includes('apiErrors.insufficientResolution'), 'hourly rejection')
        act(() => tab(1).click())
        await waitForCondition(() => mockState.summaryCalls.at(-1)?.bucket === 'day', 'daily summary on Analysis')
        await changeParticipant(container, 'p1')
        await waitForCondition(() => mockState.summaryCalls.at(-1)?.participantId === 'p1', 'daily participant filter')
        expect(mockState.summaryCalls.at(-1)?.bucket).toBe('day')
        act(() => tab(0).click())
        await waitForCondition(() => mockState.summaryCalls.at(-1)?.bucket === 'hour', 'hourly summary on Balance')
        expect(resolution().value).toBe('hour')
    })

    it('starts Analysis on the last 28 closed Swiss days when Balance has no explicit dates', async () => {
        vi.useFakeTimers({ toFake: ['Date'] })
        vi.setSystemTime(new Date('2026-09-30T22:30:00Z'))
        mockState.relation = 'manager'
        mockState.analysisCalls = []
        mockState.summary = managerSummary()
        const container = await renderDashboard()
        await act(async () => {
            container.querySelectorAll<HTMLButtonElement>('[role="tab"]')[1].click()
            await vi.dynamicImportSettled()
        })
        await flush()
        expect(mockState.analysisCalls.map(call => call.date)).toEqual(['2026-09-03', '2026-08-06'])
        expect(container.querySelector('.period-selector-trigger')?.textContent).toContain('pages.analysis.lastDays')
        expect(container.querySelectorAll('.dashboard-filter input')).toHaveLength(2)

        await previousPeriod(container)
        await flush()
        expect(container.querySelector('.period-selector-range')?.textContent).toContain('2026-08-06 – 2026-09-02')
        act(() => container.querySelectorAll<HTMLButtonElement>('[role="tab"]')[0].click())
        await previousPeriod(container)
        await flush()
        expect(mockState.summaryCalls.at(-1)).toMatchObject({ dateFrom: '2026-07-09', dateTo: '2026-08-05' })
    })

    it.each(['01', '22'])('resets to rolling days on a Swiss March 1 scope change from February %s', async start => {
        vi.useFakeTimers({ toFake: ['Date'] })
        vi.setSystemTime(new Date('2026-02-28T23:15:00Z'))
        mockState.relation = 'participant'
        mockState.secondMembershipInterval = 'quarterly'
        mockState.summary = participantSummary('me')
        mockState.analysisCalls = []
        const path = `/dashboard?tab=analysis&period_start=2026-02-${start}&period_end=2026-02-28`
        const container = await renderDashboard(undefined, undefined, path)
        await act(async () => { await vi.dynamicImportSettled() })
        await flush()
        expect(mockState.analysisCalls[1].date).toBe(start === '01' ? '2026-01-01' : '2026-02-15')
        mockState.selectedZevId = 'z2'
        await rerenderDashboard()
        await flush()
        expect(mockState.analysisCalls.filter(r => r.zev === 'z2').map(r => r.date)).toEqual(['2026-02-01', '2026-01-04'])
        expect(container.querySelector('[data-dashboard-url]')?.getAttribute('data-dashboard-url')).toContain('analysis_period=28')
        expect(container.querySelector('.period-selector-trigger')?.textContent).toContain('pages.analysis.lastDays')
    })

    it.each([
        ['2026-12-01', '2026-11-01 – 2026-11-30'],
        ['2026-10-01', '2026-07-01 – 2026-09-30'],
    ])('steps back identically via the empty state and arrow from %s', async (from, previous) => {
        vi.useFakeTimers({ toFake: ['Date'] })
        vi.setSystemTime(new Date('2026-12-10T12:00:00Z'))
        mockState.relation = 'manager'
        mockState.summary = managerSummary()
        const path = `/dashboard?tab=analysis&period_start=${from}&period_end=2026-12-31`
        const container = await renderDashboard(undefined, undefined, path)
        await act(async () => { await vi.dynamicImportSettled() })
        await waitForCondition(() => !!container.querySelector('.empty-state button'), 'empty Analysis period')
        const range = () => container.querySelector('.period-selector-range')?.textContent
        await act(async () => container.querySelector<HTMLButtonElement>('.empty-state button')!.click())
        await flush()
        expect(range()).toContain(previous)
        await act(async () => container.querySelector<HTMLButtonElement>('[aria-label="pages.invoices.nextPeriod"]')!.click())
        await flush()
        expect(range()).toContain(from)
        await previousPeriod(container)
        await flush()
        expect(range()).toContain(previous)
    })

    it('moves the implicit Analysis window after sleep but leaves a stepped window alone', async () => {
        vi.useFakeTimers({ toFake: ['Date'] })
        vi.setSystemTime(new Date('2026-09-30T21:30:00Z'))
        mockState.relation = 'manager'
        mockState.summary = managerSummary()
        mockState.summaryCalls = []
        const container = await renderDashboard(undefined, undefined, '/dashboard?tab=analysis')
        const range = () => container.querySelector('.period-selector-range')?.textContent
        expect(range()).toContain('2026-09-02 – 2026-09-29')
        vi.setSystemTime(new Date('2026-09-30T22:30:00Z'))
        act(() => { window.dispatchEvent(new Event('pageshow')) })
        await flush()
        expect(range()).toContain('2026-09-03 – 2026-09-30')
        expect(mockState.summaryCalls.at(-1)).toMatchObject({ dateFrom: '2026-09-03', dateTo: '2026-09-30' })
        await previousPeriod(container)
        vi.setSystemTime(new Date('2026-10-03T12:00:00Z'))
        act(() => { window.dispatchEvent(new Event('focus')) })
        expect(range()).toContain('2026-08-06 – 2026-09-02')
    })

    it('offers both choices directly when there is only one participant', async () => {
        mockState.relation = 'manager'
        const summary = managerSummary()
        mockState.summary = { ...summary, participant_stats: summary.participant_stats.slice(0, 1) }
        const container = await renderDashboard()
        expect(container.querySelectorAll('.dashboard-filter input[type=radio]')).toHaveLength(2)
        await changeParticipant(container, 'p1')
        await flush()
        expect(mockState.summaryCalls.at(-1)?.participantId).toBe('p1')
    })

    it.each(['manager', 'viewer'])('distinguishes repeated participant names by site and preserves selection by ID for a %s', async relation => {
        mockState.relation = relation
        mockState.hourlyProfile = null
        const base = managerSummary()
        mockState.summary = {
            ...base, selected_participant_name: 'Ben Consumer',
            participant_stats: base.participant_stats.map((row, i) => ({
                ...row, participant_name: 'Ben Consumer', meters: [{ meter_id: `M${i}`, location: i ? 'Garage' : 'Flat 2' }],
            })),
        }
        const container = await renderDashboard()
        const labels = ['Ben Consumer · Flat 2', 'Ben Consumer · Garage']
        expect(Array.from(participantSelect(container).options, option => option.text).slice(1)).toEqual(labels)
        expect(Array.from(container.querySelectorAll('.participant-select'), button => button.textContent)).toEqual(labels)
        await changeParticipant(container, 'p2')
        await flush()
        expect(mockState.summaryCalls.at(-1)?.participantId).toBe('p2')
        expect(participantSelect(container).selectedOptions[0].text).toBe(labels[1])
        expect(container.querySelector('.participant-select[aria-pressed="true"]')?.textContent).toBe(labels[1])
        mockState.summary = { ...base, participant_stats: [] }
        await previousPeriod(container)
        await flush()
        expect(container.querySelector('.dashboard-filter')?.textContent).toContain(labels[1])
    })

    it('distinguishes a retained selection from a namesake who is alone in the next period', async () => {
        mockState.relation = 'manager'
        mockState.hourlyProfile = null
        const base = managerSummary()
        const only = (id: string) => ({
            ...base,
            participant_stats: [{ ...base.participant_stats[0], participant_id: id, participant_name: 'Ben' }],
        })
        mockState.summary = { ...base, participant_stats: base.participant_stats.map(row => ({ ...row, participant_name: 'Ben' })) }
        const container = await renderDashboard()
        await changeParticipant(container, 'p1')
        await flush()
        expect(participantSelect(container).selectedOptions[0].text).toContain('participationId p1')
        mockState.referenceLabel = 'Teilnahme'
        mockState.summary = only('p2')
        await previousPeriod(container)
        await flush()
        const select = participantSelect(container)
        expect(select.value).toBe('p1')
        expect(Array.from(select.options, option => option.text).slice(1)).toEqual([
            'Ben · Teilnahme p1', 'Ben · Teilnahme p2',
        ])
        expect(container.querySelectorAll('.participant-select')).toHaveLength(1)
        expect(container.querySelector('.participant-select')?.textContent).toBe(select.options[2].text)
        await act(async () => {
            container.querySelectorAll<HTMLButtonElement>('[role="tab"]')[1].click()
            await vi.dynamicImportSettled()
        })
        await flush()
        expect(participantSelect(container).value).toBe('p1')
        expect(participantSelect(container).selectedOptions[0].text).toContain('Teilnahme p1')
    })

    it.each([
        { start: '2026-02-01', labels: ['2025-01-01', '2026-02-01'] },
        { start: '2025-01-01', labels: ['M1, M2', 'M3, M4'] },
    ])('compares the same locations in either order and prefers distinct start dates ($start) to meter numbers', async ({ start, labels }) => {
        mockState.relation = 'manager'
        const base = managerSummary()
        const meters = [
            [{ meter_id: 'M1', location: 'Garage' }, { meter_id: 'M2', location: 'Flat' }],
            [{ meter_id: 'M3', location: 'Flat' }, { meter_id: 'M4', location: 'Garage' }],
        ]
        mockState.summary = {
            ...base, participant_stats: base.participant_stats.map((row, i) => ({
                ...row, participant_name: 'Ben', meters: meters[i], valid_from: i ? start : '2025-01-01',
            })),
        }
        const container = await renderDashboard()
        expect(Array.from(participantSelect(container).options, option => option.text).slice(1))
            .toEqual(labels.map(label => `Ben · Flat, Garage · ${label}`))
    })

    it('keeps the kWh value clear of the next wrapped name for adjacent small grid consumers', async () => {
        mockState.relation = 'manager'
        const base = managerSummary()
        mockState.summary = {
            ...base,
            zev_totals: { produced_kwh: 0, consumed_kwh: 94, imported_kwh: 94, exported_kwh: 0 },
            participant_stats: [78, 8, 8].map((kwh, i) => ({
                ...base.participant_stats[0], participant_id: `p${i}`, participant_name: i ? 'Ben Consumer' : 'Anna Consumer',
                meters: i ? [{ meter_id: `M${i}`, location: `Garage – Charging space ${i}` }] : [],
                total_consumed_kwh: kwh, total_produced_kwh: 0, from_zev_kwh: 0, from_grid_kwh: kwh,
            })),
        }
        const container = await renderDashboard()
        const [, first, second] = container.querySelectorAll('.sankey-participant-label')
        expect(first.querySelectorAll('tspan')).toHaveLength(2)
        expect(second.querySelectorAll('tspan')).toHaveLength(2)
        const firstValueY = Number(first.nextElementSibling!.getAttribute('y'))
        const secondNameY = Number(second.querySelector('tspan')!.getAttribute('y'))
        expect(secondNameY - firstValueY).toBeGreaterThanOrEqual(13)
    })

    it('keeps meter endings visible in the flow chart for long organisation names', async () => {
        mockState.relation = 'manager'
        const base = managerSummary()
        mockState.summary = {
            ...base, participant_stats: base.participant_stats.map((row, i) => ({
                ...row, participant_name: 'Atelier für nachhaltige Architektur und Gebäudetechnik Muster AG',
                meters: [{ meter_id: `CH100360123450000000000000001234${i}`, location: 'Büro' }],
            })),
        }
        const container = await renderDashboard()
        const labels = Array.from(container.querySelectorAll('.sankey-participant-label'), node => node.textContent)
        expect(labels).toEqual(expect.arrayContaining([expect.stringContaining('12340'), expect.stringContaining('12341')]))
    })

    it('uses the full participation ID when both short references coincide', async () => {
        mockState.relation = 'manager'
        const base = managerSummary()
        mockState.summary = {
            ...base, participant_stats: base.participant_stats.map(row => ({
                ...row, participant_name: 'Ben', participant_id: `12345678-${row.participant_id}`,
            })),
        }
        const container = await renderDashboard()
        expect(Array.from(participantSelect(container).options, option => option.text).slice(1)).toEqual([
            'Ben · pages.dashboard.participationId 12345678-p1', 'Ben · pages.dashboard.participationId 12345678-p2',
        ])
    })

    it('uses distinct meter IDs for identical locations and a translated reference if no meters are returned', async () => {
        mockState.relation = 'manager'
        const base = managerSummary()
        mockState.summary = {
            ...base,
            participant_stats: [
                ...base.participant_stats.map((row, i) => ({
                    ...row, participant_name: 'Ben', meters: [{ meter_id: `M${i}`, location: 'Garage' }],
                })),
                ...base.participant_stats.map(row => ({ ...row, participant_id: `other-${row.participant_id}`, participant_name: 'Sam' })),
            ],
        }
        const container = await renderDashboard()
        expect(Array.from(participantSelect(container).options, option => option.text).slice(1)).toEqual([
            'Ben · Garage · M0', 'Ben · Garage · M1',
            'Sam · pages.dashboard.participationId other-p1', 'Sam · pages.dashboard.participationId other-p2',
        ])
    })

    it('manager row click selects the participant and loads the hourly profile', async () => {
        mockState.relation = 'manager'
        mockState.summaryCalls = []
        mockState.summary = ((args: Record<string, unknown>) => {
            const base = managerSummary()
            if (args?.participantId === 'p1') {
                return { ...base, selected_participant_name: 'Alice' }
            }
            return base
        }) as unknown
        mockState.hourlyProfile = null
        mockState.hourlyCalls = []
        const container = await renderDashboard()
        expect(container.textContent).not.toContain('pages.dashboard.hourlyProfile.title')

        mockState.hourlyProfile = [{ hour: 10, from_zev_kwh: 1.5, from_grid_kwh: 0.5 }]
        const rows = container.querySelectorAll('tbody tr')
        expect(rows.length).toBe(2)
        await act(async () => {
            rows[0].dispatchEvent(new MouseEvent('click', { bubbles: true }))
        })
        await waitForCondition(() => profileHeading(container) !== undefined, 'selected participant profile')

        expect(mockState.hourlyCalls.some((call) => call.participantId === 'p1')).toBe(true)
        expect(mockState.summaryCalls.some((call) => call.participantId === 'p1')).toBe(true)
        expect(container.textContent).toContain('pages.dashboard.hourlyProfile.title')

        // Dropdown reflects the selection.
        expect(participantSelect(container).value).toBe('p1')

        // Selected row is highlighted (re-query after re-render).
        const updatedRows = container.querySelectorAll('tbody tr')
        expect(updatedRows.length).toBe(2)
        expect(updatedRows[0].classList.contains('is-selected')).toBe(true)
        const selectedButton = updatedRows[0].querySelector('button.participant-select')
        expect(selectedButton?.getAttribute('aria-current')).toBe('true')
        expect(updatedRows[1].querySelector('button.participant-select')?.hasAttribute('aria-current')).toBe(false)

        // Hourly heading names the participant.
        const hourlyHeading = Array.from(container.querySelectorAll('h3')).find((h) =>
            h.textContent?.includes('pages.dashboard.hourlyProfile.title'),
        )
        expect(hourlyHeading?.textContent).toContain('Alice')

        // Table shows Alice's actual breakdown values.
        expect(updatedRows[0].textContent).toContain('35 kWh')
        expect(updatedRows[0].textContent).toContain('15 kWh')

        // Community KPIs stay ZEV-wide.
        const kpiRow = container.querySelector('.kpi-row')
        expect(kpiRow?.textContent).toContain('100\u00a0kWh')
        expect(kpiRow?.textContent).toContain('80\u00a0kWh')
        expect(kpiRow?.textContent).toContain('20\u00a0kWh')
        expect(kpiRow?.textContent).toContain('40\u00a0kWh')

        // Balance chart heading is filtered to the participant.
        const balanceHeading = Array.from(container.querySelectorAll('h3')).find((h) =>
            h.textContent?.includes('pages.dashboard.consumptionAndProduction'),
        )
        expect(balanceHeading?.textContent).toContain('Alice')
    })

    it('manager community switch clears the participant filter before requesting', async () => {
        mockState.relation = 'manager'
        mockState.summaryCalls = []
        mockState.summary = managerSummary()
        mockState.hourlyProfile = null
        mockState.hourlyCalls = []
        const container = await renderDashboard()

        await act(async () => {
            container.querySelector('tbody tr')?.dispatchEvent(new MouseEvent('click', { bubbles: true }))
        })
        await flush()
        expect(mockState.summaryCalls.some((call) => call.zevId === 'z1' && call.participantId === 'p1')).toBe(true)

        mockState.summary = new Promise(() => {})
        mockState.selectedZevId = 'z2'
        await rerenderDashboard()
        await flush()

        const z2Summaries = mockState.summaryCalls.filter((call) => call.zevId === 'z2')
        expect(z2Summaries.length).toBeGreaterThan(0)
        expect(z2Summaries.every((call) => call.participantId === undefined)).toBe(true)
        expect(mockState.hourlyCalls.some((call) => call.zevId === 'z2')).toBe(false)
        expect(container.querySelector('.filter-bar-fields')?.textContent).not.toContain('pages.dashboard.participant')
        expect(container.textContent).not.toContain('Alice')
    })

    it('drops the manager selection and choices across an account change in the same community', async () => {
        mockState.relation = 'manager'
        mockState.summary = managerSummary()
        mockState.hourlyProfile = null
        const client = new QueryClient()
        const container = await renderDashboard(undefined, client)
        await changeParticipant(container, 'p1')
        await flush()
        expect(participantSelect(container).value).toBe('p1')

        client.clear() // Auth clears cached data when the account changes.
        mockState.userId++
        mockState.summary = new Promise(() => {})
        await rerenderDashboard()
        await flush()
        expect(mockState.summaryCalls.at(-1)?.participantId).toBeUndefined()
        expect(container.textContent).not.toContain('Alice')
        expect(container.textContent).not.toContain('Bob')
    })

    it('manager participant buttons and numeric cells select their rows', async () => {
        mockState.relation = 'manager'
        mockState.summaryCalls = []
        mockState.summary = managerSummary()
        mockState.hourlyProfile = null
        mockState.hourlyCalls = []
        const container = await renderDashboard()
        const rows = container.querySelectorAll('.participant-table tbody tr')
        expect(rows.length).toBe(2)
        const button = rows[1].querySelector('button.participant-select') as HTMLButtonElement
        expect(button.tabIndex).toBeGreaterThanOrEqual(0)
        button.focus()
        expect(document.activeElement).toBe(button)
        await act(async () => {
            button.click()
        })
        // jsdom cannot synthesize native Enter/Space button activation; the real browser check covers it.
        await waitForCondition(() => {
            const settledRows = container.querySelectorAll('.participant-table tbody tr')
            return settledRows.length === 2 && settledRows[1].classList.contains('is-selected') &&
                mockState.hourlyCalls.some((call) => call.participantId === 'p2')
        }, 'Bob selection')
        expect(mockState.hourlyCalls.filter((call) => call.participantId === 'p2').length).toBe(1)

        const numericCell = container.querySelector('.participant-table tbody tr:first-child td.numeric')
        await act(async () => {
            numericCell?.dispatchEvent(new MouseEvent('click', { bubbles: true }))
        })
        await waitForCondition(() => {
            const settledRows = container.querySelectorAll('.participant-table tbody tr')
            return settledRows.length === 2 && settledRows[0].classList.contains('is-selected') &&
                mockState.hourlyCalls.some((call) => call.participantId === 'p1')
        }, 'Alice selection')
        expect(mockState.hourlyCalls.some((call) => call.participantId === 'p1')).toBe(true)
        expect(container.querySelector('.participant-table tbody tr:first-child')?.classList.contains('is-selected')).toBe(true)
    })

    it('participant energy flow requires current_participant_id', async () => {
        mockState.relation = 'participant'
        mockState.hourlyProfile = null
        mockState.hourlyCalls = []
        mockState.summaryCalls = []

        mockState.summary = participantSummary(null)
        const withoutId = await renderDashboard()
        expect(withoutId.textContent).not.toContain('pages.dashboard.energyFlow.title')

        mockState.summary = participantSummary('me')
        const withId = await renderDashboard()
        expect(withId.textContent).toContain('pages.dashboard.energyFlow.title — Z1')

        // From-ZEV share KPI: 35 of 50 kWh = 70 %.
        expect(withId.textContent).toContain('pages.dashboard.participantStats.fromZevShare')
        expect(withId.textContent).toContain('70\u00a0%')
    })

    it('a participant uses its membership interval and subtitle', async () => {
        vi.useFakeTimers({ toFake: ['Date'] })
        vi.setSystemTime(new Date(2026, 10, 15, 12))
        mockState.relation = 'participant'
        mockState.membershipInterval = 'quarterly'
        mockState.summary = participantSummary('me')
        mockState.summaryCalls = []
        const container = await renderDashboard()
        expect(container.textContent).toContain('pages.zevs.billingIntervals.quarterly')
        expect(container.textContent).toContain('dashboard.participantDescription')
        expect(container.textContent).not.toContain('dashboard.description')
        expect(mockState.summaryCalls[0]).toMatchObject({ dateFrom: '2026-10-01', dateTo: '2026-12-31' })
    })

    it('a manager uses the ZEV record interval and energy balance subtitle', async () => {
        mockState.relation = 'manager'
        mockState.membershipInterval = 'quarterly'
        mockState.summary = managerSummary()
        const container = await renderDashboard()
        expect(container.textContent).toContain('pages.zevs.billingIntervals.monthly')
        expect(container.textContent).toContain('pages.energyBalancePage.description')
    })

    it('waits for a missing participant interval before requesting data', async () => {
        vi.useFakeTimers({ toFake: ['Date'] })
        vi.setSystemTime(new Date(2026, 10, 15, 12))
        mockState.relation = 'participant'
        mockState.membershipInterval = undefined
        mockState.summary = participantSummary('me')
        mockState.summaryCalls = []
        mockState.hourlyCalls = []
        const container = await renderDashboard()
        expect(mockState.summaryCalls).toHaveLength(0)
        expect(mockState.hourlyCalls).toHaveLength(0)
        expect(container.querySelector('.period-selector-trigger')).toBeNull()
        mockState.membershipInterval = 'quarterly'
        await rerenderDashboard()
        await flush()
        expect(mockState.summaryCalls[0]).toMatchObject({ dateFrom: '2026-10-01', dateTo: '2026-12-31' })
        expect(container.textContent).toContain('pages.zevs.billingIntervals.quarterly')
    })

    it.each([
        ['quarterly', '2026-10-01', '2026-12-31'],
        ['semi_annual', '2026-07-01', '2026-12-31'],
        ['annual', '2026-01-01', '2026-12-31'],
    ])('switching a participant to a %s community resets the selected period', async (interval, dateFrom, dateTo) => {
        vi.useFakeTimers({ toFake: ['Date'] })
        vi.setSystemTime(new Date(2026, 10, 15, 12))
        mockState.relation = 'participant'
        mockState.secondMembershipInterval = interval
        mockState.summary = participantSummary('me')
        mockState.summaryCalls = []
        const container = await renderDashboard()
        expect(mockState.summaryCalls[0]).toMatchObject({ zevId: 'z1', dateFrom: '2026-11-01', dateTo: '2026-11-30' })
        await previousPeriod(container)
        await flush()
        expect(mockState.summaryCalls.at(-1)).toMatchObject({ dateFrom: '2026-10-01', dateTo: '2026-10-31' })

        mockState.selectedZevId = 'z2'
        await rerenderDashboard()
        await flush()
        expect(container.textContent).toContain(`pages.zevs.billingIntervals.${interval}`)
        expect(container.querySelector('.period-selector-trigger')?.textContent).toContain(`${dateFrom} – ${dateTo}`)
        const requests = mockState.summaryCalls.filter((call) => call.zevId === 'z2')
        expect(requests.length).toBeGreaterThan(0)
        expect(requests.every((call) => call.dateFrom === dateFrom && call.dateTo === dateTo)).toBe(true)
    })

    it.each(['missing', 'empty'])('participant flow falls back to the summary ID with %s membership data', async (membershipState) => {
        mockState.relation = 'participant'
        mockState.hourlyProfile = null
        mockState.membershipsAvailable = membershipState !== 'missing'
        mockState.participantMemberships = []
        const base = participantSummary('me')
        mockState.summary = {
            ...base,
            zev_participant_stats: [
                ...base.zev_participant_stats,
                { participant_id: 'other', participant_name: 'Other', total_consumed_kwh: 30, total_produced_kwh: 0, from_zev_kwh: 20, from_grid_kwh: 10 },
            ],
        }
        const container = await renderDashboard(createElement(ParticipantDashboardBody, {
            interval: 'monthly',
            period: { from: '2026-10-01', to: '2026-10-31' },
            onPeriodChange: vi.fn(),
            periodReady: true,
        }))
        const titles = Array.from(container.querySelectorAll('svg title'), title => title.textContent)
        expect(titles).toContain('Me: 50 kWh')
        expect(titles).toContain('pages.dashboard.energyFlow.others: 30 kWh')
        expect(titles).not.toContain('Other: 30 kWh')
        expect(titles).toContain('pages.dashboard.energyFlow.localConsumption → Me: 35 kWh')
        expect(titles).toContain('pages.dashboard.energyFlow.gridImport → Me: 15 kWh')
    })

    it('participant flow omits a zero-consumption account node and groups consuming records as others', async () => {
        mockState.relation = 'participant'
        mockState.hourlyProfile = null
        const base = participantSummary('me')
        mockState.summary = {
            ...base,
            totals: { consumed_from_zev_kwh: 0, imported_from_grid_kwh: 0, total_consumed_kwh: 0 },
            zev_totals: { produced_kwh: 20, consumed_kwh: 30, imported_kwh: 10, exported_kwh: 0 },
            zev_participant_stats: [
                { ...base.zev_participant_stats[0], total_consumed_kwh: 0, total_produced_kwh: 0, from_zev_kwh: 0, from_grid_kwh: 0 },
                { participant_id: 'other', participant_name: 'Other', total_consumed_kwh: 30, total_produced_kwh: 0, from_zev_kwh: 20, from_grid_kwh: 10 },
            ],
        }
        const container = await renderDashboard()
        const titles = Array.from(container.querySelectorAll('svg title'), title => title.textContent)
        expect(titles).toContain('pages.dashboard.energyFlow.others: 30 kWh')
        expect(titles.some(title => title?.includes('Me'))).toBe(false)
        expect(titles.some(title => title?.includes('pages.dashboard.participantStats.totalConsumption'))).toBe(false)
        expect(titles).toContain('pages.dashboard.energyFlow.localConsumption → pages.dashboard.energyFlow.others: 20 kWh')
        expect(titles).toContain('pages.dashboard.energyFlow.gridImport → pages.dashboard.energyFlow.others: 10 kWh')
    })

    it('participant flow combines all current records and leaves ended records with others', async () => {
        mockState.relation = 'participant'
        mockState.hourlyProfile = null
        mockState.participantMemberships = [
            { id: 'me', valid_from: '2026-01-01', valid_to: null, live: true },
            { id: 'parking', valid_from: '2026-01-01', valid_to: null, live: true },
            { id: 'ended', valid_from: '2026-01-01', valid_to: '2026-01-31', live: false },
        ]
        const base = participantSummary('me')
        mockState.summary = {
            ...base,
            totals: { consumed_from_zev_kwh: 55, imported_from_grid_kwh: 25, total_consumed_kwh: 80 },
            zev_totals: { produced_kwh: 100, consumed_kwh: 130, imported_kwh: 75, exported_kwh: 45 },
            zev_participant_stats: [
                ...base.zev_participant_stats,
                { participant_id: 'parking', participant_name: 'Me', total_consumed_kwh: 30, total_produced_kwh: 0, from_zev_kwh: 20, from_grid_kwh: 10 },
                { participant_id: 'ended', participant_name: 'Former me', total_consumed_kwh: 40, total_produced_kwh: 0, from_zev_kwh: 0, from_grid_kwh: 40 },
                { participant_id: 'other', participant_name: 'Other', total_consumed_kwh: 10, total_produced_kwh: 0, from_zev_kwh: 0, from_grid_kwh: 10 },
            ],
        }
        const container = await renderDashboard()
        const titles = Array.from(container.querySelectorAll('svg title'), title => title.textContent)
        expect(titles).toContain('pages.dashboard.participantStats.totalConsumption: 80 kWh')
        expect(titles).toContain('pages.dashboard.energyFlow.others: 50 kWh')
        expect(titles).not.toContain('Me: 50 kWh')
        expect(titles).toContain('pages.dashboard.energyFlow.localConsumption → pages.dashboard.participantStats.totalConsumption: 55 kWh')
        expect(titles).toContain('pages.dashboard.energyFlow.gridImport → pages.dashboard.participantStats.totalConsumption: 25 kWh')
    })

    it.each(['loading', 'error'] as const)('participant hourly profile remains available while the summary is %s', async (summaryState) => {
        mockState.relation = 'participant'
        mockState.summary = summaryState === 'loading'
            ? new Promise(() => {})
            : () => Promise.reject(new Error('Summary unavailable'))
        mockState.hourlyProfile = [{ hour: 10, from_zev_kwh: 1.5, from_grid_kwh: 0.5 }]
        const container = await renderDashboard()

        await waitForCondition(() => profileHeading(container) !== undefined, 'participant profile')
        if (summaryState === 'error') {
            await waitForCondition(() => container.textContent?.includes('pages.dashboard.failedAnalytics') === true, 'summary error')
        }
        expect(container.textContent).toContain('pages.dashboard.hourlyProfile.title')
        expect(container.textContent).not.toContain('pages.dashboard.participantStats.totalConsumption')
    })

    it('participant profile retry refetches only the profile when both queries fail', async () => {
        mockState.relation = 'participant'
        mockState.summaryCalls = []
        mockState.hourlyCalls = []
        mockState.summary = () => Promise.reject(new Error('Summary unavailable'))
        mockState.hourlyProfile = () => Promise.reject(new Error('Profile unavailable'))
        const container = await renderDashboard()
        await waitForCondition(() => profileNotice(container) !== undefined &&
            container.textContent?.includes('pages.dashboard.failedAnalytics') === true, 'summary and profile errors')
        expect(container.querySelectorAll('[role="alert"]')).toHaveLength(2)
        expect(profileHeading(container)).toBeUndefined()

        const profile = deferred<ProfileData>()
        mockState.hourlyProfile = profile.promise
        const summaryCallsBeforeRetry = mockState.summaryCalls.length
        const retry = profileNotice(container)!.querySelector<HTMLButtonElement>('button')!
        expect(retry.textContent).toContain('common.retry')
        retry.focus()
        await act(async () => retry.click())
        await waitForCondition(() => container.querySelector('[role="status"][aria-label="pages.dashboard.hourlyProfile.loading"]') !== null, 'profile loading feedback')
        const section = container.querySelector('[role="group"][aria-label="pages.dashboard.hourlyProfile.title"]')
        expect(document.activeElement).toBe(section)
        expect(container.querySelector('[role="status"]')?.textContent).toContain('pages.dashboard.hourlyProfile.loading')
        expect(profileNotice(container)).toBeUndefined()
        expect(mockState.hourlyCalls).toHaveLength(2)
        expect(mockState.hourlyCalls[1].participantId).toBeUndefined()

        await act(async () => profile.resolve([{ hour: 10, from_zev_kwh: 1.5, from_grid_kwh: 0.5 }]))
        await waitForCondition(() => profileHeading(container) !== undefined, 'retried profile')
        expect(document.activeElement).toBe(section)
        expect(profileNotice(container)).toBeUndefined()
        expect(container.querySelector('[role="status"][aria-label="pages.dashboard.hourlyProfile.loading"]')).toBeNull()
        expect(container.querySelector('[role="alert"]')?.textContent).toContain('pages.dashboard.failedAnalytics')
        expect(mockState.summaryCalls).toHaveLength(summaryCallsBeforeRetry)
    })

    it.each(['loading', 'error'] as const)('manager profile stays identifiable with an uncached %s summary', async (summaryState) => {
        mockState.hourlyProfile = [{ hour: 10, from_zev_kwh: 1.5, from_grid_kwh: 0.5 }]
        const container = await renderProfile('manager')
        await waitForCondition(() => profileHeading(container) !== undefined, 'initial profile')
        const initialDate = mockState.summaryCalls.at(-1)?.dateFrom
        mockState.summary = summaryState === 'loading'
            ? new Promise(() => {})
            : () => Promise.reject(new Error('Summary unavailable'))
        const profile = deferred<ProfileData>()
        mockState.hourlyProfile = profile.promise
        await previousPeriod(container)
        await waitForCondition(() => mockState.hourlyCalls.length === 2, 'new period profile request')
        expect(mockState.summaryCalls.at(-1)?.dateFrom).not.toBe(initialDate)
        expect(container.querySelector('.participant-table')).toBeNull()
        if (summaryState === 'loading') {
            expect(participantSelect(container).value).toBe('p1')
            expect(participantSelect(container).selectedOptions[0].textContent).toBe('Alice')
        } else {
            await waitForCondition(() => !!container.querySelector('.dashboard-filter input:checked'), 'selected participant fallback')
            const selected = container.querySelector<HTMLInputElement>('.dashboard-filter input:checked')!
            expect(selected.value).toBe('p1')
            expect(selected.closest('label')?.textContent).toBe('Alice')
        }

        await act(async () => profile.resolve([{ hour: 10, from_zev_kwh: 1.5, from_grid_kwh: 0.5 }]))
        await waitForCondition(() => profileHeading(container) !== undefined, 'new period profile')
        if (summaryState === 'error') {
            await waitForCondition(() => container.textContent?.includes('pages.dashboard.failedAnalytics') === true, 'new period summary error')
        }
        expect(profileHeading(container)?.textContent).toContain('Alice')
        expect(mockState.hourlyCalls.at(-1)?.participantId).toBe('p1')
        expect(container.querySelectorAll('[role="alert"]')).toHaveLength(summaryState === 'error' ? 1 : 0)
        await changeParticipant(container, '')
        expect(profileHeading(container)).toBeUndefined()
        expect(container.querySelector('.filter-bar-fields [value="p1"]:checked')).toBeNull()
        expect(mockState.hourlyCalls).toHaveLength(2)
        expect(mockState.summaryCalls.at(-1)?.participantId).toBeUndefined()
    })

    it('manager profile retry refetches only the selected profile when both queries fail', async () => {
        mockState.hourlyProfile = [{ hour: 10, from_zev_kwh: 1.5, from_grid_kwh: 0.5 }]
        const container = await renderProfile('manager')
        await waitForCondition(() => profileHeading(container) !== undefined, 'initial profile')
        mockState.summary = () => Promise.reject(new Error('Summary unavailable'))
        mockState.hourlyProfile = () => Promise.reject(new Error('Profile unavailable'))
        await previousPeriod(container)
        await waitForCondition(() => container.querySelectorAll('[role="alert"]').length === 2, 'summary and profile errors')
        const summaryCallsBeforeRetry = mockState.summaryCalls.length
        const profile = deferred<ProfileData>()
        mockState.hourlyProfile = profile.promise
        const retry = profileNotice(container)!.querySelector<HTMLButtonElement>('button')!
        retry.focus()
        await act(async () => retry.click())
        await waitForCondition(() => container.querySelector('[role="status"][aria-label="pages.dashboard.hourlyProfile.loading"]') !== null, 'selected profile loading feedback')
        const section = container.querySelector('[role="group"][aria-label="pages.dashboard.hourlyProfile.title"]')
        expect(document.activeElement).toBe(section)
        expect(container.querySelector('[role="status"]')?.textContent).toContain('pages.dashboard.hourlyProfile.loading')
        await act(async () => profile.resolve([{ hour: 10, from_zev_kwh: 1.5, from_grid_kwh: 0.5 }]))
        await waitForCondition(() => profileHeading(container) !== undefined, 'retried selected profile')
        expect(document.activeElement).toBe(section)
        expect(profileHeading(container)?.textContent).toContain('Alice')
        expect(profileNotice(container)).toBeUndefined()
        expect(mockState.hourlyCalls.at(-1)?.participantId).toBe('p1')
        expect(mockState.summaryCalls).toHaveLength(summaryCallsBeforeRetry)
        expect(container.querySelector('[role="alert"]')?.textContent).toContain('pages.dashboard.failedAnalytics')
    })

    it.each(['participant', 'manager'] as const)('%s keeps a rejected profile hidden across a transient failure', async relation => {
        const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
        const rows = [{ hour: 10, from_zev_kwh: 1.5, from_grid_kwh: 0.5 }]
        mockState.hourlyProfile = rows
        const container = await renderProfile(relation, client)
        await waitForCondition(() => !!profileHeading(container), 'valid profile')
        const summary = mockState.summary
        const rejectSummary = () => Promise.reject({
            isAxiosError: true, response: { status: 422, data: { code: 'inconsistent_readings', params: { reason: 'negative' } } },
        })
        mockState.summary = rejectSummary
        mockState.hourlyProfile = () => Promise.reject(new Error('Profile unavailable'))
        const refresh = () => act(async () => { await client.refetchQueries({ type: 'active' }) })
        await refresh()
        await waitForCondition(() => !!container.textContent?.includes('apiErrors.negativeReading'), 'rejected summary')
        expect(profileHeading(container)).toBeUndefined()
        mockState.summary = () => Promise.reject(new Error('Summary unavailable'))
        await refresh()
        await waitForCondition(() => !!profileNotice(container), 'profile retry')
        expect(profileHeading(container)).toBeUndefined()
        mockState.summary = summary
        mockState.hourlyProfile = rows
        await refresh()
        await waitForCondition(() => !!profileHeading(container), 'replacement profile')

        mockState.summary = rejectSummary
        await act(async () => { await client.refetchQueries({ queryKey: ['metering', 'dashboard-summary'], type: 'active' }) })
        await waitForCondition(() => !profileHeading(container), 'summary rejects previous result')
        await act(async () => { await client.refetchQueries({ queryKey: ['metering', 'hourly-profile'], type: 'active' }) })
        expect(profileHeading(container)).toBeUndefined()
        mockState.summary = summary
        await act(async () => { await client.refetchQueries({ queryKey: ['metering', 'dashboard-summary'], type: 'active' }) })
        await waitForCondition(() => !!profileHeading(container), 'profile recovered before the summary')
    })

    it.each(['participant', 'manager'] as const)('%s profile stays visible after a failed refresh', async (relation) => {
        const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
        mockState.hourlyProfile = [{ hour: 10, from_zev_kwh: 1.5, from_grid_kwh: 0.5 }]
        const container = await renderProfile(relation, client)
        await waitForCondition(() => profileHeading(container) !== undefined, 'initial profile')
        const summaryCallsBeforeRefresh = mockState.summaryCalls.length
        mockState.hourlyProfile = () => Promise.reject(new Error('Profile unavailable'))
        await act(async () => { await client.invalidateQueries({ queryKey: ['metering', 'hourly-profile'] }) })
        await waitForCondition(() => profileNotice(container, 'refreshFailed') !== undefined, 'profile refresh error')
        expect(profileHeading(container)).toBeDefined()
        expect(vi.mocked(HourlyProfileCard).mock.lastCall?.[0].data).toEqual([
            { hour: 10, from_zev_kwh: 1.5, from_grid_kwh: 0.5, label: '10:00' },
        ])
        expect(profileNotice(container)).toBeUndefined()

        const profile = deferred<ProfileData>()
        mockState.hourlyProfile = profile.promise
        await act(async () => profileNotice(container, 'refreshFailed')!.querySelector<HTMLButtonElement>('button')!.click())
        await waitForCondition(() => profileNotice(container, 'refreshFailed')?.querySelector('button')?.disabled === true, 'busy profile retry')
        expect(profileHeading(container)).toBeDefined()
        expect(profileNotice(container, 'refreshFailed')?.textContent).toContain('common.loading')
        expect(profileNotice(container, 'refreshFailed')?.querySelector('button')?.getAttribute('aria-busy')).toBe('true')
        await act(async () => profile.resolve([{ hour: 11, from_zev_kwh: 2, from_grid_kwh: 1 }]))
        await waitForCondition(() => profileNotice(container, 'refreshFailed') === undefined, 'successful profile retry')
        expect(profileHeading(container)).toBeDefined()
        expect(vi.mocked(HourlyProfileCard).mock.lastCall?.[0].data).toEqual([
            { hour: 11, from_zev_kwh: 2, from_grid_kwh: 1, label: '11:00' },
        ])
        expect(mockState.hourlyCalls).toHaveLength(3)
        expect(mockState.summaryCalls).toHaveLength(summaryCallsBeforeRefresh)
    })

    it.each<{ relation: 'participant' | 'manager'; case: string; profile: ProfileData }>([
        { relation: 'participant', case: 'null', profile: null },
        { relation: 'participant', case: 'empty', profile: [] },
        { relation: 'manager', case: 'null', profile: null },
        { relation: 'manager', case: 'empty', profile: [] },
    ])('$relation hides a successful $case profile', async ({ relation, profile }) => {
        mockState.hourlyProfile = profile
        const container = await renderProfile(relation)
        await waitForCondition(() => container.querySelector('[role="status"][aria-label="pages.dashboard.hourlyProfile.loading"]') === null, 'empty profile response')
        expect(mockState.hourlyCalls).toHaveLength(1)
        expect(profileHeading(container)).toBeUndefined()
        expect(profileNotice(container)).toBeUndefined()
        expect(profileNotice(container, 'refreshFailed')).toBeUndefined()
    })
})


describe('manager dashboard: the manager as a participant', () => {

    const withOwnBlock = (own: unknown, extra: Record<string, unknown> = {}) => ({ ...managerSummary(), own_gross_energy: own, selected_gross_energy: null, ...extra })
    const cards = (container: Element) => container.querySelectorAll('section[aria-labelledby]').length
    // Selecting starts a new query: settle it before looking at the page again.
    const click = async (element: Element) => {
        await act(async () => { element.dispatchEvent(new MouseEvent('click', { bubbles: true })) })
        await flush()
        await flush()
    }

    function asManagerAndParticipant(participantId: string) {
        mockState.relation = 'manager'
        mockState.participantMemberships = [{ id: participantId, valid_from: '2026-01-01', valid_to: null, live: true }]
    }

    it('marks the manager\'s own row in the table and the dropdown', async () => {
        asManagerAndParticipant('p2')
        mockState.summary = managerSummary()
        const container = await renderDashboard()

        const rows = container.querySelectorAll('tbody tr')
        expect(rows[0].textContent).not.toContain('pages.dashboard.youBadge')
        expect(rows[1].textContent).toContain('pages.dashboard.youBadge')
        const options = Array.from(container.querySelectorAll('select option')).map((option) => option.textContent)
        expect(options.some((text) => text?.includes('Bob') && text.includes('pages.dashboard.youBadge'))).toBe(true)
        expect(options.some((text) => text?.includes('Alice') && text.includes('pages.dashboard.youBadge'))).toBe(false)

        mockState.summary = new Promise(() => {})
        await changeParticipant(container, 'p2')
        await flush()
        const selectedOption = participantSelect(container).selectedOptions[0]
        expect(selectedOption.value).toBe('p2')
        expect(selectedOption.textContent).toContain('Bob')
        expect(selectedOption.textContent).toContain('pages.dashboard.youBadge')
        expect(participantSelect(container).textContent).toContain('Alice')
    })

    const note = (container: Element) => container.querySelector('p.muted a[href^="/my-energy"]')
    const noteText = (container: Element) => note(container)?.parentElement?.textContent ?? ''

    it('points a manager to My energy system where their own figures used to be, never showing the card itself', async () => {
        asManagerAndParticipant('p2')
        mockState.summary = ((args: Record<string, unknown>) =>
            withOwnBlock(gross(61), args?.participantId ? { selected_participant_name: 'x', selected_gross_energy: gross(args.participantId === 'p2' ? 61 : 40) } : {})) as unknown
        const container = await renderDashboard()

        // Nobody selected: the own note, with the period but no participant.
        expect(noteText(container)).toContain('myEnergy.balanceNote')
        expect(noteText(container)).not.toContain('balanceNoteParticipant')
        expect(note(container)?.getAttribute('href')).toMatch(/^\/my-energy\?range=period/)
        expect(note(container)?.getAttribute('href')).not.toContain('participant=')
        expect(cards(container)).toBe(0)
        expect(container.textContent).not.toContain('supplementary.gross.titleOwn')

        // Somebody else: the participant's note names them in the link, and no own note.
        await click(container.querySelectorAll('tbody tr')[0]) // Alice
        expect(container.querySelectorAll('a[href^="/my-energy"]')).toHaveLength(1)
        expect(noteText(container)).toContain('myEnergy.balanceNoteParticipant')
        expect(note(container)?.getAttribute('href')).toContain('participant=')

        // Themselves: the own note, once.
        await click(container.querySelectorAll('tbody tr')[1]) // Bob, the manager
        expect(container.querySelectorAll('a[href^="/my-energy"]')).toHaveLength(1)
        expect(noteText(container)).toContain('myEnergy.balanceNote')
        expect(noteText(container)).not.toContain('balanceNoteParticipant')
        expect(note(container)?.getAttribute('href')).not.toContain('participant=')

        // Cleared again: back to the own note.
        await click(container.querySelectorAll('tbody tr')[1])
        expect(noteText(container)).toContain('myEnergy.balanceNote')
    })

    it('shows the note, not the call to action, to a manager with an unconnected net-metered meter, unless they look at someone else', async () => {
        asManagerAndParticipant('p2')
        eligibility.eligible = [{ metering_point: 'mp', meter_id: 'M', zev: 'z1', zev_name: 'Z1', participant: 'p2', source: null }]
        mockState.summary = withOwnBlock(null)
        const container = await renderDashboard()

        expect(container.textContent).not.toContain('supplementary.gross.ctaTitle')
        expect(note(container)).not.toBeNull()

        await click(container.querySelectorAll('tbody tr')[0]) // Alice: nothing to say about her
        expect(note(container)).toBeNull()
        await click(container.querySelectorAll('tbody tr')[1]) // Bob, the manager
        expect(note(container)).not.toBeNull()
    })

    it('shows no note for a manager who has no own energy data and no meter to connect', async () => {
        asManagerAndParticipant('p2')
        mockState.summary = withOwnBlock(null)
        const container = await renderDashboard()

        expect(cards(container)).toBe(0)
        expect(note(container)).toBeNull()
        expect(container.textContent).not.toContain('supplementary.gross.ctaTitle')
    })

    it('does not offer to connect a meter of another community', async () => {
        asManagerAndParticipant('p2')
        eligibility.eligible = [{ metering_point: 'mp', meter_id: 'M', zev: 'z2', zev_name: 'Z2', participant: 'p9', source: null }]
        mockState.summary = withOwnBlock(null)
        const container = await renderDashboard()

        expect(container.textContent).not.toContain('supplementary.gross.ctaTitle')
    })

    it('clicking the selected row again clears the selection, and so does its name button', async () => {
        asManagerAndParticipant('p2')
        mockState.summaryCalls = []
        mockState.summary = managerSummary()
        const container = await renderDashboard()

        await click(container.querySelectorAll('tbody tr')[0])
        expect(container.querySelectorAll('tbody tr')[0].classList.contains('is-selected')).toBe(true)
        expect((container.querySelector('select') as HTMLSelectElement).value).toBe('p1')

        await click(container.querySelectorAll('tbody tr')[0])
        expect(container.querySelectorAll('tbody tr')[0].classList.contains('is-selected')).toBe(false)
        expect((container.querySelector('select') as HTMLSelectElement).value).toBe('')
        expect(mockState.summaryCalls.at(-1)?.participantId).toBeUndefined()

        // Select again and clear through the name button inside the row.
        await click(container.querySelectorAll('tbody tr')[0].querySelector('button.participant-select')!)
        expect(container.querySelectorAll('tbody tr')[0].classList.contains('is-selected')).toBe(true)
        await click(container.querySelectorAll('tbody tr')[0].querySelector('button.participant-select')!)
        expect(container.querySelectorAll('tbody tr')[0].classList.contains('is-selected')).toBe(false)
    })

    it('exposes the selection state of a row to assistive technology', async () => {
        asManagerAndParticipant('p2')
        mockState.summary = managerSummary()
        const container = await renderDashboard()

        const button = () => container.querySelectorAll('tbody tr')[0].querySelector('button.participant-select')!
        expect(button().getAttribute('aria-pressed')).toBe('false')
        await click(button())
        expect(button().getAttribute('aria-pressed')).toBe('true')
    })
})
