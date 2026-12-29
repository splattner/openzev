import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { MantineProvider } from '@mantine/core'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MeteringChartPage, ALL_METERING_POINTS_VALUE } from '../src/pages/MeteringChartPage'
import type { ChartDataPoint, MeteringPointDataQuality } from '../src/types/api'

type Relation = 'admin' | 'manager' | 'viewer' | 'participant'

const state = vi.hoisted(() => ({
    relation: 'manager' as Relation,
    zevId: 'z1',
    meters: [] as Array<{ id: string; zev: string; meter_id: string }>,
    chartCalls: [] as Array<Record<string, unknown>>,
    chartData: [] as ChartDataPoint[],
    chartError: null as unknown,
    meterCalls: [] as Array<string | undefined>,
    assignmentCalls: [] as string[],
    /** Holds the meter list back until released (default: answered at once). */
    meterGate: undefined as Promise<void> | undefined,
    meterListFails: false,
    qualityPoints: [] as MeteringPointDataQuality[],
}))

vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (k: string) => k, i18n: { language: 'en', changeLanguage: vi.fn() } }),
}))

vi.mock('../src/lib/auth', () => ({
    useAuth: () => ({
        user: {
            id: 9, role: state.relation === 'admin' ? 'admin' : 'user', preferred_zev: null,
            memberships: [{ zev: 'z1', zev_name: 'Z1' }, { zev: 'z2', zev_name: 'Z2' }],
        },
    }),
}))

vi.mock('../src/lib/managedZev', () => {
    const value = () => {
        const manages = state.relation !== 'participant'
        const name = state.zevId === 'z1' ? 'Z1' : 'Z2'
        return {
            managedZevs: manages ? [{ id: state.zevId, name }] : [],
            entries: [{ id: state.zevId, name, relation: state.relation }],
            selectedZevId: state.zevId,
            selectedZev: manages ? { id: state.zevId, name, billing_interval: 'monthly', start_date: '2024-01-01' } : null,
            relation: state.relation,
            isSelectable: false,
            isLoading: false,
            isFetching: false,
            isError: false,
            refetch: vi.fn(),
            setSelectedZevId: vi.fn(),
        }
    }
    return { useManagedZev: value, useOptionalManagedZev: value }
})

vi.mock('../src/lib/appSettings', () => ({
    useAppSettings: () => ({ settings: {} }),
    formatShortDate: (d: string) => d,
}))

vi.mock('../src/lib/api/zev', () => ({
    fetchZevs: () => Promise.resolve([{ id: 'z1', name: 'Z1' }, { id: 'z2', name: 'Z2' }]),
    fetchMeteringPoints: async (zevId?: string) => {
        state.meterCalls.push(zevId)
        await state.meterGate
        if (state.meterListFails) throw new Error('meter list unavailable')
        return state.meters.filter((meter) => !zevId || meter.zev === zevId).map((meter) => ({
            ...meter, meter_type: 'consumption', is_active: true, reading_count: 1, assignment_count: 1,
            first_reading_at: null, last_reading_at: null,
        }))
    },
    fetchMeteringPointAssignments: (filter: { metering_point: string }) => {
        state.assignmentCalls.push(filter.metering_point)
        return Promise.resolve([])
    },
}))

vi.mock('../src/lib/api/metering', () => ({
    fetchChartData: (params: Record<string, unknown>) => {
        state.chartCalls.push(params)
        return state.chartError ? Promise.reject(state.chartError) : Promise.resolve(state.chartData)
    },
    fetchMeteringDataQualityStatus: () => Promise.resolve({ date_from: '2026-01-01', date_to: '2026-01-31', metering_points: state.qualityPoints }),
    fetchRawMeteringData: () => Promise.resolve([]),
    fetchRawMeteringDay: () => Promise.resolve([]),
}))

function LocationProbe() {
    const location = useLocation()
    return createElement('output', { 'data-testid': 'location' }, `${location.pathname}${location.search}`)
}

const meter = (id: string, zev = 'z1') => ({ id, zev, meter_id: `CH-${id}` })

const mounted: Array<() => void> = []

/** Releasable gate for the meter list, to observe the states before it answers. */
function holdMeterList() {
    let release!: () => void
    state.meterGate = new Promise<void>((resolve) => { release = resolve })
    return async () => {
        await act(async () => { release() })
    }
}

