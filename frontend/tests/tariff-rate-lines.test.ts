import { describe, it, expect, vi, beforeAll, beforeEach, afterEach } from 'vitest'
import i18n from 'i18next'
import { en } from '../src/i18n/locales/en'
import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { deltaSummary } from '../src/features/tariffs/priceDelta'
import { averagePrice, bandDisplayRows, buildRateLines, dynamicPriceLabel, fixedShareText, formatBandPrices, formatBandSchedule, kwhPriceLabel, lowestTariffRate, nextChange, tariffRateUnit, type RateLineTranslate } from '../src/features/tariffs/rateLines'
import type { TariffSeries, TariffVersion } from '../src/types/api'

vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: mockT }),
}))

vi.mock('../src/lib/api/tariffs', () => ({
    fetchDynamicTariffSources: vi.fn().mockResolvedValue([]),
}))

const translations = i18n.createInstance()
beforeAll(async () => {
    await translations.init({ lng: 'en', resources: { en: { translation: en } }, interpolation: { escapeValue: false } })
})

function mockT(key: string, opts?: Record<string, unknown>): string {
    if (key === 'pages.tariffs.rateCard.perKwh') return 'per kWh'
    if (key === 'pages.tariffs.rateCard.perMonth') return 'per month'
    if (key === 'pages.tariffs.rateCard.perYear') return 'per year'
    if (key === 'pages.tariffs.rateCard.perParticipant') return 'per participant'
    if (key === 'pages.tariffs.rateCard.perMeteringPoint') return 'per metering point'
    if (key === 'pages.tariffs.rateCard.shared') return 'shared by the participants'
    if (key === 'pages.tariffs.allDay') return 'All day'
    if (key === 'pages.tariffs.allWeekdays') return 'every day'
    if (key === 'pages.tariffs.rateCard.allHours') return 'All hours'
    if (key === 'pages.tariffs.rateCard.allOtherHours') return 'all other hours'
    if (key === 'pages.tariffs.rateCard.dynamicAverage') return `Dynamic, average ${String(opts?.from)} – ${String(opts?.to)}`
    if (key === 'pages.tariffs.rateCard.dynamicPartial') return `Dynamic, incomplete average ${String(opts?.from)} – ${String(opts?.to)}`
    if (key === 'pages.tariffs.rateCard.premiumAverage') return `Market price + premium ${String(opts?.premium)}/kWh, average ${String(opts?.quarter)} (${String(opts?.from)} – ${String(opts?.to)})`
    if (key === 'pages.tariffs.rateCard.premiumPartial') return `Market price + premium ${String(opts?.premium)}/kWh, incomplete average ${String(opts?.quarter)} (${String(opts?.from)} – ${String(opts?.to)})`
    if (key === 'pages.tariffs.quarter') return `Q${String(opts?.number)} ${String(opts?.year)}`
    if (key === 'pages.tariffs.dynamicAverage') return `Avg ${String(opts?.price)}/kWh`
    if (key === 'pages.tariffs.premiumAverage') return `${String(opts?.quarter)}: avg ${String(opts?.price)}/kWh`
    if (key === 'pages.tariffs.dynamicPriceUnavailable') return 'price unavailable'
    if (key === 'pages.tariffs.dynamicMinimum') return `min. ${String(opts?.price)}/kWh`
    if (key === 'pages.tariffs.premiumFormula') return `market price + max(0, ${String(opts?.minimum)}/kWh − reference market price of the quarter)`
    if (key === 'pages.tariffs.rateCard.incompleteBaseAverage') return 'incomplete base average'
    if (key === 'pages.tariffs.dynamicAveragePartialTooltip') return 'The average uses only the intervals available in the reference period.'
    if (key === 'pages.tariffs.dynamicPriced') return 'Dynamic price'
    if (key === 'pages.tariffs.noPeriods') return 'No price bands yet.'
    if (key === 'pages.tariffs.pricePerKwh') return `${String(opts?.price)}/kWh`
    if (key.startsWith('pages.tariffs.rateCard.percentOf') || key === 'pages.tariffs.approxPriceTooltip') {
        return translations.t(key, opts)
    }
    if (key.startsWith('pages.tariffs.periodTypes.')) {
        const fallback = opts?.defaultValue
        if (typeof fallback === 'string') {
            if (fallback === 'high') return 'High (HT)'
            if (fallback === 'low') return 'Low (NT)'
            if (fallback === 'flat') return 'Flat'
            if (fallback === 'band') return 'Time band'
            return fallback
        }
        return key.split('.').pop() ?? key
    }
    if (typeof opts?.defaultValue === 'string') return opts.defaultValue
    return key
}

const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const t: RateLineTranslate = mockT

