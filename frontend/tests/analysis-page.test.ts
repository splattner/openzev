import MockAdapter from 'axios-mock-adapter'
import { act, createElement } from 'react'
import { useLocation } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api } from '../src/lib/api/client'
import { signedEnergy } from '../src/features/analysis/ChangeSummary'
import { AnalysisPanel } from '../src/features/analysis/AnalysisPanel'
import { analysisPeriod } from '../src/features/analysis/periods'
import { readBillingPeriodParams } from '../src/lib/useBillingPeriodParams'
import { renderWithDataRouter } from './helpers/render'
import { waitForCondition } from './helpers/waitForCondition'

const state = vi.hoisted(() => ({ zev: 'a', relation: 'manager', disabled: false }))
vi.mock('../src/lib/auth', () => ({
    useAuth: () => ({
        user: {
            id: 11, role: 'user',
            memberships: [
                { zev: 'a', access: state.relation === 'manager' ? 'manager' : null, participants: [{ id: 'alice', live: true }] },
                { zev: 'b', access: null, zev_disabled: state.disabled, participants: [{ id: 'bob', live: true }, { id: 'ended', live: false }] },
            ],
        },
    }),
}))
vi.mock('../src/lib/managedZev', () => ({
    useManagedZev: () => ({
        selectedZevId: state.zev,
        selectedZev: state.relation === 'manager' ? { id: state.zev, name: 'Community A' } : null,
        entries: [{ id: 'b', name: 'Community B' }],
    }),
    useOptionalManagedZev: () => ({ relation: state.relation }),
}))
vi.mock('../src/lib/appSettings', async importOriginal => ({
    ...await importOriginal<typeof import('../src/lib/appSettings')>(),
    useAppSettings: () => ({ settings: { date_format_short: 'yyyy-MM-dd' } }),
}))
vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (key: string, options?: Record<string, string>) => {
        if (key === 'pages.analysis.coverage') return `${options?.hours}/${options?.expected}`
        return key === 'pages.analysis.gridDelta' ? options?.amount : options?.value ?? key
    } }),
}))
vi.mock('recharts', async importOriginal => ({
    ...await importOriginal<typeof import('recharts')>(),
    ResponsiveContainer: () => null, // No layout in jsdom. Read the same values in the accessible table.
}))

const cleanups: Array<() => void> = []
let mock: MockAdapter
const url = '/analysis?period_start=2026-06-08&period_end=2026-06-08'
const endpoint = '/analytics/series/'

beforeEach(() => {
    Object.assign(state, { zev: 'a', relation: 'manager', disabled: false })
    mock = new MockAdapter(api)
})
afterEach(() => {
    cleanups.splice(0).forEach(cleanup => cleanup())
    mock.restore()
})

function row(from: string, kwh: number, participant_id: string | null = null) {
    return {
        direction: 'in', bucket_start: from + 'T12:00:00+02:00', participant_id,
        total_kwh: kwh, local_kwh: kwh, grid_kwh: 0, hourly_load_coverage: 'complete',
    }
}

// Deliberately return wider visibility than a personal view can use.
function series() {
    mock.onGet(endpoint).reply(({ params: { from, zev, group_by } }) => [200, {
        meta: { zev, group_by, scope: 'zev' },
        results: group_by === 'zev' ? [row(from, 42)] : [
            row(from, 3, 'alice'), row(from, 5, 'bob'), row(from, 7, 'ended'), row(from, 11),
        ],
    }])
}

function Page() {
    const params = new URLSearchParams(useLocation().search)
    const period = readBillingPeriodParams(params)!
    params.set('compare', 'previous')
    const { compare, calendar } = analysisPeriod(period, '2027-01-01', 'monthly', params)
    return createElement(AnalysisPanel, {
        period, compare, calendar, onPrevious: vi.fn(), onReset: vi.fn(), participantId: params.get('participant') ?? undefined,
    })
}

const render = (path = url) => renderWithDataRouter(createElement(Page), cleanups, [path])

const november = '/analysis?period_start=2026-11-01&period_end=2026-11-30'