async function renderChart(path = '/metering/chart', tab: 'chart' | 'quality' = 'chart', { settled = true } = {}) {
    const container = document.createElement('div')
    document.body.appendChild(container)
    const root = createRoot(container)
    // Registered first, so a failing assertion still unmounts the tree.
    mounted.push(() => { act(() => root.unmount()); container.remove() })
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const render = () => root.render(createElement(MemoryRouter, { initialEntries: [path] },
        createElement(MantineProvider, { theme: { components: { Drawer: { defaultProps: { transitionProps: { duration: 0 } } } } } },
            createElement(QueryClientProvider, { client }, createElement(MeteringChartPage, { tab }))),
        createElement(LocationProbe)))
    // Settled once no query is in flight and the page stopped changing:
    // results can start further queries (meter list → chart → raw table).
    const settle = async () => {
        let previous = ''
        await vi.waitFor(async () => {
            await act(async () => { await new Promise((r) => setTimeout(r, 0)) })
            const current = container.innerHTML
            const stable = current === previous && client.isFetching() === 0
            previous = current
            expect(stable).toBe(true)
        })
    }
    await act(async () => { render() })
    if (settled) await settle()
    const select = () => container.querySelector<HTMLSelectElement>('select')!
    return {
        container,
        client,
        select,
        options: () => Array.from(select().options).map((option) => option.value),
        location: () => container.querySelector('[data-testid="location"]')?.textContent ?? '',
        emptyTitle: () => container.querySelector('.empty-state h3')?.textContent ?? null,
        rerender: async (nextTab = tab) => {
            tab = nextTab
            await act(async () => { render() })
            await settle()
        },
        settle,
        /** Flush pending effects and promise callbacks without waiting for quiescence. */
        flush: () => act(async () => { await new Promise((r) => setTimeout(r, 0)) }),
    }
}

afterEach(() => {
    mounted.splice(0).forEach((unmount) => unmount())
    state.meterGate = undefined
    state.meterListFails = false
    state.relation = 'manager'
    state.zevId = 'z1'
    state.meters = []
    state.chartCalls = []
    state.chartData = []
    state.chartError = null
    state.meterCalls = []
    state.assignmentCalls = []
    state.qualityPoints = []
})

it('keeps the raw day table mounted when a failed chart retry follows a 422', async () => {
    state.meters = [meter('mp1')]
    state.chartError = { isAxiosError: true, response: { status: 422, data: { code: 'insufficient_resolution' } } }
    const { client, container, settle } = await renderChart('/metering/chart?metering_point=mp1')
    expect(container.textContent).toContain('apiErrors.insufficientResolution')
    const raw = container.querySelector('.raw-metering')
    expect(raw).toBeTruthy()
    state.chartError = new Error('Chart offline')
    await act(async () => { await client.refetchQueries({ type: 'active' }) })
    await settle()
    expect(container.querySelector('.raw-metering')).toBe(raw)
    expect(container.querySelector('[role="alert"] button')).toBeTruthy()
})