it('uses kWh only for rendered energy bands or dynamic prices and shares fee units across allocations', () => {
    expect(tariffRateUnit(energySeries(), energyVersion([]))).toBeUndefined()
    expect(tariffRateUnit(energySeries(), energyVersion([period('flat')]))).toBe('kWh')
    expect(tariffRateUnit(energySeries({ billing_mode: 'percentage_of_energy' }), energyVersion([period('flat')]))).toBe('kWh')
    expect(tariffRateUnit(energySeries(), energyVersion([], { dynamic_source: 'source' }))).toBe('kWh')
    for (const billing_mode of ['monthly_fee', 'per_metering_point_monthly_fee', 'shared_monthly_fee'] as const) {
        expect(tariffRateUnit({ billing_mode }, energyVersion([]))).toBe('month')
    }
    for (const billing_mode of ['yearly_fee', 'per_metering_point_yearly_fee', 'shared_yearly_fee'] as const) {
        expect(tariffRateUnit({ billing_mode }, energyVersion([]))).toBe('year')
    }
})

it('sorts multi-band prices by the lowest raw rate and leaves unknown prices missing', () => {
    expect(lowestTariffRate({ periods: [{ price_chf_per_kwh: '10' }, { price_chf_per_kwh: '2' }] })).toBe(2)
    expect(lowestTariffRate({ fixed_price_chf: '20', periods: [] })).toBe(20)
    expect(lowestTariffRate({ periods: [{ price_chf_per_kwh: null, percentage: '0' }], percentage_base_summary: { price_chf_per_kwh: '0.3', dynamic_status: null, reference_date: '2026-01-01' } })).toBe(0)
    expect(lowestTariffRate({ periods: [{ price_chf_per_kwh: null, percentage: '65' }] })).toBeNull()
    expect(lowestTariffRate({ periods: [{ price_chf_per_kwh: null, percentage: '65' }], percentage_base_summary: { price_chf_per_kwh: '0.3', dynamic_status: null, reference_date: '2026-01-01' } })).toBeCloseTo(0.195)
    expect(lowestTariffRate({ periods: [{ price_chf_per_kwh: ' ' }, { price_chf_per_kwh: '0.30' }] })).toBe(0.3)
    expect(lowestTariffRate({ periods: [{ price_chf_per_kwh: 'bad' }], fixed_price_chf: ' ' })).toBeNull()
    expect(lowestTariffRate({ periods: [] })).toBeNull()
})

function energySeries(overrides: Partial<TariffSeries> = {}): TariffSeries {
    return {
        zev: 'z1', name: 'Grid', category: 'energy', billing_mode: 'energy',
        energy_type: 'grid', version_count: 1, active_version_id: 'v1', gaps: [], versions: [],
        ...overrides,
    } as TariffSeries
}

function energyVersion(periods: TariffVersion['periods'], overrides: Partial<TariffVersion> = {}): TariffVersion {
    return {
        id: 'v1', zev: 'z1', name: 'Grid', category: 'energy', billing_mode: 'energy',
        energy_type: 'grid', fixed_price_chf: null, split_key: 'equal',
        valid_from: '2020-01-01', valid_to: null, notes: '',
        periods, ...overrides,
    } as TariffVersion
}

function period(id: string, overrides: Record<string, unknown> = {}) {
    return {
        id, tariff: 'v1', period_type: 'flat', label: null,
        price_chf_per_kwh: null, percentage: null,
        time_from: null, time_to: null, weekdays: '', months: '',
        ...overrides,
    }
}

const formatDate = (isoDate: string) => isoDate.split('-').reverse().join('.')

describe('band action labels', () => {
    it('ignores stale hours and weekdays after switching to a flat band', () => {
        const stale = { time_from: '07:00', time_to: '12:00', weekdays: '0,1', percentage: '60' }
        const version = energyVersion([period('winter', { ...stale, months: '1,2' }), period('summer', { ...stale, months: '6,7' })])
        const rows = bandDisplayRows(version.periods, t, DAY_NAMES, MONTH_NAMES)
        expect(rows.map(row => row.actionLabel)).toEqual(['Flat Jan–Feb', 'Flat Jun–Jul'])
        expect(formatBandSchedule(rows[0].period, t, DAY_NAMES, MONTH_NAMES)).toBe('All day · every day · Jan–Feb')
        const wholeYear = energyVersion([period('flat', stale)])
        for (const billing_mode of ['energy', 'percentage_of_energy'] as const) {
            const [line] = buildRateLines(energySeries({ billing_mode }), wholeYear, t, DAY_NAMES, MONTH_NAMES, formatDate)
            expect(line.applies).toBe(billing_mode === 'energy' ? 'All hours' : 'All hours · 60\u00a0% of the grid tariff')
        }
    })

    it('checks final names against literal labels and separates equal schedules by rate and position', () => {
        const peak = { period_type: 'band', label: 'Peak', time_from: '07:00', time_to: '12:00' }
        const { periods } = energyVersion([
            period('a', { ...peak, price_chf_per_kwh: '0.25', percentage: '' }),
            period('b', { ...peak, label: 'Peak  ', price_chf_per_kwh: '0.29' }),
            period('c', { ...peak, label: 'Peak 07:00–12:00', price_chf_per_kwh: '0.29' }),
        ])
        expect(bandDisplayRows(periods, t, DAY_NAMES, MONTH_NAMES).map(row => row.actionLabel)).toEqual([
            'Peak 07:00–12:00 · CHF 0.250/kWh',
            'Peak 07:00–12:00 · CHF 0.290/kWh (2)',
            'Peak 07:00–12:00 · CHF 0.290/kWh (3)',
        ])
        const shares = periods.slice(0, 2).map((band, index) => ({ ...band, price_chf_per_kwh: null, percentage: String(index * 50) }))
        expect(bandDisplayRows(shares, t, DAY_NAMES, MONTH_NAMES).map(row => row.actionLabel)).toEqual([
            'Peak 07:00–12:00 · 0\u00a0%', 'Peak 07:00–12:00 · 50\u00a0%',
        ])
    })

    it('preserves the rate spacing when a literal label matches a numbered percentage', () => {
        const peak = { period_type: 'band', label: 'Peak', time_from: '07:00', time_to: '12:00', percentage: '0.00' }
        const { periods } = energyVersion([
            period('a', peak), period('b', peak),
            period('c', { ...peak, label: 'Peak 07:00–12:00 · 0 % (1)' }),
        ])
        expect(bandDisplayRows(periods, t, DAY_NAMES, MONTH_NAMES).map(row => row.actionLabel)).toEqual([
            '1. Peak 07:00–12:00 · 0\u00a0%', '2. Peak 07:00–12:00 · 0\u00a0%', '3. Peak 07:00–12:00 · 0 % (1)',
        ])
    })
})