it('compares independent recorded totals including the last earlier day without manufacturing pairs', async () => {
    mock.onGet(endpoint).reply(({ params: { from } }) => {
        const latest = from === '2026-11-01'
        const date = latest ? from : '2026-10-31'
        const results = Array.from({ length: 24 }, (_, hour) => ({
            ...row(date, latest ? 2 : 3), bucket_start: date + 'T' + String(hour).padStart(2, '0') + ':00:00+01:00',
            ...hour === 0 && { grid_kwh: latest ? 1.15 : 1, local_kwh: latest ? 0.85 : 2 },
        }))
        return [200, { meta: { zev: 'a', group_by: 'zev', scope: 'zev' }, results }]
    })
    const { container } = await render(november)
    await waitForCondition(() => !!container.querySelector('.analysis-periods'), 'adjacent totals')
    expect(mock.history.get.map(r => [r.params.from, r.params.to])).toEqual([
        ['2026-11-01', '2026-11-30'], ['2026-10-01', '2026-10-31'],
    ])
    const stats = [...container.querySelectorAll('.analysis-periods .analysis-stats')]
    expect(container.querySelector('.analysis-periods h2')?.textContent).toBe('+0.2')
    expect(container.textContent).toContain('pages.analysis.partialTotals')
    expect(stats.map(list => list.textContent)).toEqual([expect.stringContaining('48 kWh'), expect.stringContaining('72 kWh')])
    expect(container.querySelectorAll('a[href*="quality"]')).toHaveLength(2)
    expect(container.querySelector('[role="grid"]')).toBeTruthy()
    expect(container.querySelector('input[value="difference"]')).toBeNull()
    expect(container.textContent).not.toContain('pages.analysis.sources')
    expect(container.textContent).not.toContain('pages.analysis.noMatch')
    expect(container.querySelector('.analysis-ranking')).toBeNull()
})

it.each(['2026-10-01', '2026-11-01'])('keeps both quality links with no data in the month starting %s', async missing => {
    mock.onGet(endpoint).reply(({ params: { from } }) => [200, {
        meta: { zev: 'a', group_by: 'zev', scope: 'zev' },
        results: from === missing ? [] : Array.from({ length: 24 }, (_, day) => ({
            ...row(from.slice(0, 8) + String(day + 1).padStart(2, '0'), 24), hourly_load_coverage: 'daily',
        })),
    }])
    const { container } = await render(november)
    await waitForCondition(() => !!container.querySelector('.analysis-periods'), 'missing earlier period')
    const summary = container.querySelector('.analysis-periods')!
    const emptyEarlier = missing === '2026-10-01'
    expect(container.textContent).toContain('pages.analysis.dailyLoadCoverage')
    expect(summary.textContent).toContain(emptyEarlier ? '24/720' : '0/720')
    expect(summary.textContent).toContain(emptyEarlier ? '0/745' : '24/745')
    expect(summary.querySelector('.analysis-stats')).toBeNull()
    expect([...summary.querySelectorAll('a')].map(a => a.getAttribute('href'))).toEqual([
        '/metering/quality?period_start=2026-11-01&period_end=2026-11-30',
        '/metering/quality?period_start=2026-10-01&period_end=2026-10-31',
    ])
    if (emptyEarlier) {
        expect(summary.textContent).toContain('pages.analysis.noComparison')
        expect(container.querySelector('.analysis-duration')?.textContent).toContain('pages.analysis.loadUnavailable')
    } else {
        expect(container.querySelector('.empty-state button')).toBeTruthy()
    }
    expect(container.querySelector('.analysis-duration summary')).toBeNull()
})

