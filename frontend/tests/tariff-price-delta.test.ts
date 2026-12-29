import { describe, expect, it } from 'vitest'
import { deltaSummary, versionDeltas } from '../src/features/tariffs/priceDelta'
import type { TariffPeriod, TariffSeries, TariffVersion } from '../src/types/api'

const band = (id: string, price: string, overrides: Partial<TariffPeriod> = {}) => ({
    id, tariff: 'v', period_type: 'high', label: '', price_chf_per_kwh: price, percentage: null,
    time_from: '07:00', time_to: '21:00', weekdays: '', months: '', ...overrides,
}) as TariffPeriod
const version = (periods: TariffPeriod[], overrides: Partial<TariffVersion> = {}) =>
    ({ id: 'v', periods, dynamic_source: null, fixed_price_chf: null, ...overrides }) as unknown as TariffVersion
const series = (billing_mode: string) => ({ billing_mode }) as unknown as TariffSeries

describe('versionDeltas', () => {
    it('compares against a real zero fee but skips missing or malformed prices', () => {
        const fee = (fixed_price_chf: string | null) => version([], { fixed_price_chf })
        const monthly = series('monthly_fee')
        expect(versionDeltas(monthly, fee(null), fee('10.00')).version).toBeNull()
        expect(versionDeltas(monthly, fee('10.00'), fee(' ')).version).toBeNull()
        expect(versionDeltas(monthly, fee('0'), fee('10.00')).version?.diff).toBe(10)
        expect(versionDeltas(series('energy'), version([band('a', 'bad')]), version([band('b', '0.2')])).bands.size).toBe(0)
    })

    it('matches flat prices by season even with legacy hours, unless the old price is ambiguous', () => {
        const old = band('old', '0.20', { period_type: 'flat', weekdays: '0', months: '1' })
        const next = version([band('new', '0.30', { period_type: 'flat', time_from: null, time_to: null, months: '1' })])
        const change = (...periods: TariffPeriod[]) => versionDeltas(series('energy'), version(periods), next).bands.get('new')
        expect(change(old)?.diff).toBe(0.1)
        expect(change({ ...old, months: '01' })?.diff).toBe(0.1)
        expect(change({ ...old, months: '٠١' })?.diff).toBe(0.1)
        expect(change({ ...old, months: '2' })).toBeUndefined()
        expect(change(old, { ...old, id: 'other', weekdays: '1', months: '01' })).toBeUndefined()
    })

    it.each([['²', ''], ['1,²', '1'], ['13', ''], ['1,,2', '1,2']])(
        'does not compare an unreadable season %s as an annual or partial price',
        (invalid, valid) => {
            const from = version([band('old', '0.20', { period_type: 'flat', months: invalid })])
            const to = version([band('new', '0.30', { period_type: 'flat', months: valid })])
            for (const [before, after] of [[from, to], [to, from]]) {
                expect(versionDeltas(series('energy'), before, after).bands.size).toBe(0)
                expect(deltaSummary(series('energy'), before, after, String)).toBeNull()
            }
        },
    )

    it('omits both comparisons when an annual price overlaps January in either version', () => {
        const annual = band('annual', '0.20', { period_type: 'flat', time_from: '06:00' })
        const january = band('jan', '0.40', { period_type: 'flat', time_from: '09:00', months: '1' })
        const from = version([annual, january])
        const to = version([annual, { ...january, time_from: null, time_to: null, price_chf_per_kwh: '0.30' }])
        // The first matching price rises from 0.20 to 0.30. Comparing the January rows would say −25%.
        expect(versionDeltas(series('energy'), from, to).bands.size).toBe(0)
        expect(deltaSummary(series('energy'), from, to, String)).toBeNull()
        expect(versionDeltas(series('energy'), from, version([to.periods[1]])).bands.size).toBe(0)
        expect(versionDeltas(series('energy'), version([january]), to).bands.size).toBe(0)
    })

    it('compares reordered winter months and leaves unrelated seasons comparable during a partial overlap', () => {
        const winter = band('winter', '0.20', { period_type: 'flat', months: '10,11,12,1,2,3' })
        const summer = band('summer', '0.10', { period_type: 'flat', months: '4,5,6' })
        const to = version([{ ...winter, months: '1,2,3,10,11,12', price_chf_per_kwh: '0.25' }, { ...summer, price_chf_per_kwh: '0.15' }])
        const compare = (...extra: TariffPeriod[]) => versionDeltas(series('energy'), version([winter, summer, ...extra]), to)
        expect(compare().bands.get('winter')?.diff).toBe(0.05)
        expect([...compare({ ...winter, id: 'other', months: '9,10' }).bands.keys()]).toEqual(['summer'])
    })

    it('keeps comparable HT/NT changes without reporting a new time band as unchanged', () => {
        const high = band('high', '0.20')
        const low = band('low', '0.10', { period_type: 'low', time_from: null, time_to: null })
        const from = version([high, low])
        const to = version([{ ...high, price_chf_per_kwh: '0.25' }, low,
            band('early', '0.15', { period_type: 'band', time_from: '05:00', time_to: '07:00' })])
        expect(versionDeltas(series('energy'), from, to).bands.get('high')?.diff).toBe(0.05)
        expect(deltaSummary(series('energy'), from, to, String)).toBeNull()
    })

    it('never reports an ambiguous flat comparison as an unchanged price beside a measurable change', () => {
        const january = band('early', '0.20', { period_type: 'flat', months: '1' })
        const later = { ...january, id: 'late', time_from: '09:00', price_chf_per_kwh: '0.30' }
        const february = { ...january, id: 'feb', months: '2', price_chf_per_kwh: '0.10' }
        const from = version([january, later, february])
        const to = version([january, later, february].map(row => ({
            ...row, id: `next-${row.id}`, price_chf_per_kwh: row.months === '2' ? '0.11' : '0.40',
        })))
        const changes = versionDeltas(series('energy'), from, to)
        expect([...changes.bands.keys()]).toEqual(['next-feb'])
        expect(deltaSummary(series('energy'), from, to, String)).toBeNull()
        expect(deltaSummary(series('energy'), version([january, february]), to, String)).toBeNull()
    })

    it('compares each band with the same band of the earlier version', () => {
        const from = version([band('a', '0.295'), band('b', '0.180', { period_type: 'low', time_from: '21:00', time_to: '07:00' })])
        const to = version([band('c', '0.315'), band('d', '0.180', { period_type: 'low', time_from: '21:00', time_to: '07:00' })])
        const { bands } = versionDeltas(series('energy'), from, to)
        expect(bands.get('c')).toEqual({ diff: 0.02, percent: 6.8, unit: 'price' })
        expect(bands.has('d')).toBe(false)
    })

    it('leaves out a band that is new, and compares percentage points for a percentage tariff', () => {
        const from = version([band('a', '0', { percentage: '60' })])
        const to = version([band('b', '0', { percentage: '65' }), band('c', '0', { percentage: '50', time_from: '00:00', time_to: '06:00' })])
        const { bands } = versionDeltas(series('percentage_of_energy'), from, to)
        expect(bands.get('b')).toEqual({ diff: 5, percent: null, unit: 'points' })
        expect(bands.has('c')).toBe(false)
    })

    it('compares the fixed fee of a flat-fee tariff, and nothing for a dynamic version', () => {
        const fee = (price: string) => version([], { fixed_price_chf: price })
        expect(versionDeltas(series('monthly_fee'), fee('10.00'), fee('12.00')).version).toEqual({ diff: 2, percent: 20, unit: 'chf' })
        expect(versionDeltas(series('monthly_fee'), fee('10.00'), fee('10.00')).version).toBeNull()
        const dynamic = version([], { dynamic_source: 's' as never })
        expect(versionDeltas(series('energy'), dynamic, version([band('a', '0.3')])).bands.size).toBe(0)
    })

    it('summarises the relative change of every price for the overview row', () => {
        const from = version([band('a', '0.200'), band('b', '0.100', { period_type: 'low' })])
        const to = version([band('c', '0.210'), band('d', '0.100', { period_type: 'low' })])
        const points = (diff: number) => `${diff} pts`
        expect(deltaSummary(series('energy'), from, to, points)).toBe('+5\u00a0% / \u00b10')
        expect(deltaSummary(series('energy'), from, from, points)).toBeNull()

        const incomplete = version([band('e', '0.210'), band('f', ' ', { period_type: 'low' })])
        expect(deltaSummary(series('energy'), from, incomplete, points)).toBeNull()
        expect(deltaSummary(series('energy'), incomplete, from, points)).toBeNull()
    })
})
