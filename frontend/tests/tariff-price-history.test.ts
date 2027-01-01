import { describe, expect, it } from 'vitest'
import { buildPriceHistory } from '../src/features/tariffs/priceHistory'
import type { TariffPeriod, TariffSeries, TariffVersion } from '../src/types/api'

const TODAY = '2026-07-30'

function ms(day: string): number {
  return Date.parse(`${day}T00:00:00Z`)
}

function period(period_type: TariffPeriod['period_type'], price: string): TariffPeriod {
  return { id: `${period_type}-${price}`, tariff: 't', period_type, price_chf_per_kwh: price }
}

function pctPeriod(
  period_type: TariffPeriod['period_type'],
  percentage: string,
  overrides: Partial<TariffPeriod> = {},
): TariffPeriod {
  return {
    id: `${period_type}-${percentage}`, tariff: 't', period_type,
    price_chf_per_kwh: null, percentage, ...overrides,
  }
}

function version(
  valid_from: string,
  valid_to: string | null,
  overrides: Partial<TariffVersion> = {},
): TariffVersion {
  return {
    id: `v-${valid_from}`,
    zev: 'z',
    name: 'T',
    category: 'energy',
    billing_mode: 'energy',
    energy_type: 'local',
    valid_from,
    valid_to,
    periods: [],
    ...overrides,
  }
}

function series(versions: TariffVersion[], overrides: Partial<TariffSeries> = {}): TariffSeries {
  return {
    zev: 'z',
    name: 'T',
    category: 'energy',
    billing_mode: 'energy',
    energy_type: 'local',
    version_count: versions.length,
    active_version_id: null,
    gaps: [],
    // The API returns newest first; the builder must not depend on that.
    versions: [...versions].reverse(),
    ...overrides,
  }
}

it('prices a percentage tariff from the first high band in API order, not the one the page lists first', () => {
  const grid = series([version('2026-01-01', null, { energy_type: 'grid', periods: [
    { ...period('high', '0.36'), months: '1,2,3,10,11,12' }, { ...period('high', '0.22'), months: '4,5,6,7,8,9' },
  ] })], { energy_type: 'grid' })
  const local = series([version('2026-01-01', null, { billing_mode: 'percentage_of_energy', periods: [pctPeriod('flat', '50')] })],
    { billing_mode: 'percentage_of_energy' })

  expect(buildPriceHistory(local, [grid], TODAY).points[0].values.flat).toBe(0.18)
})