describe('metering gap selection', () => {
    const point: MeteringPointDataQuality = {
        id: 'mp1', meter_id: 'CH-mp1', participant_name: 'Period holder',
        severity: 'yellow', data_completeness: 96, days_with_data: 31, partial_days: 1, total_days: 31,
        gaps: [{ kind: 'partial', start_date: '2026-10-02', end_date: '2026-10-02', duration_days: 1 }],
        unassigned_days: 0, unassigned_readings: 0, assignment_overlap: false, has_period_assignment: true,
    }
    const drawer = () => document.querySelector('[role="dialog"]')

    it.each(['manager', 'viewer'] as const)('shows assignment remedies appropriate for a %s and omits ineffective filters', async relation => {
        state.relation = relation
        state.meters = [meter('mp1'), meter('mp2')]
        state.qualityPoints = [
            { ...point, meter_id: 'CH +1', assignment_overlap: true },
            { ...point, id: 'mp2', meter_id: 'CH +2', unassigned_readings: 2, unassigned_days: 1 },
        ]
        const { container } = await renderChart('/metering/quality', 'quality')
        expect(container.querySelector('.stat-card--interactive')).toBeNull()
        const links = Array.from(container.querySelectorAll<HTMLAnchorElement>('.metering-dq-warning a'))
        expect(links).toHaveLength(relation === 'manager' ? 2 : 0)
        for (const [index, link] of links.entries()) {
            expect(link.getAttribute('href')).toBe(`/metering/points?search=CH%20%2B${index + 1}`)
            expect(link.getAttribute('aria-label')).toContain(`CH +${index + 1}`)
        }
        expect(container.textContent).toContain(relation === 'manager'
            ? 'meteringDataQuality.assignmentOverlapWarning' : 'meteringDataQuality.assignmentOverlapViewer')
    })

    it('clears a bookmarked severity when the response contains no points', async () => {
        state.meters = [meter('mp1')]
        const view = await renderChart('/metering/quality?quality_severity=red', 'quality')
        const clear = view.container.querySelector<HTMLButtonElement>('.empty-state button')!
        expect(clear.textContent).toContain('common.clearFilter')
        act(() => clear.click())
        expect(view.location()).not.toContain('quality_severity')
    })

    it('sorts status worst severity first on the first click', async () => {
        state.meters = [meter('green'), meter('red'), meter('yellow')]
        state.qualityPoints = (['green', 'red', 'yellow'] as const).map(severity => ({
            ...point, id: severity, meter_id: `CH-${severity}`, severity,
        }))
        const view = await renderChart('/metering/quality', 'quality')
        const button = Array.from(view.container.querySelectorAll<HTMLButtonElement>('th button'))
            .find(button => button.textContent?.startsWith('meteringDataQuality.status'))!
        await act(async () => button.click())
        expect(Array.from(view.container.querySelectorAll('tbody tr'), row => row.children[0].textContent))
            .toEqual(['CH-red', 'CH-yellow', 'CH-green'])
    })

    it('sorts data gaps by total duration, including points without gaps', async () => {
        state.meters = [meter('long'), meter('short'), meter('complete')]
        const missing = (duration_days: number) => ({
            kind: 'missing' as const, start_date: '2026-10-03', end_date: '2026-10-0' + (2 + duration_days), duration_days,
        })
        state.qualityPoints = [
            { ...point, id: 'short', meter_id: 'CH-short', days_with_data: 30, gaps: [...point.gaps, missing(1)] },
            { ...point, id: 'complete', meter_id: 'CH-complete', severity: 'green', partial_days: 0, gaps: [] },
            { ...point, id: 'long', meter_id: 'CH-long', severity: 'red', days_with_data: 28, partial_days: 0, gaps: [missing(3)] },
        ]
        const view = await renderChart('/metering/quality', 'quality')
        const button = Array.from(view.container.querySelectorAll<HTMLButtonElement>('th button'))
            .find(button => button.textContent?.startsWith('meteringDataQuality.gaps'))!
        const header = button.closest('th')!
        const meters = () => Array.from(view.container.querySelectorAll('tbody tr')).map(row => row.children[0].textContent)
        await act(async () => button.click())
        expect(meters()).toEqual(['CH-long', 'CH-short', 'CH-complete'])
        button.focus()
        const partial = Array.from(view.container.querySelectorAll<HTMLButtonElement>('button[aria-pressed]'))
            .find(button => button.textContent?.includes('meteringDataQuality.severityYellow'))!
        await act(async () => partial.click())
        await view.settle()
        expect(meters()).toEqual(['CH-short'])
        expect(view.container.querySelector('th button, th[aria-sort]')).toBeNull()
        expect(document.activeElement).toBe(header)
        await act(async () => partial.click())
        await view.settle()
        expect(meters()).toEqual(['CH-long', 'CH-short', 'CH-complete'])
        await act(async () => header.querySelector('button')!.click())
        expect(meters()).toEqual(['CH-complete', 'CH-short', 'CH-long'])
    })

    async function openGaps() {
        state.meters = [meter('mp1'), meter('mp2'), meter('mp3', 'z2')]
        state.qualityPoints = [point, { ...point, id: 'mp2', meter_id: 'CH-mp2', severity: 'green', gaps: [] }]
        const view = await renderChart('/metering/quality?period_start=2026-10-01&period_end=2026-10-31', 'quality')
        await act(async () => { view.container.querySelector<HTMLButtonElement>('tbody button[aria-haspopup="dialog"]')!.click() })
        expect(drawer()?.textContent).toContain('CH-mp1')
        return view
    }

    it('identifies partial days on the row and in the date range', async () => {
        const { container } = await openGaps()
        expect(container.textContent).toContain('meteringDataQuality.severityYellowHint')
        expect(container.querySelector('tbody')?.textContent).toContain('meteringDataQuality.partialDays')
        expect(drawer()?.textContent).toContain('meteringDataQuality.partialDays')
        expect(drawer()?.textContent).not.toContain('meteringDataQuality.missingDays')
    })

    it.each(['removed point', 'filled gaps'])('stays closed after a refetch restores a %s', async (change) => {
        const view = await openGaps()
        state.qualityPoints = change === 'removed point' ? [] : [{ ...point, gaps: [] }]
        await act(async () => { await view.client.invalidateQueries({ queryKey: ['metering', 'quality-status'] }) })
        await view.settle()
        expect(drawer()).toBeNull()
        state.qualityPoints = [point]
        await act(async () => { await view.client.invalidateQueries({ queryKey: ['metering', 'quality-status'] }) })
        await view.settle()
        expect(view.container.querySelector('tbody button[aria-haspopup="dialog"]')).not.toBeNull()
        expect(drawer()).toBeNull()
    })

    it('localizes an absent assignment without renaming a real holder', async () => {
        state.meters = [meter('mp1'), meter('mp2')]
        state.qualityPoints = [
            { ...point, participant_name: 'Unassigned' },
            { ...point, id: 'mp2', participant_name: 'Unassigned', has_period_assignment: false },
        ]
        const { container } = await renderChart('/metering/quality', 'quality')
        expect(container.querySelector('tbody')?.textContent).toContain('Unassigned')
        expect(container.querySelector('tbody')?.textContent).toContain('meteringDataQuality.noAssignment')
    })

    it('uses updated quality data while the selected point still has gaps', async () => {
        const view = await openGaps()
        state.qualityPoints = [{ ...point, participant_name: 'Updated holder' }]
        await act(async () => { await view.client.invalidateQueries({ queryKey: ['metering', 'quality-status'] }) })
        await view.settle()
        expect(drawer()?.textContent).toContain('Updated holder')
        expect(drawer()?.textContent).not.toContain('Period holder')
    })

    it.each(['tab', 'community', 'period', 'meter', 'severity'])('stays closed when the %s context changes and returns', async (context) => {
        const view = await openGaps()
        const change = async (restore: boolean) => {
            if (context === 'tab') return view.rerender(restore ? 'quality' : 'chart')
            if (context === 'community') {
                state.zevId = restore ? 'z1' : 'z2'
                return view.rerender()
            }
            await act(async () => {
                if (context === 'period') {
                    const label = restore ? 'pages.invoices.nextPeriod' : 'pages.invoices.prevPeriod'
                    view.container.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)!.click()
                } else if (context === 'meter') {
                    view.select().value = restore ? '' : 'mp2'
                    view.select().dispatchEvent(new Event('change', { bubbles: true }))
                } else {
                    Array.from(view.container.querySelectorAll<HTMLButtonElement>('button[aria-pressed]'))
                        .find(button => button.textContent?.includes('meteringDataQuality.severityYellow'))!.click()
                }
            })
            await view.settle()
        }
        await change(false)
        expect(drawer()).toBeNull()
        await change(true)
        expect(drawer()).toBeNull()
    })
})

