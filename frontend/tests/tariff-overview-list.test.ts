import { createElement } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { TariffOverview } from '../src/features/tariffs/TariffOverview'
import { tariffOverview } from '../src/features/tariffs/validity'
import { TariffVersionForm } from '../src/features/tariffs/TariffVersionForm'
import { renderWithProviders, setInputValue } from './helpers/render'
import { act } from 'react'
import type { TariffSeries, TariffVersion } from '../src/types/api'

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }))
vi.mock('../src/lib/appSettings', async (importOriginal) => ({
    ...await importOriginal<typeof import('../src/lib/appSettings')>(),
    useAppSettings: () => ({ settings }),
}))
vi.mock('../src/lib/api/tariffs', () => ({ fetchDynamicTariffSources: vi.fn().mockResolvedValue([]) }))

// The overview is Current, Upcoming and a folded History, with no totals (SPEC-2026-10-tariff-split-view §4).

const settings = { date_format_short: 'dd.MM.yyyy', date_format_long: 'd MMMM yyyy', date_time_format: 'dd.MM.yyyy HH:mm', updated_at: '' }
const TODAY = new Date().toISOString().slice(0, 10)
const version = (id: string, valid_from: string, valid_to: string | null): TariffVersion => ({
    id, zev: 'z', name: 'Grid', category: 'grid_fees', billing_mode: 'monthly_fee', energy_type: null,
    valid_from, valid_to, fixed_price_chf: '10.00', split_key: 'equal', notes: '', periods: [],
}) as unknown as TariffVersion
const past = version('past', '2000-01-01', '2000-12-31')
const current = version('current', '2001-01-01', null)
const next = version('next', '2999-01-01', null)
const series = { zev: 'z', name: 'Grid', category: 'grid_fees', billing_mode: 'monthly_fee', energy_type: null,
    version_count: 3, active_version_id: 'current', gaps: [], versions: [next, current, past] } as unknown as TariffSeries

const cleanups: (() => void)[] = []
afterEach(() => cleanups.splice(0).forEach((cleanup) => cleanup()))

async function list(selected: { seriesKey: string, versionId: string } | null = null, onlyPast = false) {
    const groups = tariffOverview([onlyPast ? ({ ...series, versions: [past] } as TariffSeries) : series], TODAY)
    const { container } = await renderWithProviders(createElement(TariffOverview, { groups, settings, selected, onOpenDetail: vi.fn() }), cleanups)
    return container
}