it('keeps the floor, cap and add-ons in a preview with a cleared producer share', () => {
    const translate = translations.getFixedT('en')
    expect(fixedShareText(translate, '', true, true, 80))
        .toBe('— producer share, minimum 0 · at most 80\u00a0% of the grid price · Including feed-in add-ons')
    expect(fixedShareText(translate, null, false, false, 0)).toBe('— producer share')
    expect(fixedShareText(translate, '0.00', false, false, 0)).toBe('0\u00a0% producer share')
})

describe('buildRateLines', () => {
    it.each([null, '', '  ', 'bad', '0.00'])('distinguishes an exact zero share from an invalid share (%j)', (percentage) => {
        const series = energySeries({ billing_mode: 'percentage_of_energy' })
        const version = energyVersion([period('p1', { percentage })], {
            percentage_base_summary: { price_chf_per_kwh: '0.295', dynamic_status: null, reference_date: '2026-06-15' },
        })
        const [line] = buildRateLines(series, version, translations.getFixedT('en'), DAY_NAMES, MONTH_NAMES, formatDate)
        if (percentage === '0.00') {
            expect(line.applies).toContain('0\u00a0% · no grid price needed')
            expect(line.price).toBe('0.000')
            expect(line.approximate).toBeFalsy()
        } else {
            expect(line).toMatchObject({ applies: 'All hours · —', price: '—', approximate: false })
        }
    })

    it.each(['energy', 'percentage_of_energy'] as const)('omits legacy flat hours and weekdays (%s)', billing_mode => {
        const legacy = { weekdays: '0', time_from: '07:00', time_to: '20:00', percentage: '60' }
        const applies = (months: string) => buildRateLines(
            energySeries({ billing_mode }), energyVersion([period('flat', { ...legacy, months })]), t, DAY_NAMES, MONTH_NAMES, formatDate,
        )[0].applies.split(' · ')[0]
        expect(applies('')).toBe('All hours')
        expect(applies('1,2,3,10,11,12')).toBe('Flat Oct–Mar')
    })

    it('keeps prices and changes together by season', () => {
        const summer = '4,5,6,7,8,9'
        const winter = '1,2,3,10,11,12'
        const high = { period_type: 'high', time_from: '06:00', time_to: '21:00' }
        const low = { period_type: 'low', time_from: '21:00', time_to: '00:00' }
        const next = energyVersion([
            period('night', { period_type: 'band', time_from: '00:00', time_to: '06:00', price_chf_per_kwh: '0.08' }),
            period('wh', { ...high, months: winter, price_chf_per_kwh: '0.36' }),
            period('sh', { ...high, months: summer, price_chf_per_kwh: '0.22' }),
            period('sl', { ...low, months: summer, price_chf_per_kwh: '0.10' }),
            period('wl', { ...low, months: winter, price_chf_per_kwh: '0.18' }),
        ])
        const [night, winterHigh, summerHigh, summerLow, winterLow] = next.periods
        const previous = energyVersion([
            night, { ...summerHigh, price_chf_per_kwh: '0.20' }, { ...winterHigh, price_chf_per_kwh: '0.30' },
            { ...winterLow, price_chf_per_kwh: '0.20' }, summerLow,
        ])
        const grid = energySeries({ versions: [next] })
        const lines = buildRateLines(grid, next, t, DAY_NAMES, MONTH_NAMES, formatDate)
        const previousLines = buildRateLines(grid, previous, t, DAY_NAMES, MONTH_NAMES, formatDate)
        expect(nextChange(previousLines, lines).kind).toBe('prices')
        expect.soft(lines.map(line => line.price)).toEqual(['0.080', '0.220', '0.100', '0.360', '0.180'])
        expect.soft(formatBandPrices(next.periods, t)).toBe('CHF 0.080 / 0.220 / 0.100 / 0.360 / 0.180/kWh')
        expect.soft(deltaSummary(grid, previous, next, String)).toBe('±0 / +10\u00a0% / ±0 / +20\u00a0% / −10\u00a0%')
        expect(next.periods).toEqual([night, winterHigh, summerHigh, summerLow, winterLow])
    })

    it.each([
        ['weekdays', { weekdays: '0,1,2,3,4' }, { weekdays: '5,6' }],
        ['overlapping seasons', { months: '4,5' }, { months: '4,5,6' }],
    ])('recognises the same schedule whatever order bands differing only in %s arrive in', (_, first, second) => {
        const bands = (low: string) => [first, second].flatMap((only, index) => [
            period(`h${index}`, { ...only, period_type: 'high', time_from: '07:00', time_to: '20:00', price_chf_per_kwh: '0.30' }),
            period(`l${index}`, { ...only, period_type: 'low', price_chf_per_kwh: low }),
        ])
        const lines = (periods: TariffVersion['periods']) => buildRateLines(energySeries(), energyVersion(periods), t, DAY_NAMES, MONTH_NAMES, formatDate)
        expect(nextChange(lines(bands('0.20')), lines(bands('0.21').reverse()))).toMatchObject({ kind: 'prices' })
    })

    it('keeps overlapping seasons that start together apart', () => {
        const seasons = ['4,5,6', '4,5'].flatMap(months => [
            period(`h${months}`, { period_type: 'high', months }), period(`l${months}`, { period_type: 'low', months }),
        ])
        const lines = buildRateLines(energySeries(), energyVersion(seasons), t, DAY_NAMES, MONTH_NAMES, formatDate)
        expect(lines.map(line => line.applies)).toEqual([
            'High (HT) Apr–May, all other hours', 'Low (NT) Apr–May, all other hours',
            'High (HT) Apr–Jun, all other hours', 'Low (NT) Apr–Jun, all other hours',
        ])
    })

    it('orders a season by band type, then window start and end', () => {
        const version = energyVersion([
            period('late', { period_type: 'band', time_from: '18:00', time_to: '20:00' }),
            period('long', { period_type: 'band', time_from: '06:00', time_to: '11:00', weekdays: '5,6' }),
            period('short', { period_type: 'band', time_from: '06:00', time_to: '09:00', weekdays: '0,1,2,3,4' }),
            period('low', { period_type: 'low' }),
            period('high', { period_type: 'high', time_from: '11:00', time_to: '18:00' }),
        ])
        const lines = buildRateLines(energySeries(), version, t, DAY_NAMES, MONTH_NAMES, formatDate)
        expect(lines.map(line => line.applies)).toEqual([
            'High (HT) 11:00–18:00', 'Low (NT) all other hours', '06:00–09:00 Mon–Fri', '06:00–11:00 Sat–Sun', '18:00–20:00',
        ])
    })

    it.each(['energy', 'percentage_of_energy'] as const)('names a non-flat band without a window as all other hours (%s)', (billing_mode) => {
        const series = energySeries({ billing_mode })
        const high = period('ht', { period_type: 'high', price_chf_per_kwh: '0.295', percentage: '80', time_from: '07:00', time_to: '21:00', weekdays: '0,1,2,3,4' })
        const low = period('nt', { period_type: 'low', price_chf_per_kwh: '0.225', percentage: '60' })
        for (const periods of [[high, low], [low]]) {
            const lines = buildRateLines(series, energyVersion(periods), t, DAY_NAMES, MONTH_NAMES, formatDate)
            expect(lines.at(-1)?.applies.split(' · ')[0]).toBe('Low (NT) all other hours')
        }
    })

    it('keeps weekday and season restrictions on a named band for all other hours', () => {
        const version = energyVersion([period('p1', { period_type: 'band', label: 'Winter', weekdays: '0,1,2,3,4', months: '10,11,12,1,2,3' })])
        expect(buildRateLines(energySeries(), version, t, DAY_NAMES, MONTH_NAMES, formatDate)[0].applies)
            .toBe('Winter Mon–Fri, Oct–Mar, all other hours')
    })

    it('does not print all other hours twice for an unnamed time band', () => {
        const version = energyVersion([period('p1', { period_type: 'band', weekdays: '5,6' })])
        expect(buildRateLines(energySeries(), version, t, DAY_NAMES, MONTH_NAMES, formatDate)[0].applies)
            .toBe('all other hours Sat–Sun')
    })

    it('shows an unnamed imported band window once, with its weekdays and season', () => {
        const version = energyVersion([period('p1', { period_type: 'band', time_from: '07:00:00', time_to: '12:00:00', weekdays: '0,1,2,3,4', months: '10,11,12,1,2,3' })])
        expect(buildRateLines(energySeries(), version, t, DAY_NAMES, MONTH_NAMES, formatDate)[0].applies)
            .toBe('07:00–12:00 Mon–Fri, Oct–Mar')
    })

    it('keeps a named band and its window', () => {
        const version = energyVersion([period('p1', { period_type: 'band', label: 'Morning', time_from: '07:00', time_to: '12:00', weekdays: '0,1,2,3,4' })])
        expect(buildRateLines(energySeries(), version, t, DAY_NAMES, MONTH_NAMES, formatDate)[0].applies)
            .toBe('Morning Mon–Fri, 07:00–12:00')
    })

    it('does not invent a free rate for an unavailable multiplier', () => {
        const series = energySeries({ billing_mode: 'percentage_of_energy' })
        const version = energyVersion([period('p1', { percentage: ' ' })], {
            percentage_base_summary: { price_chf_per_kwh: '0.295', dynamic_status: null, reference_date: '2026-06-15' },
        })
        const [line] = buildRateLines(series, version, t, DAY_NAMES, MONTH_NAMES, formatDate)
        expect(line.price).toBe('—')
        expect(line.approximate).toBeFalsy()
        expect(lowestTariffRate(version)).toBeNull()
    })

    it('keeps applicability for a single restricted percentage band', () => {
        const series = energySeries({ billing_mode: 'percentage_of_energy' })
        const version = energyVersion(
            [period('p1', { period_type: 'high', percentage: '60', weekdays: '0,1,2,3,4', time_from: '07:00', time_to: '21:00' })],
            { percentage_base_summary: { price_chf_per_kwh: '0.295', dynamic_status: null, reference_date: '2026-06-15' } },
        )
        const [line] = buildRateLines(series, version, t, DAY_NAMES, MONTH_NAMES, formatDate)
        expect(line.applies).toContain('High (HT)')
        expect(line.applies).toContain('Mon–Fri')
        expect(line.applies).toContain('07:00–21:00')
        expect(line.applies).toContain('60\u00a0% of the grid tariff (CHF 0.295)')
        expect(line).toMatchObject({ price: '0.177', approximate: true })
        expect(line.unit).toBe('per kWh')
    })

    it('names an unrestricted single percentage band honestly instead of dropping it', () => {
        const series = energySeries({ billing_mode: 'percentage_of_energy' })
        const version = energyVersion(
            [period('p1', { period_type: 'flat', percentage: '60' })],
            { percentage_base_summary: { price_chf_per_kwh: '0.295', dynamic_status: null, reference_date: '2026-06-15' } },
        )
        const [line] = buildRateLines(series, version, t, DAY_NAMES, MONTH_NAMES, formatDate)
        expect(line.applies).toBe('All hours · 60\u00a0% of the grid tariff (CHF 0.295)')
    })

    it('keeps season restrictions on a single percentage band', () => {
        const series = energySeries({ billing_mode: 'percentage_of_energy' })
        const version = energyVersion(
            [period('p1', { period_type: 'band', label: 'Winter', percentage: '90', months: '10,11,12,1,2,3' })],
            { percentage_base_summary: { price_chf_per_kwh: '0.300', dynamic_status: null, reference_date: '2026-06-15' } },
        )
        const [line] = buildRateLines(series, version, t, DAY_NAMES, MONTH_NAMES, formatDate)
        expect(line.applies).toContain('Winter')
        expect(line.applies).toContain('Oct–Mar')
        expect(line.applies).toContain('90\u00a0% of the grid tariff')
    })

    it('keeps hours, prices and units paired and ordered across energy bands', () => {
        const series = energySeries({})
        const version = energyVersion([
            period('ht', { period_type: 'high', price_chf_per_kwh: '0.28000', time_from: '07:00', time_to: '21:00', weekdays: '0,1,2,3,4' }),
            period('nt', { period_type: 'low', price_chf_per_kwh: '0.18000', time_from: '21:00', time_to: '07:00' }),
        ])
        const lines = buildRateLines(series, version, t, DAY_NAMES, MONTH_NAMES, formatDate)
        expect(lines).toHaveLength(2)
        expect(lines[0].applies).toContain('High (HT)')
        expect(lines[0].price).toBe('0.280')
        expect(lines[0].unit).toBe('per kWh')
        expect(lines[1].applies).toContain('Low (NT)')
        expect(lines[1].price).toBe('0.180')
        expect(lines[1].unit).toBe('per kWh')
    })

    it('reads a decimal zero price as a price, not as missing', () => {
        const series = energySeries({})
        const version = energyVersion([period('p1', { period_type: 'flat', price_chf_per_kwh: '0.00000' })])
        const [line] = buildRateLines(series, version, t, DAY_NAMES, MONTH_NAMES, formatDate)
        expect(line.price).toBe('0.000')
    })

    it('labels dynamic complete, partial and unavailable distinctly', () => {
        const series = energySeries({})
        const complete = energyVersion([], {
            dynamic_source: 's1',
            dynamic_price_summary: { status: 'complete', average_chf_per_kwh: '0.123', reference_from: '2026-09-15', reference_to: '2026-10-14' },
        })
        const partial = energyVersion([], {
            dynamic_source: 's1',
            dynamic_price_summary: { status: 'partial', average_chf_per_kwh: '0.123', reference_from: '2026-09-15', reference_to: '2026-10-14' },
        })
        const unavailable = energyVersion([], {
            dynamic_source: 's1',
            dynamic_price_summary: { status: 'unavailable', average_chf_per_kwh: null, reference_from: null, reference_to: null },
        })
        expect(buildRateLines(series, complete, t, DAY_NAMES, MONTH_NAMES, formatDate)[0]).toMatchObject({
            applies: 'Dynamic, average 15.09.2026 – 14.10.2026', price: '0.123', unit: 'per kWh',
        })
        expect(buildRateLines(series, partial, t, DAY_NAMES, MONTH_NAMES, formatDate)[0]).toMatchObject({
            applies: 'Dynamic, incomplete average 15.09.2026 – 14.10.2026', price: '0.123',
        })
        expect(buildRateLines(series, unavailable, t, DAY_NAMES, MONTH_NAMES, formatDate)[0]).toMatchObject({
            applies: 'Dynamic price', price: '—',
        })
    })

    it('labels a statutory premium average with its quarter and premium, never as a floor', () => {
        const premium = {
            dynamic_source: 's1', feed_in_pricing_mode: 'statutory_premium' as const, minimum_price_chf_per_kwh: '0.06000',
        }
        const summary = {
            status: 'complete' as const, average_chf_per_kwh: '0.00790', reference_from: '2027-01-01',
            reference_to: '2027-03-31', quarter: '2027-Q1', premium_chf_per_kwh: '0.01790',
        }
        const series = energySeries({ energy_type: 'feed_in' })
        expect(buildRateLines(series, energyVersion([], { ...premium, dynamic_price_summary: summary }), t, DAY_NAMES, MONTH_NAMES, formatDate)[0]).toMatchObject({
            applies: 'Market price + premium CHF 0.0179/kWh, average Q1 2027 (01.01.2027 – 31.03.2027)', price: '0.008', unit: 'per kWh',
        })
        const partial = energyVersion([], { ...premium, dynamic_price_summary: { ...summary, status: 'partial' } })
        expect(buildRateLines(series, partial, t, DAY_NAMES, MONTH_NAMES, formatDate)[0].applies)
            .toBe('Market price + premium CHF 0.0179/kWh, incomplete average Q1 2027 (01.01.2027 – 31.03.2027)')
        // A quarter without its reference price shows no rate at all.
        const pending = energyVersion([], {
            ...premium,
            dynamic_price_summary: { ...summary, status: 'unavailable', average_chf_per_kwh: null, premium_chf_per_kwh: null },
        })
        expect(buildRateLines(series, pending, t, DAY_NAMES, MONTH_NAMES, formatDate)[0]).toMatchObject({
            applies: 'Dynamic price', price: '—',
        })
    })

    it('shows no fabricated approximation when the percentage base is unavailable', () => {
        const series = energySeries({ billing_mode: 'percentage_of_energy' })
        const version = energyVersion(
            [period('p1', { period_type: 'flat', percentage: '60' })],
            { percentage_base_summary: { price_chf_per_kwh: null, dynamic_status: 'unavailable', reference_date: '2026-06-15' } },
        )
        const [line] = buildRateLines(series, version, t, DAY_NAMES, MONTH_NAMES, formatDate)
        expect(line.price).toBe('—')
        expect(line.applies).toContain('60\u00a0% of the grid tariff')
        expect(line.applies).not.toContain('≈')
    })

    it('distinguishes a missing grid price from a standalone 0% band in display and sorting', () => {
        const series = energySeries({ billing_mode: 'percentage_of_energy' })
        for (const percentage of ['50', '0.00']) {
            const version = energyVersion(
                [period('p1', { period_type: 'flat', percentage, price_chf_per_kwh: null })],
                { percentage_base_summary: { price_chf_per_kwh: null, dynamic_status: null, reference_date: '2026-06-15' } },
            )
            const [line] = buildRateLines(series, version, t, DAY_NAMES, MONTH_NAMES, formatDate)
            expect(line.price).toBe(percentage === '50' ? '—' : '0.000')
            expect(lowestTariffRate(version)).toBe(percentage === '50' ? null : 0)
        }
    })

    it('names monthly and yearly fee allocation and units', () => {
        const monthly = energySeries({ billing_mode: 'monthly_fee' })
        const sharedYearly = energySeries({ billing_mode: 'shared_yearly_fee' })
        const perPoint = energySeries({ billing_mode: 'per_metering_point_monthly_fee' })
        const monthlyVersion = energyVersion([], { fixed_price_chf: '50.00' })
        const sharedVersion = energyVersion([], { fixed_price_chf: '90.00' })
        expect(buildRateLines(monthly, monthlyVersion, t, DAY_NAMES, MONTH_NAMES, formatDate)[0]).toMatchObject({
            applies: 'per participant', price: '50.00', unit: 'per month',
        })
        expect(buildRateLines(sharedYearly, sharedVersion, t, DAY_NAMES, MONTH_NAMES, formatDate)[0]).toMatchObject({
            applies: 'shared by the participants', price: '90.00', unit: 'per year',
        })
        expect(buildRateLines(perPoint, monthlyVersion, t, DAY_NAMES, MONTH_NAMES, formatDate)[0]).toMatchObject({
            applies: 'per metering point', unit: 'per month',
        })
    })

    it('keeps a missing or invalid fee separate from a free tariff', () => {
        const monthly = energySeries({ billing_mode: 'monthly_fee' })
        const prices = [null, ' ', 'bad', '0'].map(fixed_price_chf =>
            buildRateLines(monthly, energyVersion([], { fixed_price_chf }), t, DAY_NAMES, MONTH_NAMES, formatDate)[0].price)
        expect(prices).toEqual(['—', '—', '—', '0.00'])
    })

    it('prints a negative fee (a credit) with the typographic minus of formatChf', () => {
        const credit = energyVersion([], { fixed_price_chf: '-5.00' })
        expect(buildRateLines(energySeries({ billing_mode: 'monthly_fee' }), credit, t, DAY_NAMES, MONTH_NAMES, formatDate)[0].price).toBe('\u22125.00')
    })

    it('reports a version without bands instead of an empty row', () => {
        const series = energySeries({})
        const version = energyVersion([])
        const [line] = buildRateLines(series, version, t, DAY_NAMES, MONTH_NAMES, formatDate)
        expect(line.applies).toBe('No price bands yet.')
        expect(line.price).toBe('')
    })
})