describe('buildPriceHistory — energy tariffs', () => {
  it('emits one boundary per version plus a terminal point for the last step', () => {
    const history = buildPriceHistory(series([
      version('2025-01-01', '2025-12-31', { periods: [period('flat', '0.10000')] }),
      version('2026-01-01', null, { periods: [period('flat', '0.12000')] }),
    ]), [], TODAY)

    expect(history.unit).toBe('chf_per_kwh')
    expect(history.bands).toEqual(['flat'])
    expect(history.points.map((point) => point.date)).toEqual(['2025-01-01', '2026-01-01', TODAY])
    expect(history.points.map((point) => point.values.flat)).toEqual([0.1, 0.12, 0.12])
  })

  it('sorts oldest first even though the API returns newest first', () => {
    const history = buildPriceHistory(series([
      version('2024-01-01', '2024-12-31', { periods: [period('flat', '0.08000')] }),
      version('2025-01-01', '2025-12-31', { periods: [period('flat', '0.10000')] }),
      version('2026-01-01', null, { periods: [period('flat', '0.12000')] }),
    ]), [], TODAY)

    expect(history.points.map((point) => point.values.flat)).toEqual([0.08, 0.1, 0.12, 0.12])
  })

  it('keeps HT and NT as separate bands', () => {
    const history = buildPriceHistory(series([
      version('2025-01-01', '2025-12-31', { periods: [period('high', '0.28000'), period('low', '0.18000')] }),
      version('2026-01-01', null, { periods: [period('high', '0.30000'), period('low', '0.19000')] }),
    ]), [], TODAY)

    expect(history.bands).toEqual(['high', 'low'])
    expect(history.points.map((point) => point.values.high)).toEqual([0.28, 0.3, 0.3])
    expect(history.points.map((point) => point.values.low)).toEqual([0.18, 0.19, 0.19])
  })

  it('orders bands flat, high, low regardless of how the periods arrive', () => {
    const history = buildPriceHistory(series([
      version('2025-01-01', null, {
        periods: [period('low', '0.18000'), period('flat', '0.20000'), period('high', '0.28000')],
      }),
      version('2026-01-01', null, { periods: [period('flat', '0.21000')] }),
    ]), [], TODAY)

    expect(history.bands).toEqual(['flat', 'high', 'low'])
  })

  it('closes a dropped band on the last priced day before the next version', () => {
    const history = buildPriceHistory(series([
      version('2025-01-01', '2025-12-31', { periods: [period('high', '0.28000'), period('low', '0.18000')] }),
      version('2026-01-01', null, { periods: [period('flat', '0.24000')] }),
    ]), [], TODAY)

    expect(history.points[1].date).toBe('2025-12-31')
    expect(history.points.map((point) => point.values.high)).toEqual([0.28, 0.28, null, null])
    expect(history.points.map((point) => point.values.flat)).toEqual([null, null, 0.24, 0.24])
  })

  it('breaks the line across a gap instead of implying the old price continued', () => {
    const history = buildPriceHistory(series([
      version('2026-01-01', '2026-03-31', { periods: [period('flat', '0.10000')] }),
      version('2026-05-01', null, { periods: [period('flat', '0.12000')] }),
    ], { gaps: [{ start: '2026-04-01', end: '2026-04-30' }] }), [], TODAY)

    // The run is closed at its real end date, then a null breaks the line.
    expect(history.points.map((point) => [point.date, point.values.flat])).toEqual([
      ['2026-01-01', 0.1],
      ['2026-03-31', 0.1],
      ['2026-04-01', null],
      ['2026-05-01', 0.12],
      [TODAY, 0.12],
    ])
    expect(history.gaps).toEqual([{ from: ms('2026-04-01'), to: ms('2026-04-30') }])
  })

  it('draws a version before a gap across its whole window, not as a dot', () => {
    // Regression: with connectNulls disabled a chart will not draw a segment
    // *into* a null, so without a closing point at the version's real end a
    // nine-month version collapsed to a single dot on its start date.
    const history = buildPriceHistory(series([
      version('2024-01-01', '2024-09-30', { periods: [period('flat', '0.26000')] }),
      version('2025-01-01', null, { periods: [period('flat', '0.31000')] }),
    ], { gaps: [{ start: '2024-10-01', end: '2024-12-31' }] }), [], TODAY)

    const run = history.points.filter((point) => point.values.flat === 0.26)
    expect(run.map((point) => point.date)).toEqual(['2024-01-01', '2024-09-30'])
  })

  it('keeps the full preceding step when the next price is blank', () => {
    const { points } = buildPriceHistory(series([
      version('2025-01-01', '2025-06-30', { periods: [period('flat', '0.25000')] }),
      version('2025-07-01', '2025-12-31', { periods: [period('flat', ' ')] }),
    ]), [], TODAY)
    expect(points.map(point => [point.date, point.values.flat])).toEqual([
      ['2025-01-01', 0.25], ['2025-06-30', 0.25], ['2025-07-01', null], ['2025-12-31', null],
    ])
  })

  it('adds no redundant point between contiguous versions', () => {
    const history = buildPriceHistory(series([
      version('2025-01-01', '2025-12-31', { periods: [period('flat', '0.10000')] }),
      version('2026-01-01', '2026-12-31', { periods: [period('flat', '0.12000')] }),
    ]), [], TODAY)

    expect(history.points.map((point) => point.date)).toEqual([
      '2025-01-01', '2026-01-01', '2026-12-31',
    ])
  })

  it('does not fabricate a terminal point before a version that starts in the future', () => {
    const history = buildPriceHistory(series([
      version('2026-01-01', '2026-06-30', { periods: [period('flat', '0.10000')] }),
      version('2026-08-01', null, { periods: [period('flat', '0.12000')] }),
    ]), [], TODAY)

    // TODAY is 2026-07-30, before the last version opens, so the timeline must
    // stop at that version rather than doubling back to today.
    expect(history.points[history.points.length - 1].date).toBe('2026-08-01')
    expect(history.points.every((point) => point.t <= ms('2026-08-01'))).toBe(true)
  })

  it('does not break the line when versions are exactly contiguous', () => {
    const history = buildPriceHistory(series([
      version('2026-01-01', '2026-06-30', { periods: [period('flat', '0.10000')] }),
      version('2026-07-01', null, { periods: [period('flat', '0.12000')] }),
    ]), [], TODAY)

    expect(history.points.map((point) => point.values.flat)).toEqual([0.1, 0.12, 0.12])
  })

  it('ends at the last version\'s end date rather than today when the series is retired', () => {
    const history = buildPriceHistory(series([
      version('2024-01-01', '2024-06-30', { periods: [period('flat', '0.10000')] }),
      version('2024-07-01', '2024-12-31', { periods: [period('flat', '0.11000')] }),
    ]), [], TODAY)

    expect(history.points[history.points.length - 1].date).toBe('2024-12-31')
  })

  it.each([0.1, 0])('closes the CHF %s/kWh step before a version without bands', (price) => {
    const history = buildPriceHistory(series([
      version('2025-01-01', '2025-12-31', { periods: [period('flat', price.toFixed(5))] }),
      version('2026-01-01', null, { periods: [] }),
    ]), [], TODAY)

    expect(history.points.map((point) => [point.date, point.values.flat])).toEqual([
      ['2025-01-01', price],
      ['2025-12-31', price],
      ['2026-01-01', null],
      [TODAY, null],
    ])
  })
})