it('keeps sparse calendar coverage and only the selected participant’s loads, including both autumn hours', async () => {
    state.relation = 'participant'
    mock.onGet(endpoint).reply(({ params: { from } }) => [200, {
        meta: { zev: 'a', group_by: 'participant', scope: 'zev' },
        results: [
            row(from, 99, 'bob'), row(from, 88),
            { ...row(from, 3, 'alice'), bucket_start: '2026-10-25T02:00:00+02:00' },
            { ...row(from, 4, 'alice'), bucket_start: '2026-10-25T02:00:00+01:00' },
            ...from === '2026-09-01' ? [row(from, 2, 'alice')] : [],
        ],
    }])
    const { container } = await render('/analysis?period_start=2026-10-01&period_end=2026-10-31&analysis_period=month')
    await waitForCondition(() => !!container.querySelector('.analysis-periods'), 'sparse months')
    expect(container.querySelector('.analysis-periods')?.textContent).toContain('pages.analysis.noPattern')
    expect(container.querySelector('.analysis-stats')).toBeNull()
    expect(container.querySelector('a[href*="quality"]')).toBeNull()
    act(() => container.querySelector<HTMLElement>('.analysis-duration summary')!.click())
    await waitForCondition(() => !!container.querySelector('.analysis-duration table'), 'ranked loads')
    expect([...container.querySelectorAll('.analysis-duration tbody tr')].map(tr =>
        [...tr.children].map(cell => cell.textContent))).toEqual([
        ['1', '2026-10-25 02:00 (2)', '4'], ['2', '2026-10-25 02:00', '3'],
    ])
    expect(mock.history.get).toHaveLength(2)
    expect(mock.history.get.every(r => r.params.direction === 'in' && r.params.participant === 'alice')).toBe(true)
})

it('retains the selected chart on a transient comparison failure but hides it after an access refusal', async () => {
    let error = 503
    mock.onGet(endpoint).reply(({ params: { from } }) => from === '2026-10-01' ? [error, {}]
        : [200, { meta: { zev: 'a', group_by: 'zev', scope: 'zev' }, results: [row(from, 0)] }])
    const { container } = await render(november)
    await waitForCondition(() => !!container.querySelector('.analysis-duration') && !!container.querySelector('[role="alert"] button'), 'retry and chart')
    act(() => container.querySelector<HTMLElement>('.analysis-duration summary')!.click())
    await waitForCondition(() => !!container.querySelector('.analysis-duration table'), 'single zero load')
    expect(container.querySelector('.analysis-duration tbody td:last-child')?.textContent).toBe('0')
    expect(container.querySelector('.analysis-periods')).toBeNull()
    expect(container.querySelector('[role="grid"]')).toBeTruthy()
    error = 403
    act(() => container.querySelector<HTMLButtonElement>('[role="alert"] button')!.click())
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.denied'), 'access refused')
    expect(container.querySelector('.analysis-duration')).toBeNull()
    expect(container.querySelector('[role="grid"]')).toBeNull()
})

it('switches a mixed account between community and personal data without reusing totals or foreign rows', async () => {
    series()
    const { container, router } = await render()
    const peak = () => container.querySelector('.analysis-key')?.textContent
    await waitForCondition(() => !!peak()?.includes('42 kWh'), 'community data')
    expect(mock.history.get.map(r => r.params)).toEqual(['2026-06-08', '2026-06-07'].map(from => ({
        from, to: from, zev: 'a', group_by: 'zev', direction: undefined, granularity: 'hour',
    })))

    state.relation = 'participant'
    await act(async () => { await router.navigate(url + '&view=personal') })
    expect(peak() ?? '').not.toContain('42 kWh')
    await waitForCondition(() => !!peak()?.includes('3 kWh'), 'own energy after losing the grant')
    expect(mock.history.get.at(-1)?.params).toMatchObject({ zev: 'a', group_by: 'participant', participant: 'alice' })

    state.zev = 'b'
    await act(async () => { await router.navigate(url + '&view=other') })
    await waitForCondition(() => !!peak()?.includes('5 kWh'), 'only the live record in B')
    expect(mock.history.get.slice(-2).every(({ params }) => params.zev === 'b' && params.participant === 'bob')).toBe(true)
    expect(container.textContent).not.toContain('42 kWh')
})

it('does not request a disabled personal community or a range above the inclusive hourly limit', async () => {
    Object.assign(state, { zev: 'b', relation: 'participant', disabled: true })
    const { container, router } = await render()
    expect(container.textContent).toContain('pages.analysis.denied')
    state.disabled = false
    await act(async () => { await router.navigate('/analysis?period_start=2026-01-01&period_end=2026-04-11') })
    expect(container.textContent).toContain('pages.analysis.limit')
    expect(mock.history.get).toHaveLength(0)

    mock.onGet(endpoint).reply(200, { meta: { zev: 'b', group_by: 'participant', scope: 'participant' }, results: [] })
    await act(async () => { await router.navigate('/analysis?period_start=2026-01-01&period_end=2026-04-10') })
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.empty'), 'empty 100-day range')
    expect(mock.history.get).toHaveLength(2)
    expect(container.querySelector('[role="grid"]')).toBeNull()
})