// The stacked narrow card renders each band as one unit with its own CHF,
// so the hidden desktop Price (CHF) header cannot take the currency with it.
describe('formatBandSchedule', () => {
    const schedule = (overrides: Record<string, unknown>) => formatBandSchedule(period('p', overrides), t, DAY_NAMES, MONTH_NAMES)

    it('prints hours without seconds and weekdays as names, not day numbers', () => {
        expect(schedule({ period_type: 'high', time_from: '07:00:00', time_to: '21:00:00', weekdays: '0,1,2,3,4' }))
            .toBe('07:00–21:00 · Mon–Fri')
    })

    it('says every day and all other hours for an unrestricted catch-all band', () => {
        expect(schedule({ period_type: 'low' })).toBe('all other hours · every day')
    })

    it('says all day for a flat band and keeps its season', () => {
        expect(schedule({ period_type: 'flat' })).toBe('All day · every day')
        expect(schedule({ period_type: 'flat', weekdays: '0', time_from: '07:00', time_to: '08:00', months: '10,11,12,1,2,3' }))
            .toBe('All day · every day · Oct–Mar')
    })

    it('groups non-adjacent weekdays and names a season', () => {
        expect(schedule({ period_type: 'band', time_from: '07:00', time_to: '12:00', weekdays: '0,2,3,6', months: '6,7,8' }))
            .toBe('07:00–12:00 · Mon, Wed–Thu, Sun · Jun–Aug')
    })
})