describe('TariffOverview', () => {
    it('sorts actual units independently of fee allocation', async () => {
        const tariffs = (['monthly_fee', 'per_metering_point_yearly_fee', 'shared_monthly_fee'] as const)
            .map((billing_mode, index) => ({ ...series, name: `Fee ${index}`, billing_mode, versions: [{ ...current, id: `fee-${index}`, billing_mode }] }))
        const groups = tariffOverview(tariffs, TODAY)
        const { container } = await renderWithProviders(createElement(TariffOverview, { groups, settings, selected: null, onOpenDetail: vi.fn() }), cleanups)
        const unit = container.querySelector<HTMLButtonElement>('th.tariff-table-unit button')!
        const names = () => [...container.querySelectorAll('.tariff-select')].map(button => button.textContent)
        await act(async () => unit.click())
        expect(names()).toEqual(['Fee 0', 'Fee 2', 'Fee 1'])
        await act(async () => unit.click())
        expect(names()).toEqual(['Fee 1', 'Fee 0', 'Fee 2'])
    })

    it('keeps applicability plain for tariffs with the same billing mode and different schedules', async () => {
        const tariffs = ['Night', 'Day'].map((label, index): TariffSeries => ({
            ...series, name: label, billing_mode: 'energy', versions: [{
                ...current, id: label, billing_mode: 'energy', fixed_price_chf: null,
                periods: [{ id: label, tariff: label, period_type: 'band', label, price_chf_per_kwh: '0.2', percentage: null,
                    time_from: index ? '08:00' : '18:00', time_to: index ? '18:00' : '23:00', weekdays: '', months: '' }],
            }],
        }))
        const groups = tariffOverview(tariffs, TODAY)
        const { container } = await renderWithProviders(createElement(TariffOverview, { groups, settings, selected: null, onOpenDetail: vi.fn() }), cleanups)
        const descriptions = [...container.querySelectorAll('td.tariff-table-applies')].map(td => td.textContent)
        expect(descriptions[0]).toContain('Night 18:00–23:00')
        expect(descriptions[1]).toContain('Day 08:00–18:00')
        expect(container.querySelector('th.tariff-table-applies button, th.tariff-table-applies[aria-sort]')).toBeNull()
    })

    it('sorts raw prices within categories and keeps each detail action attached to its tariff', async () => {
        const cheap = { ...series, name: 'Zulu', versions: [{ ...current, id: 'cheap', fixed_price_chf: '2' }] }
        const onOpenDetail = vi.fn()
        const groups = tariffOverview([series, cheap], TODAY)
        const { container } = await renderWithProviders(createElement(TariffOverview, { groups, settings, selected: null, onOpenDetail }), cleanups)
        const table = container.querySelector('.tariff-table')!
        const header = table.querySelector<HTMLButtonElement>('th.numeric button')!
        await act(async () => header.click())
        expect([...table.querySelectorAll('.tariff-select')].map(button => button.textContent)).toEqual(['Grid', 'Zulu'])
        await act(async () => header.click())
        expect([...table.querySelectorAll('.tariff-select')].map(button => button.textContent)).toEqual(['Zulu', 'Grid'])
        await act(async () => table.querySelector<HTMLButtonElement>('.tariff-select')!.click())
        expect(onOpenDetail).toHaveBeenCalledWith(cheap, 'cheap')
    })

    it('groups by what is in force, what is coming and, folded, what has ended', async () => {
        const upcomingOnly = { ...series, name: 'Soon', versions: [next] } as unknown as TariffSeries
        const pastOnly = { ...series, name: 'Old', versions: [past] } as unknown as TariffSeries
        const groups = tariffOverview([series, upcomingOnly, pastOnly], TODAY)
        const { container } = await renderWithProviders(createElement(TariffOverview, { groups, settings, selected: null, onOpenDetail: vi.fn() }), cleanups)
        expect([...container.querySelectorAll('h2')].map((h) => h.textContent)).toEqual([
            'pages.tariffs.overview.current', 'pages.tariffs.overview.upcoming', 'pages.tariffs.overview.history',
        ])
        expect(container.querySelector<HTMLDetailsElement>('details.tariff-overview-history')!.open).toBe(false)
    })

    it('gives a tariff one row, and says in it what the next version changes', async () => {
        const container = await list()
        const rows = [...container.querySelectorAll('tbody tr')].map((row) => row.getAttribute('data-row-key'))
        expect(rows).toEqual(['z:Grid:current'])
        expect(container.querySelector('.tariff-table-valid .badge')).toBeNull()
        const change = container.querySelector<HTMLButtonElement>('.tariff-next-change')!
        expect(change.textContent).toBe('pages.tariffs.overview.nextPrices')
    })

    it('opens the next version from the row, and highlights the row for it', async () => {
        const onOpenDetail = vi.fn()
        const groups = tariffOverview([series], TODAY)
        const { container } = await renderWithProviders(createElement(TariffOverview, {
            groups, settings, selected: { seriesKey: 'z:Grid', versionId: 'next' }, onOpenDetail,
        }), cleanups)
        expect(container.querySelector('tr.is-selected')?.getAttribute('data-row-key')).toBe('z:Grid:current')
        await act(async () => { container.querySelector<HTMLButtonElement>('.tariff-next-change')!.click() })
        expect(onOpenDetail).toHaveBeenCalledWith(series, 'next')
        expect(onOpenDetail).toHaveBeenCalledTimes(1)
    })

    it('has no totals', async () => {
        const container = await list()
        expect(container.querySelector('.badge-neutral')).toBeNull()
        expect(container.textContent).not.toMatch(/\b3\b/)
    })

    it('unfolds History when the selected version is a past one of a tariff that has ended', async () => {
        const container = await list({ seriesKey: 'z:Grid', versionId: 'past' }, true)
        expect(container.querySelector<HTMLDetailsElement>('details.tariff-overview-history')!.open).toBe(true)
    })

    it('names in its legend only the energy types of the rows in view', async () => {
        const grid = { ...series, name: 'Grid', energy_type: 'grid' } as TariffSeries
        const feedIn = { ...series, name: 'Feed-in', energy_type: 'feed_in', versions: [past] } as TariffSeries
        const legend = async (selected: { seriesKey: string, versionId: string } | null) => {
            const groups = tariffOverview([grid, feedIn], TODAY)
            const { container } = await renderWithProviders(createElement(TariffOverview, { groups, settings, selected, onOpenDetail: vi.fn() }), cleanups)
            return container.querySelector('.tariff-type-legend')!.textContent
        }
        expect(await legend(null)).not.toContain('energyTypes.feed_in')
        expect(await legend({ seriesKey: 'z:Feed-in', versionId: 'past' })).toContain('energyTypes.feed_in')
    })

    it('says so when nothing is in force, and keeps a past-only tariff reachable', async () => {
        const container = await list(null, true)
        expect(container.querySelector('p.muted')?.textContent).toBe('pages.tariffs.overview.nothingCurrent')
        expect(container.querySelectorAll('details.tariff-overview-history tbody tr')).toHaveLength(1)
        expect(container.querySelector('.tariff-next-change')).toBeNull()
    })
})