it('has a single keyboard stop, labelled empty cells and a numeric comparison alternative', async () => {
    series()
    const { container } = await render()
    await waitForCondition(() => !!container.querySelector('.analysis-summary'), 'comparison')
    const stops = container.querySelectorAll<HTMLButtonElement>('[role="grid"] button[tabindex="0"]')
    expect(stops).toHaveLength(1)
    expect(stops[0].getAttribute('aria-label')).toContain('42 kWh')
    act(() => {
        stops[0].focus()
        stops[0].dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }))
    })
    expect(document.activeElement?.getAttribute('aria-label')).toContain('pages.analysis.missing')
    expect(document.activeElement?.getAttribute('tabindex')).toBe('0')
    act(() => stops[0].click())
    await waitForCondition(() => !!container.querySelector('details[open] table'), 'chosen hour')
    expect(container.querySelector('tbody th')?.textContent).toContain('2026-06-08')
    expect(document.activeElement?.tagName).toBe('SUMMARY')
    act(() => { document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true })) })
    expect(document.activeElement).toBe(stops[0])
    act(() => container.querySelector<HTMLElement>('.analysis-explore summary')!.click())
    await waitForCondition(() => !!container.querySelector('.analysis-explore details details'), 'profile')
    act(() => container.querySelector<HTMLElement>('.analysis-explore details details summary')!.click())
    await waitForCondition(() => !!container.querySelector('.analysis-explore table'), 'hourly values')
    const rows = container.querySelectorAll('.analysis-explore tbody tr')
    expect(rows).toHaveLength(24)
    expect([...rows[12].querySelectorAll('td')].map(td => td.textContent)).toEqual(['42', '0', '42', '0'])
})

it('keeps the heatmap on comparison failure, retries just that range and handles an empty response', async () => {
    let unavailable = true
    mock.onGet(endpoint).reply(({ params: { from } }) => {
        const selected = from === '2026-06-08'
        if (!selected && unavailable) return [503, {}]
        return [200, { meta: { zev: 'a', group_by: 'zev', scope: 'zev' }, results: selected ? [row(from, 1)] : [] }]
    })
    const { container } = await render()
    await waitForCondition(() => !!container.querySelector('[role="alert"] button'), 'retry')
    expect(container.querySelector('[role="grid"]')).toBeTruthy()
    unavailable = false
    act(() => container.querySelector<HTMLButtonElement>('[role="alert"] button')!.click())
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.noComparison'), 'empty comparison')
    expect(mock.history.get.map(r => r.params.from)).toEqual(['2026-06-08', '2026-06-07', '2026-06-07'])
})

it('withdraws stale hourly advice after daily readings arrive and keeps the daily trend accessible', async () => {
    state.relation = 'participant'
    series()
    const { container, client } = await render()
    await waitForCondition(() => !!container.querySelector('[role="grid"]'), 'hourly data')
    mock.onGet(endpoint).reply(({ params: { granularity, from } }) => granularity === 'hour'
        ? [422, { code: 'insufficient_resolution', detail: 'Too coarse' }]
        : [200, { meta: { zev: 'a', group_by: 'participant', scope: 'participant' }, results: [row(from, 3, 'alice')] }])
    await act(async () => { await client.refetchQueries() })
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.dailyReadings'), 'daily readings')
    expect(container.querySelector('[role="grid"]')).toBeNull()
    expect(container.textContent).not.toContain('pages.analysis.personalProfile')
    act(() => container.querySelector<HTMLElement>('.analysis-explore summary')!.click())
    await waitForCondition(() => !!container.querySelector('.analysis-month'), 'daily trend')
    const openTrend = container.querySelector('.analysis-month')
    mock.onGet(endpoint).reply(500)
    await act(async () => { await client.refetchQueries({ queryKey: ['metering', 'analysis', 'a', { granularity: 'hour' }] }) })
    await waitForCondition(() => !!container.textContent?.includes('pages.dashboard.failedAnalytics'), 'failed refresh')
    expect(container.querySelector('.analysis-month')).toBe(openTrend)
    expect(container.querySelector('[role="alert"] button')).toBeTruthy()
    expect(container.querySelector('[role="grid"]')).toBeNull()
    expect(container.textContent).not.toContain('pages.analysis.personalProfile')
    series()
    await act(async () => { await client.refetchQueries() })
    await waitForCondition(() => !!container.querySelector('[role="grid"]'), 'valid readings again')
})