describe('buildPriceHistory — fixed fees', () => {
  it('charts the configured amount in CHF', () => {
    const history = buildPriceHistory(series([
      version('2025-01-01', '2025-12-31', { billing_mode: 'monthly_fee', energy_type: null, fixed_price_chf: '5.00' }),
      version('2026-01-01', null, { billing_mode: 'monthly_fee', energy_type: null, fixed_price_chf: '6.50' }),
    ], { billing_mode: 'monthly_fee', energy_type: null }), [], TODAY)

    expect(history.unit).toBe('chf')
    expect(history.bands).toEqual(['amount'])
    expect(history.derived).toBe(false)
    expect(history.points.map((point) => point.values.amount)).toEqual([5, 6.5, 6.5])
  })

  it('handles a negative amount, which is a credit rather than a charge', () => {
    const history = buildPriceHistory(series([
      version('2025-01-01', '2025-12-31', { billing_mode: 'shared_monthly_fee', energy_type: null, fixed_price_chf: '-100.00' }),
      version('2026-01-01', null, { billing_mode: 'shared_monthly_fee', energy_type: null, fixed_price_chf: '-120.00' }),
    ], { billing_mode: 'shared_monthly_fee', energy_type: null }), [], TODAY)

    expect(history.points.map((point) => point.values.amount)).toEqual([-100, -120, -120])
  })
})