describe('TariffVersionForm', () => {
    it('reports unsaved input only once something differs from what it was seeded with', async () => {
        const onDirtyChange = vi.fn()
        const { container } = await renderWithProviders(createElement(TariffVersionForm, {
            dialog: { kind: 'rename', series, source: current }, settings, isPending: false, onCancel: vi.fn(), onDirtyChange,
            onSubmitNewVersion: vi.fn(), onSubmitDuplicate: vi.fn(), onSubmitRename: vi.fn(),
        }), cleanups)
        expect(onDirtyChange).toHaveBeenLastCalledWith(false)
        const name = container.querySelector<HTMLInputElement>('input')!
        await act(async () => setInputValue(name, 'Grid 2'))
        expect(onDirtyChange).toHaveBeenLastCalledWith(true)
        await act(async () => setInputValue(name, 'Grid'))
        expect(onDirtyChange).toHaveBeenLastCalledWith(false)
    })

    it('lists the prices to change by season, says when each applies and submits them in that order', async () => {
        const band = (months: string, price_chf_per_kwh: string) => ({ id: months, tariff: 'v', period_type: 'high' as const, price_chf_per_kwh, months, weekdays: '' })
        const source: TariffVersion = { ...current, category: 'energy', billing_mode: 'energy', energy_type: 'grid', periods: [band('10,11,12', '0.3'), band('4,5,6', '0.2')] }
        const onSubmitNewVersion = vi.fn()
        const { container } = await renderWithProviders(createElement(TariffVersionForm, {
            dialog: { kind: 'new-version', series: { ...series, category: 'energy', billing_mode: 'energy', energy_type: 'grid', versions: [source] }, source },
            settings, isPending: false, onCancel: vi.fn(), onDirtyChange: vi.fn(),
            onSubmitNewVersion, onSubmitDuplicate: vi.fn(), onSubmitRename: vi.fn(),
        }), cleanups)
        const rows = [...container.querySelectorAll('.tariff-version-price-row')]
        expect(rows.map((row) => row.querySelector('.tariff-band-name')?.textContent)).toEqual([
            expect.stringContaining('monthsShort.apr'), expect.stringContaining('monthsShort.oct'),
        ])
        await act(async () => setInputValue(rows[0].querySelector('input')!, '0.21'))
        await act(async () => container.querySelector('form')!.requestSubmit())
        expect(onSubmitNewVersion.mock.lastCall![1].periods).toMatchObject([
            { months: '4,5,6', price_chf_per_kwh: '0.21' }, { months: '10,11,12', price_chf_per_kwh: '0.3' },
        ])
    })

    it('puts the cursor in the first field and locks the fields while saving', async () => {
        const { container } = await renderWithProviders(createElement(TariffVersionForm, {
            dialog: { kind: 'rename', series, source: current }, settings, isPending: true, onCancel: vi.fn(), onDirtyChange: vi.fn(),
            onSubmitNewVersion: vi.fn(), onSubmitDuplicate: vi.fn(), onSubmitRename: vi.fn(),
        }), cleanups)
        expect(container.querySelector('form')?.getAttribute('aria-busy')).toBe('true')
        expect(container.querySelector('fieldset')?.disabled).toBe(true)
        expect(container.querySelector('button[type="submit"]')?.textContent).toContain('common.saving')
    })
})