describe('tariff list narrow markup', () => {
    let container: HTMLDivElement
    let root: ReturnType<typeof createRoot>
    let client: QueryClient
    const onOpenDetail = vi.fn()

    beforeEach(() => {
        container = document.createElement('div')
        document.body.append(container)
        root = createRoot(container)
        client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
        onOpenDetail.mockClear()
    })

    afterEach(() => {
        act(() => root.unmount())
        client.clear()
        container.remove()
    })

    async function renderList(overrides: Partial<TariffVersion> = {}, seriesOverrides: Partial<TariffSeries> = {}) {
        const { TariffCategorySections } = await import('../src/features/tariffs/TariffCategorySections')
        const settings = {
            date_format_short: 'dd.MM.yyyy', date_format_long: 'd MMMM yyyy',
            date_time_format: 'dd.MM.yyyy HH:mm', updated_at: '',
        }
        const version = energyVersion([
            period('ht', { period_type: 'high', price_chf_per_kwh: '0.28000', time_from: '07:00', time_to: '21:00', weekdays: '0,1,2,3,4' }),
            period('nt', { period_type: 'low', price_chf_per_kwh: '0.18000', time_from: '21:00', time_to: '07:00' }),
        ], overrides)
        const series = energySeries({ versions: [version], active_version_id: 'v1', ...seriesOverrides })
        await act(async () => {
            root.render(createElement(
                QueryClientProvider,
                { client },
                createElement(TariffCategorySections, {
                    rows: [{ series, version }],
                    kind: 'current',
                    settings,
                    selected: null,
                    onOpenDetail,
                }),
            ))
        })
    }

    it('shows a missing fee alone in narrow and wide layouts', async () => {
        await renderList({ periods: [], fixed_price_chf: null }, { billing_mode: 'monthly_fee' })
        expect(container.querySelector('.tariff-table-band-price')?.textContent).toBe('—')
        expect(container.querySelector('tbody td.numeric div')?.textContent).toBe('—')
        expect(container.querySelector('tbody .tariff-table-unit')?.textContent).toBe('')
    })

    it('keeps CHF in the narrow per-band markup and a tooltip on the validity', async () => {
        await renderList()
        const bands = container.querySelectorAll('.tariff-table-band-price')
        expect(bands.length).toBe(2)
        expect(bands[0].textContent).toBe('CHF 0.280 per kWh')
        expect(container.querySelector('tbody td.numeric div')?.textContent).toBe('0.280')
        const valid = container.querySelector('.tariff-table-valid span[title]')
        expect(valid?.getAttribute('title')).toContain('01.01.2020')
    })

    it('opens once from the button and once from the row', async () => {
        await renderList({}, { active_version_id: 'stale-version' })
        const button = container.querySelector('button.tariff-select') as HTMLButtonElement
        expect(button.getAttribute('aria-expanded')).toBe('false')
        await act(async () => { button.click() })
        expect(onOpenDetail).toHaveBeenCalledTimes(1)
        expect(onOpenDetail).toHaveBeenLastCalledWith(expect.anything(), 'v1')
        const row = container.querySelector('tbody tr') as HTMLTableRowElement
        await act(async () => {
            row.dispatchEvent(new MouseEvent('click', { bubbles: true }))
        })
        expect(onOpenDetail).toHaveBeenCalledTimes(2)
        expect(onOpenDetail).toHaveBeenLastCalledWith(expect.anything(), 'v1')
    })

    it('visibly qualifies a partial percentage base and retains its pricing explanation', async () => {
        await renderList({
            periods: [period('p1', { percentage: '60' })],
            percentage_base_summary: {
                price_chf_per_kwh: '0.295', dynamic_status: 'partial', reference_date: '2026-06-15',
            },
        }, { billing_mode: 'percentage_of_energy' })
        const band = container.querySelector('.tariff-table-band')!
        expect(band.textContent).toContain('incomplete base average')
        expect(band.textContent).toContain('≈ CHF 0.177')
        expect(band.getAttribute('title')).toContain('60\u00a0% of the active grid tariff (CHF 0.295/kWh) = CHF 0.177/kWh')
        expect(band.getAttribute('title')).toContain('only the intervals available')
        const cell = band.closest('td')!
        expect(container.querySelector(`#${cell.getAttribute('headers')}`)?.textContent).toContain('pages.tariffs.rateCard.price')
    })

    it('does not mark a complete percentage base as incomplete', async () => {
        await renderList({
            periods: [period('p1', { percentage: '60' })],
            percentage_base_summary: {
                price_chf_per_kwh: '0.295', dynamic_status: 'complete', reference_date: '2026-06-15',
            },
        }, { billing_mode: 'percentage_of_energy' })
        expect(container.querySelector('.tariff-table-band')!.textContent).not.toContain('incomplete base average')
    })
})