describe('metering chart default selection', () => {
    it('zooms locally, keeps the period totals and resets on a meter change', async () => {
        state.meters = [meter('mp1')]
        state.chartData = Array.from({ length: 8 }, (_, i) => ({
            bucket: `2026-01-0${i + 1}`, in_kwh: i + 1, out_kwh: 0,
        }))
        const view = await renderChart('/metering/chart?period_start=2026-01-01&period_end=2026-01-08')
        const summary = view.container.querySelector('.stat-grid')!.textContent
        const calls = state.chartCalls.length
        const range = () => view.container.querySelector('.metering-zoom-range')!.textContent
        const click = async (action: string) => {
            const button = view.container.querySelector<HTMLButtonElement>(`[aria-label="pages.meteringData.zoom.${action}"]`)!
            await act(async () => button.click())
        }
        await click('in')
        expect(range()).toBe('2026-01-03 – 2026-01-06')
        await click('next')
        expect(range()).toBe('2026-01-05 – 2026-01-08')
        expect(view.container.querySelector('.stat-grid')!.textContent).toBe(summary)
        expect(state.chartCalls).toHaveLength(calls)
        expect(view.location()).toBe('/metering/chart?period_start=2026-01-01&period_end=2026-01-08')
        await act(async () => {
            view.select().value = 'mp1'
            view.select().dispatchEvent(new Event('change', { bubbles: true }))
        })
        await view.settle()
        expect(range()).toBe('pages.meteringData.zoom.hint')
    })

    it('defaults to daily and requests hourly data for a full year', async () => {
        state.meters = [meter('mp1')]
        const view = await renderChart('/metering/chart?period_start=2026-01-01&period_end=2026-12-31')
        const hourly = view.container.querySelector<HTMLOptionElement>('option[value="hour"]')!
        const resolution = hourly.closest('select')!
        expect(resolution.value).toBe('day')
        expect(hourly.disabled).toBe(false)
        await act(async () => {
            resolution.value = 'hour'
            resolution.dispatchEvent(new Event('change', { bubbles: true }))
        })
        await view.settle()
        expect(state.chartCalls.at(-1)).toMatchObject({
            zevId: 'z1', dateFrom: '2026-01-01', dateTo: '2026-12-31', bucket: 'hour',
        })
        expect(view.container.textContent).toContain('pages.meteringData.stats.hoursShown')
    })

    it.each<Relation>(['admin', 'manager', 'viewer'])('opens the whole-community total for a %s without touching the URL', async (relation) => {
        state.relation = relation
        state.meters = [meter('mp1'), meter('mp2')]
        const view = await renderChart()
        expect(state.chartCalls.length).toBeGreaterThan(0)
        expect(state.chartCalls.every((call) => call.zevId === 'z1' && !call.meteringPoint)).toBe(true)
        expect(view.select().value).toBe(ALL_METERING_POINTS_VALUE)
        // The total is always a choice: no empty placeholder.
        expect(view.options()).toEqual([ALL_METERING_POINTS_VALUE, 'mp1', 'mp2'])
        expect(view.location()).toBe('/metering/chart')
        const hint = view.container.querySelector('.filter-bar-note')!
        expect(hint.textContent).toContain('pages.meteringData.rawTable.unavailableForZevTotal')
        expect(view.select().getAttribute('aria-describedby')).toBe(hint.id)
    })

    it('opens a participant\'s only meter, with its raw readings', async () => {
        state.relation = 'participant'
        state.meters = [meter('mp1'), meter('other', 'z2')]
        const view = await renderChart()
        expect(state.meterCalls).toContain('z1')
        expect(state.chartCalls.length).toBeGreaterThan(0)
        expect(state.chartCalls.every((call) => call.meteringPoint === 'mp1')).toBe(true)
        expect(view.container.querySelector('.filter-bar-value dt')?.textContent).toBe('pages.meteringPoints.columns.meter')
        expect(view.container.querySelector('.filter-bar-value dd')?.textContent).toContain('CH-mp1')
        expect(view.container.querySelector('.filter-bar option[value="mp1"]')).toBeNull()
        expect(view.location()).toBe('/metering/chart')
        expect(view.container.textContent).not.toContain('pages.meteringData.rawTable.unavailableForZevTotal')
        // Assignments are management data: a participant never requests them (403).
        expect(state.assignmentCalls).toEqual([])
    })

    it('lets a participant with several meters choose one', async () => {
        state.relation = 'participant'
        state.meters = [meter('mp1'), meter('mp2')]
        const view = await renderChart()
        expect(state.chartCalls).toEqual([])
        expect(view.options()).toEqual(['', 'mp1', 'mp2'])
        expect(view.emptyTitle()).toBe('pages.meteringData.noPointSelectedTitle')
    })

    it('explains when a participant has no meters in the community', async () => {
        state.relation = 'participant'
        const view = await renderChart()
        expect(state.chartCalls).toEqual([])
        expect(view.emptyTitle()).toBe('pages.meteringData.noOwnMetersTitle')
        expect(view.container.querySelector('.empty-state a')).toBeNull()
    })

    it('points a management reader of an empty community to the metering points', async () => {
        state.relation = 'viewer'
        const view = await renderChart()
        expect(view.emptyTitle()).toBe('pages.meteringData.noMetersTitle')
        expect(view.container.querySelector('.empty-state a')?.getAttribute('href')).toBe('/metering/points')
        expect(view.container.querySelector('.recharts-wrapper, .stat-grid')).toBeNull()
    })

    it('keeps an explicit meter over the default', async () => {
        state.meters = [meter('mp1'), meter('mp2')]
        const view = await renderChart('/metering/chart?metering_point=mp2')
        expect(state.assignmentCalls).toContain('mp2')
        expect(state.chartCalls.length).toBeGreaterThan(0)
        expect(state.chartCalls.every((call) => call.meteringPoint === 'mp2')).toBe(true)
        expect(view.select().value).toBe('mp2')
    })

    it('leaves the Data Quality tab on all meters', async () => {
        state.meters = [meter('mp1'), meter('mp2')]
        const view = await renderChart('/metering/quality', 'quality')
        expect(view.select().value).toBe('')
        expect(state.chartCalls).toEqual([])
    })

    it('recomputes the default when the relation changes with the community', async () => {
        state.meters = [meter('mp1'), meter('mp9', 'z2')]
        const view = await renderChart()
        expect(state.chartCalls.at(-1)).toMatchObject({ zevId: 'z1' })
        state.chartCalls = []
        state.relation = 'participant'
        state.zevId = 'z2'
        await view.rerender()
        expect(state.chartCalls.length).toBeGreaterThan(0)
        expect(state.chartCalls.every((call) => call.meteringPoint === 'mp9' && !call.zevId)).toBe(true)
        expect(view.location()).toBe('/metering/chart')
        // Two memberships, participant view: the header still names the selected community.
        expect(view.container.querySelector('.eyebrow')?.textContent).toBe('Z2')
    })
    describe('loading order', () => {
        it('requests the total at once but shows it only after a nonempty meter list', async () => {
            state.meters = [meter('mp1')]
            const release = holdMeterList()
            const view = await renderChart('/metering/chart', 'chart', { settled: false })
            await vi.waitFor(async () => {
                await view.flush()
                expect(state.chartCalls).toContainEqual(expect.objectContaining({ zevId: 'z1' }))
            })
            expect(view.container.querySelector('.skeleton-block')).not.toBeNull()
            expect(view.container.querySelector('.stat-grid')).toBeNull()
            await release()
            await view.settle()
            expect(view.container.querySelector('.stat-grid')).not.toBeNull()
        })

        it('never shows a chart for a community whose meter list comes back empty', async () => {
            const release = holdMeterList()
            const view = await renderChart('/metering/chart', 'chart', { settled: false })
            await vi.waitFor(async () => {
                await view.flush()
                expect(state.chartCalls.length).toBeGreaterThan(0)
            })
            expect(view.container.querySelector('.stat-grid')).toBeNull()
            await release()
            await view.settle()
            expect(view.emptyTitle()).toBe('pages.meteringData.noMetersTitle')
            expect(view.container.querySelector('.stat-grid')).toBeNull()
        })

        it('waits for a participant\'s meter list without a chart request or a premature prompt', async () => {
            state.relation = 'participant'
            state.meters = [meter('mp1'), meter('mp2')]
            const release = holdMeterList()
            const view = await renderChart('/metering/chart', 'chart', { settled: false })
            await vi.waitFor(async () => {
                await view.flush()
                expect(state.meterCalls).toContain('z1')
            })
            expect(state.chartCalls).toEqual([])
            expect(view.emptyTitle()).toBeNull()
            await release()
            await view.settle()
            expect(state.chartCalls).toEqual([])
            expect(view.emptyTitle()).toBe('pages.meteringData.noPointSelectedTitle')
        })

        it('shows the total with a retry when the meter list fails', async () => {
            state.meterListFails = true
            const view = await renderChart()
            expect(view.container.querySelector('.stat-grid')).not.toBeNull()
            const notice = view.container.querySelector('.error-banner')
            expect(notice).not.toBeNull()
            expect(Array.from(notice!.querySelectorAll('button')).map((button) => button.textContent)).toContain('common.retry')
        })
    })
})