it('explains the scan cap without retrying and drops cached data when access expires', async () => {
    mock.onGet(endpoint).reply(400, { code: 'range_too_large' })
    const { container, client } = await render()
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.tooLarge'), 'scan cap')
    expect(container.querySelector('[role="alert"] button')).toBeNull()
    series()
    await act(async () => { await client.refetchQueries() })
    await waitForCondition(() => !!container.querySelector('[role="grid"]'), 'refreshed heatmap')
    mock.onGet(endpoint).reply(403)
    await act(async () => { await client.refetchQueries() })
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.denied'), 'permission refusal')
    expect(container.querySelector('[role="grid"]')).toBeNull()
})

it('rejects even an allowed community aggregate after the manager grant expires', async () => {
    mock.onGet(endpoint).reply(200, {
        meta: { zev: 'a', group_by: 'zev', scope: 'participant' },
        results: [row('2026-06-08', 42)],
    })
    const { container } = await render()
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.denied'), 'changed scope')
    expect(container.querySelector('[role="grid"]')).toBeNull()
})

it('compares one selected participant and loads the same scope for a monthly trend only on demand', async () => {
    series()
    const { container } = await render(url + '&participant=bob')
    await waitForCondition(() => !!container.querySelector('.analysis-summary'), 'comparison')
    expect(mock.history.get).toHaveLength(3)
    expect(mock.history.get[2].params).toMatchObject({ group_by: 'zev', direction: undefined, from: '2026-06-08' })
    expect(container.querySelector('.analysis-key')?.textContent).toContain('5 kWh')
    act(() => container.querySelector<HTMLInputElement>('input[value="difference"]')!.click())
    expect(container.querySelector('.analysis-key')?.textContent).toContain('0 kWh')
    act(() => container.querySelector<HTMLElement>('.analysis-explore details:last-child summary')!.click())
    await waitForCondition(() => !!container.querySelector('.analysis-month'), 'trend')
    expect(mock.history.get.at(-1)?.params).toMatchObject({
        zev: 'a', group_by: 'participant', participant: 'bob', granularity: 'day', direction: 'in',
    })
    expect(container.querySelectorAll('.analysis-explore tbody tr')).toHaveLength(12)
    expect(container.querySelector('.analysis-explore tbody td')?.textContent).toBe('1/30')
    expect(container.querySelector('.analysis-explore tbody td:nth-child(3)')?.textContent).toBe('5')
})

it('shows personal mix without requesting exports or rates even for a wider API grant', async () => {
    state.relation = 'participant'
    mock.onGet(endpoint).reply(({ params: { from } }) => [200, {
        meta: { zev: 'a', group_by: 'participant', scope: 'zev' },
        results: Array.from({ length: 24 }, (_, h) => ({
            ...row(from, 1, 'alice'), bucket_start: from + 'T' + String(h).padStart(2, '0') + ':00:00+02:00',
        })),
    }])
    const { container } = await render()
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.personalProfile'), 'personal mix')
    expect(container.querySelector('.analysis-card h2')?.textContent).toBe('pages.analysis.personalProfile')
    expect(container.querySelector('a[href*="quality"]')).toBeNull()
    expect(container.textContent).toContain('pages.analysis.shareHint')
    expect(container.textContent).not.toContain('pages.analysis.exports')
    expect(mock.history.get.map(request => request.url)).toEqual([endpoint, endpoint])
    expect(mock.history.get.every(request => request.params.direction === 'in')).toBe(true)
})