describe('averagePrice', () => {
    it('rounds an average to three decimals without a negative zero', () => {
        expect(averagePrice('0.00790')).toBe('0.008')
        expect(averagePrice('0.00000')).toBe('0.000')
        expect(averagePrice('-0.00040')).toBe('0.000')
        expect(averagePrice('-0.00060')).toBe('−0.001')
    })
})

describe('dynamicPriceLabel', () => {
    const summary = {
        status: 'complete' as const, average_chf_per_kwh: '0.00790', reference_from: '2027-01-01',
        reference_to: '2027-03-31', quarter: '2027-Q1', premium_chf_per_kwh: '0.01790',
    }

    it('states a floor tariff\'s minimum as a floor', () => {
        expect(dynamicPriceLabel({
            dynamic_source: 's1', feed_in_pricing_mode: 'floor', minimum_price_chf_per_kwh: '0.08000',
            dynamic_price_summary: { ...summary, quarter: null, premium_chf_per_kwh: null, average_chf_per_kwh: '0.12300' },
        }, t)).toBe('Avg CHF 0.123/kWh · min. CHF 0.080/kWh')
    })

    it('states a premium tariff\'s quarter and formula with its minimum', () => {
        expect(dynamicPriceLabel({
            dynamic_source: 's1', feed_in_pricing_mode: 'statutory_premium', minimum_price_chf_per_kwh: '0.06000',
            dynamic_price_summary: summary,
        }, t)).toBe('Q1 2027: avg CHF 0.008/kWh · market price + max(0, CHF 0.060/kWh − reference market price of the quarter)')
    })

    it('keeps the formula while no quarter is published', () => {
        expect(dynamicPriceLabel({
            dynamic_source: 's1', feed_in_pricing_mode: 'statutory_premium', minimum_price_chf_per_kwh: '0.06000',
            dynamic_price_summary: {
                status: 'unavailable', average_chf_per_kwh: null, reference_from: null, reference_to: null,
                quarter: null, premium_chf_per_kwh: null,
            },
        }, t)).toBe('price unavailable · market price + max(0, CHF 0.060/kWh − reference market price of the quarter)')
    })
})

describe('stored per-kWh price labels', () => {
    it('shows three to five decimals, a zero as a price and a missing price as a dash', () => {
        expect(['0.29500', '0.29455', '0', null, ' ', 'invalid'].map(price => kwhPriceLabel(price, t)))
            .toEqual(['CHF 0.295/kWh', 'CHF 0.29455/kWh', 'CHF 0.000/kWh', '—', '—', '—'])
    })
    it('places the prefix on the first valid band, including a negative price', () => {
        const bands = [' ', 'bad', '-0.08455'].map(price_chf_per_kwh => period('flat', { price_chf_per_kwh }))
        expect(formatBandPrices(bands, t)).toBe('— / — / CHF −0.08455/kWh')
    })
    it('joins band prices under one unit and names a version without bands', () => {
        const bands = ['0.08000', '', '0.08455'].map(price_chf_per_kwh => period('flat', { price_chf_per_kwh }))
        expect(formatBandPrices(bands, t)).toBe('CHF 0.080 / — / 0.08455/kWh')
        expect(formatBandPrices([], t)).toBe('No price bands yet.')
    })
})