describe('buildPriceHistory — percentage of energy', () => {
  const gridSeries = series([
    version('2025-01-01', '2025-12-31', {
      name: 'Grid', energy_type: 'grid', periods: [period('flat', '0.20000')],
    }),
    version('2026-01-01', null, {
      name: 'Grid', energy_type: 'grid', periods: [period('flat', '0.30000')],
    }),
  ], { name: 'Grid', energy_type: 'grid' })

  // A single flat band (§8.5): the pre-band shape, migrated from a bare
  // `percentage` field. It keys the same 'flat' band an energy tariff with
  // one band would, not the old single 'effective' key — bands are told
  // apart exactly as an energy tariff's are (§5.7).
  const pctSeries = series([
    version('2025-01-01', null, {
      name: 'Local', billing_mode: 'percentage_of_energy', periods: [pctPeriod('flat', '50.00')],
    }),
  ], { name: 'Local', billing_mode: 'percentage_of_energy', version_count: 1 })

  it('derives the effective price from the grid tariffs in force at the time', () => {
    const history = buildPriceHistory(pctSeries, [pctSeries, gridSeries], TODAY)

    expect(history.unit).toBe('chf_per_kwh')
    expect(history.bands).toEqual(['flat'])
    expect(history.derived).toBe(true)
    expect(history.points.map((point) => [point.date, point.values.flat])).toEqual([
      ['2025-01-01', 0.1],
      ['2026-01-01', 0.15],
      [TODAY, 0.15],
    ])
  })

  it('steps when the grid price changes even though the percentage never did', () => {
    const history = buildPriceHistory(pctSeries, [pctSeries, gridSeries], TODAY)
    const values = history.points.map((point) => point.values.flat)

    expect(new Set(values).size).toBeGreaterThan(1)
  })

  it('sums several simultaneous grid tariffs, as the engine does', () => {
    const secondGrid = series([
      version('2025-01-01', null, {
        name: 'Netznutzung', energy_type: 'grid', periods: [period('flat', '0.10000')],
      }),
    ], { name: 'Netznutzung', energy_type: 'grid', version_count: 1 })

    const history = buildPriceHistory(pctSeries, [pctSeries, gridSeries, secondGrid], TODAY)

    // 2025: (0.20 + 0.10) x 50% = 0.15
    expect(history.points[0].values.flat).toBe(0.15)
  })

  it('prefers the flat band, then HT, when a grid version has several', () => {
    const htNtGrid = series([
      version('2025-01-01', null, {
        name: 'Grid', energy_type: 'grid',
        periods: [period('high', '0.28000'), period('low', '0.18000')],
      }),
    ], { name: 'Grid', energy_type: 'grid', version_count: 1 })

    const history = buildPriceHistory(pctSeries, [pctSeries, htNtGrid], TODAY)

    // HT is used when no flat band exists: 0.28 x 50% = 0.14
    expect(history.points[0].values.flat).toBe(0.14)
  })

  it('withholds a derived rate when one active grid price is invalid, but counts a real zero', () => {
    const other = (price: string) => series([
      version('2025-01-01', null, { energy_type: 'grid', periods: [period('flat', price)] }),
    ], { energy_type: 'grid' })
    const first = (price: string) => buildPriceHistory(pctSeries, [gridSeries, other(price)], TODAY).points[0]
    expect(first('bad').values.flat).toBeNull()
    expect(first('0').values.flat).toBe(0.1)
  })

  it('keeps both high windows and the warning regardless of their order', () => {
    const morning = pctPeriod('high', '0', { time_from: '00:00', time_to: '12:00' })
    const afternoon = pctPeriod('high', '50', { time_from: '12:00', time_to: '00:00' })
    const variable = series([version('2026-01-01', null, {
      energy_type: 'grid', dynamic_source: 'spot',
    })], { energy_type: 'grid' })
    for (const periods of [[morning, afternoon], [afternoon, morning]]) {
      const shares = series([version('2026-01-01', null, {
        billing_mode: 'percentage_of_energy', periods,
      })], { billing_mode: 'percentage_of_energy' })
      for (const grids of [[], [variable]]) {
        const history = buildPriceHistory(shares, grids, TODAY)
        const byWindow = history.bands.map(key => [history.windows?.[key]?.time_from, history.points[0].values[key]])
        expect(Object.fromEntries(byWindow)).toEqual({ '00:00': 0, '12:00': null })
        expect(history.points[0].unpriced?.map(key => history.windows?.[key]?.time_from)).toEqual(['12:00'])
        expect(history.gaps).toEqual([{ from: ms('2026-01-01'), to: ms(TODAY), reason: grids.length ? 'dynamic' : 'missing' }])
      }
    }
  })

  it('leaves a gap when there is no priced grid tariff in this community', () => {
    const empty = series([version('2025-01-01', null, { energy_type: 'grid' })], { energy_type: 'grid' })
    const other = { ...gridSeries, zev: 'other' }
    const history = buildPriceHistory(pctSeries, [pctSeries, empty, other], TODAY)

    expect(history.points.map(p => p.values.flat)).toEqual([null, null])
    expect(history.points.every(p => p.unavailable === 'missing')).toBe(true)
    expect(history.gaps).toEqual([{ from: ms('2025-01-01'), to: ms(TODAY), reason: 'missing' }])
  })

  it('preserves an explicitly priced zero and a zero percentage without shading', () => {
    const free = series([version('2025-01-01', null, {
      energy_type: 'grid', periods: [period('flat', '0.00000')],
    })], { energy_type: 'grid' })
    const zeroShare = series([version('2025-01-01', null, {
      billing_mode: 'percentage_of_energy', periods: [pctPeriod('flat', '0.00')],
    })], { billing_mode: 'percentage_of_energy' })

    for (const history of [buildPriceHistory(pctSeries, [free], TODAY), buildPriceHistory(zeroShare, [], TODAY)]) {
      expect(history.points.map(p => p.values.flat)).toEqual([0, 0])
      expect(history.gaps).toEqual([])
    }
  })

  it('withholds nonzero percentages for dynamic and mixed bases despite a dated average', () => {
    const variable = series([version('2025-01-01', null, {
      energy_type: 'grid', dynamic_source: 'source', dynamic_price_summary: {
        status: 'complete', average_chf_per_kwh: '0.12', reference_from: '2026-07-01', reference_to: TODAY,
        quarter: null, premium_chf_per_kwh: null,
      },
    })], { energy_type: 'grid' })
    const mixed = series([version('2025-01-01', null, {
      billing_mode: 'percentage_of_energy', energy_type: 'feed_in',
      periods: [pctPeriod('high', '50.00'), pctPeriod('low', '0.00')],
    })], { billing_mode: 'percentage_of_energy', energy_type: 'feed_in' })

    const invalid = series([version('2025-01-01', null, {
      energy_type: 'grid', periods: [{ ...period('flat', '0'), price_chf_per_kwh: null }],
    })], { energy_type: 'grid' })
    for (const grids of [[variable], [gridSeries, variable], [variable, gridSeries], [invalid, variable], [variable, invalid]]) {
      const history = buildPriceHistory(mixed, grids, TODAY)
      expect(history.points.every(p => p.unavailable === 'dynamic')).toBe(true)
      expect(history.points.every(p => p.values.high === null && p.values.low === 0)).toBe(true)
      expect(history.gaps[0].from).toBe(ms('2025-01-01'))
    }
  })

  it('stops seasonal pricing at today for a version with the open-end placeholder', () => {
    const seasonal = series([version('2026-01-01', '9999-12-31', {
      billing_mode: 'percentage_of_energy', periods: [
        pctPeriod('flat', '50', { months: '1,2,3,10,11,12' }),
        pctPeriod('flat', '0', { months: '4,5,6,7,8,9' }),
      ],
    })], { billing_mode: 'percentage_of_energy' })

    const history = buildPriceHistory(seasonal, [], TODAY)
    expect(history.points.map(p => [p.date, p.values.flat])).toEqual([
      ['2026-01-01', null], ['2026-04-01', 0], [TODAY, 0],
    ])
    expect(history.gaps).toEqual([{ from: ms('2026-01-01'), to: ms('2026-03-31'), reason: 'missing' }])
  })

  it('closes a priced step before a dynamic version and resumes at the next static version', () => {
    const grid = series([
      version('2025-01-01', '2025-04-30', { energy_type: 'grid', periods: [period('flat', '0.20')] }),
      version('2025-05-01', '2025-12-31', { energy_type: 'grid', dynamic_source: 'source' }),
      version('2026-01-01', null, { energy_type: 'grid', periods: [period('flat', '-0.10')] }),
    ], { energy_type: 'grid' })

    const history = buildPriceHistory(pctSeries, [grid], TODAY)
    expect(history.points.map(p => [p.date, p.values.flat])).toEqual([
      ['2025-01-01', 0.1], ['2025-04-30', 0.1], ['2025-05-01', null], ['2026-01-01', -0.05], [TODAY, -0.05],
    ])
    expect(history.gaps).toEqual([{ from: ms('2025-05-01'), to: ms('2025-12-31'), reason: 'dynamic' }])
  })

  it('shades a grid-tariff gap and breaks the line', () => {
    const gappyGrid = series([
      version('2025-01-01', '2025-06-30', {
        name: 'Grid', energy_type: 'grid', periods: [period('flat', '0.20000')],
      }),
      version('2025-09-01', null, {
        name: 'Grid', energy_type: 'grid', periods: [period('flat', '0.30000')],
      }),
    ], { name: 'Grid', energy_type: 'grid' })

    const history = buildPriceHistory(pctSeries, [pctSeries, gappyGrid], TODAY)
    const missingPoint = history.points.find((point) => point.values.flat === null)

    expect(missingPoint?.date).toBe('2025-07-01')
    expect(history.gaps.some((gap) => gap.from === ms('2025-07-01'))).toBe(true)
  })

  it('has no bands, rendered as a single gap line, when none are configured yet', () => {
    const bandless = series([
      version('2025-01-01', null, {
        name: 'Local', billing_mode: 'percentage_of_energy', periods: [],
      }),
    ], { name: 'Local', billing_mode: 'percentage_of_energy', version_count: 1 })

    const history = buildPriceHistory(bandless, [bandless, gridSeries], TODAY)

    expect(history.bands).toEqual(['effective'])
    expect(history.points.every((point) => point.values.effective === null)).toBe(true)
  })

  it('plots one line per band, at the same rules a multi-band energy tariff uses', () => {
    // 60% for 10:00-16:00 and 90% otherwise (the manual test scenario from
    // the spec) is two HT/NT-shaped bands, not one — the window itself is not
    // asserted here, only that each band gets its own derived line.
    const twoBandSeries = series([
      version('2025-01-01', null, {
        name: 'Local', billing_mode: 'percentage_of_energy',
        periods: [
          pctPeriod('high', '90.00', { time_from: '10:00', time_to: '16:00' }),
          pctPeriod('low', '60.00', { time_from: '16:00', time_to: '23:59:59' }),
        ],
      }),
    ], { name: 'Local', billing_mode: 'percentage_of_energy', version_count: 1 })

    const history = buildPriceHistory(twoBandSeries, [twoBandSeries, gridSeries], TODAY)

    expect(history.bands).toEqual(['high', 'low'])
    // 2025 grid base is 0.20: 90% -> 0.18, 60% -> 0.12.
    expect(history.points[0].values.high).toBe(0.18)
    expect(history.points[0].values.low).toBe(0.12)
  })

  it('keys three or more bands positionally, exactly like an energy tariff', () => {
    const threeBandSeries = series([
      version('2025-01-01', null, {
        name: 'Local', billing_mode: 'percentage_of_energy',
        periods: [
          pctPeriod('band', '90.00', { time_from: '06:00', time_to: '10:00' }),
          pctPeriod('band', '60.00', { time_from: '10:00', time_to: '18:00' }),
          pctPeriod('band', '95.00', { time_from: '18:00', time_to: '23:59:59' }),
        ],
      }),
    ], { name: 'Local', billing_mode: 'percentage_of_energy', version_count: 1 })

    const history = buildPriceHistory(threeBandSeries, [threeBandSeries, gridSeries], TODAY)

    expect(history.bands).toEqual(['band-0', 'band-1', 'band-2'])
    expect(history.points[0].values['band-0']).toBe(0.18)
    expect(history.points[0].values['band-1']).toBe(0.12)
    expect(history.points[0].values['band-2']).toBe(0.19)
  })
})

it('keeps five-place monthly demand rates out of the fixed-amount series', () => {
  const row = version('2026-01-01', null, {
    billing_mode: 'demand', category: 'grid_fees', price_chf_per_kw: '7.01234', fixed_price_chf: null,
  })
  const history = buildPriceHistory(series([row], { billing_mode: 'demand', category: 'grid_fees' }), [], TODAY)
  expect(history.unit).toBe('chf_per_kw_month')
  expect(history.points[0].values.amount).toBe(7.01234)
})