it('shows only paired dates when drilling into a grid contribution and distinguishes measured zero exports', async () => {
    mock.onGet(endpoint).reply(({ params: { from } }) => {
        const current = from === '2026-06-08'
        const results = [
            { ...row(from, 3), local_kwh: current ? 1 : 2, grid_kwh: current ? 2 : 1 },
            { ...row(from, 1), direction: 'out', feed_in_kwh: 0 },
            ...Array.from({ length: 23 }, (_, index) => ({
                ...row(from, 0), bucket_start: from + 'T' + String(index < 12 ? index : index + 1).padStart(2, '0') + ':00:00+02:00',
            })),
            ...(current ? [row('2026-06-15', 3)] : []),
        ]
        return [200, { meta: { zev: 'a', group_by: 'zev', scope: 'zev' }, results }]
    })
    const { container } = await render(url.replace('end=2026-06-08', 'end=2026-06-15'))
    await waitForCondition(() => !!container.querySelector('.analysis-ranking button'), 'ranked change')
    expect(container.textContent).toContain('pages.analysis.zeroExport')
    const opener = container.querySelector<HTMLButtonElement>('.analysis-ranking button')!
    expect(opener.getAttribute('aria-label')).toBe('pages.analysis.sum')
    act(() => opener.click())
    expect(container.querySelector<HTMLInputElement>('input[value="grid"]')?.checked).toBe(true)
    expect(container.querySelector('.card-header')?.textContent).toContain('pages.analysis.paired')
    expect(container.querySelectorAll('details[open] tbody tr')).toHaveLength(1)
    const cells = container.querySelectorAll('.analysis-pairs tbody tr > *')
    expect([...cells].map(cell => cell.textContent)).toEqual(['2026-06-082 kWh', '2026-05-311 kWh', '+1 kWh'])
    expect(document.activeElement?.tagName).toBe('SUMMARY')
    act(() => container.querySelector<HTMLButtonElement>('.analysis-detail button')!.click())
    expect(document.activeElement).toBe(opener)
})

it('hides the selected participant when the companion community request loses its management grant', async () => {
    mock.onGet(endpoint).reply(({ params: { from, group_by } }) => [200, {
        meta: { zev: 'a', group_by, scope: group_by === 'zev' ? 'participant' : 'zev' }, results: [row(from, 9, 'bob')],
    }])
    const { container } = await render(url + '&participant=bob')
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.denied'), 'expired community grant')
    expect(container.querySelector('[role="grid"]')).toBeNull()
})

it('retains focus on the same hour when transposing and leaves outside focus alone', async () => {
    const matchMedia = window.matchMedia.bind(window)
    const media = Object.assign(new EventTarget(), {
        matches: false, media: '(max-width: 1060px)', onchange: null, addListener: vi.fn(), removeListener: vi.fn(),
    })
    const spy = vi.spyOn(window, 'matchMedia').mockImplementation(query => query === media.media ? media : matchMedia(query))
    cleanups.push(() => spy.mockRestore())
    series()
    const { container } = await render()
    await waitForCondition(() => !!container.querySelector('.analysis-summary'), 'comparison')
    const cell = () => container.querySelector<HTMLButtonElement>('[role="grid"] button[tabindex="0"]')!
    const before = cell()
    act(() => before.focus())
    function resize(matches: boolean) {
        media.matches = matches
        act(() => { media.dispatchEvent(Object.assign(new Event('change'), { matches })) })
    }
    resize(true)
    expect(cell()).not.toBe(before)
    expect(cell().getAttribute('aria-label')).toBe(before.getAttribute('aria-label'))
    expect(document.activeElement).toBe(cell())
    const outside = container.querySelector('summary')!
    act(() => outside.focus())
    resize(false)
    expect(document.activeElement).toBe(outside)
})

it('qualifies sparse pairs and keeps the source choice when the user overrides the grid default', async () => {
    mock.onGet(endpoint).reply(({ params: { from } }) => [200, {
        meta: { zev: 'a', group_by: 'zev', scope: 'zev' },
        results: [{ ...row(from, 2), grid_kwh: from === '2026-06-08' ? 2 : 0 }],
    }])
    const { container } = await render(url.replace('end=2026-06-08', 'end=2026-07-05'))
    await waitForCondition(() => !!container.querySelector('.analysis-summary'), 'one paired hour')
    expect(container.querySelector('.analysis-summary h2')?.textContent).toBe('pages.analysis.sparse')
    expect(container.querySelector('.analysis-ranking button')).toBeNull()
    expect(container.querySelector('a[href*="quality"]')?.getAttribute('href')).toBe('/metering/quality?period_start=2026-06-08&period_end=2026-07-05')
    const radio = (value: string) => container.querySelector<HTMLInputElement>(`input[value="${value}"]`)!
    act(() => radio('difference').click())
    expect(radio('grid').checked).toBe(true)
    act(() => radio('local').click())
    act(() => radio('values').click())
    act(() => radio('difference').click())
    expect(radio('local').checked).toBe(true)
    expect(signedEnergy(0.001 / 4, 3)).toBe('+0.00025')
    expect(signedEnergy(-Number.EPSILON)).toBe('0')
})

it('keeps the personal profile when two periods have no matching hours', async () => {
    state.relation = 'participant'
    mock.onGet(endpoint).reply(({ params: { from } }) => [200, {
        meta: { zev: 'a', group_by: 'participant', scope: 'participant' },
        results: [{ ...row(from, 1, 'alice'), bucket_start: from + (from === '2026-06-08' ? 'T01:00:00+02:00' : 'T09:00:00+02:00') }],
    }])
    const { container } = await render()
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.noMatch'), 'no pairs')
    expect(container.textContent).toContain('pages.analysis.personalProfile')
    expect(container.querySelector('.analysis-summary')).toBeNull()
    expect(container.querySelector('input[value="difference"]')).toBeNull()
})

it('flags unmatched community production even without consumption in a participant drill-down', async () => {
    mock.onGet(endpoint).reply(({ params: { from, group_by } }) => [200, {
        meta: { zev: 'a', group_by, scope: 'zev' },
        results: group_by === 'zev' ? [{ ...row(from, 9), direction: 'out', feed_in_kwh: 9 }] : [],
    }])
    const { container } = await render(url + '&participant=bob')
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.productionOnly'), 'production-only hours')
    expect(container.textContent).toContain('pages.analysis.empty')
    expect(container.textContent).toContain('pages.analysis.exports')
    expect(container.textContent).not.toContain('pages.analysis.zeroExport')
    expect(container.querySelector('.analysis-ranking')).toBeNull()
})

it('splits a capped trend without overlapping dates, rechecks scope and never shows half a year', async () => {
    let revoked = false
    mock.onGet(endpoint).reply(({ params: { from, to, granularity } }) => {
        if (granularity === 'day' && from === '2025-06-01' && to === '2026-05-31') return [400, { code: 'range_too_large' }]
        const scope = revoked && to === '2026-05-31' ? 'participant' : 'zev'
        return [200, { meta: { zev: 'a', group_by: 'participant', scope }, results: [row(from, 2, 'bob'), row(from, 9, 'alice')] }]
    })
    const { container, client } = await render('/analysis?period_start=2026-01-01&period_end=2026-06-08&participant=bob')
    act(() => container.querySelector('summary')!.click())
    await waitForCondition(() => !!container.querySelector('.analysis-month'), 'split annual data')
    expect(mock.history.get.map(({ params }) => [params.from, params.to])).toEqual([
        ['2025-06-01', '2026-05-31'], ['2025-06-01', '2025-11-29'], ['2025-11-30', '2026-05-31'],
    ])
    expect(container.querySelectorAll('.analysis-month')).toHaveLength(2)
    expect(container.querySelector('tbody td:nth-child(3)')?.textContent).toBe('2')
    revoked = true
    await act(async () => { await client.refetchQueries() })
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.denied'), 'revoked second range')
    expect(container.querySelector('table')).toBeNull()
})

it('bounds persistent reading-cap failures and does not suggest shortening a fixed year', async () => {
    mock.onGet(endpoint).reply(400, { code: 'too_many_rows' })
    const { container } = await render('/analysis?period_start=2026-01-01&period_end=2026-06-08')
    act(() => container.querySelector('summary')!.click())
    await waitForCondition(() => !!container.textContent?.includes('pages.analysis.trendLimit'), 'trend cap')
    expect(mock.history.get).toHaveLength(5)
    expect(container.textContent).not.toContain('pages.analysis.tooLarge')
    expect(container.querySelector('table')).toBeNull()
})
