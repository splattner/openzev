import type { ElcomReference, VseTariffCandidate } from '../../types/api'
import { isSelectable, isValidInYear } from './vseImportSelection'

// Work in thousandths of a Rappen, rounding the annual fee contribution once.
const TOLERANCE = 100 // 0.100 Rp./kWh

export function compareVseSelection(
    reference: ElcomReference, candidates: VseTariffCandidate[], selected: ReadonlySet<string>,
) {
    const start = `${reference.year}-01-01`
    const end = `${reference.year}-12-31`
    const rates = new Map<string, number>()
    let monthly = 0
    let regionalMonthly = 0
    let regionalRates = 0
    let hasRate = false
    let standard = true

    for (const row of candidates) {
        if (row.category === 'metering' || (row.energy_type && row.energy_type !== 'grid')) continue
        const until = row.effective_valid_to ?? row.valid_to
        if (!isValidInYear(row, reference.year) || (until && until < start)) continue

        const regional = row.category === 'levies'
        const rate = row.billing_mode === 'energy'
        if (!isSelectable(row) || !selected.has(row.key)) {
            // Even a fee already imported (and therefore disabled) is absent from this sum.
            if (!regional && row.standard_basegroup && (rate || !row.fixed_price_chf || Number(row.fixed_price_chf))) {
                standard = false
            }
            continue
        }
        if (row.valid_from > start || (until && until < end) || row.dynamic_url) return null
        if (!regional && (!row.standard_basegroup || row.warnings.length)) standard = false

        if (rate) {
            if (!row.unrestricted_rate || row.periods.length !== 1) return null
            const price = row.periods[0].price_chf_per_kwh
            if (!price.trim() || !Number.isFinite(Number(price))) return null
            const amount = Math.round(Number(price) * 100_000)
            hasRate = true
            if (regional) regionalRates += amount
            else if (rates.has(row.category)) return null // Competing energy or grid products.
            else rates.set(row.category, amount)
        } else {
            const price = row.fixed_price_chf
            if (!row.billing_mode.endsWith('monthly_fee') || !price?.trim() || !Number.isFinite(Number(price))) return null
            const amount = Math.round(Number(price) * 100)
            if (regional) regionalMonthly += amount
            else monthly += amount
        }
    }
    if (!hasRate) return null

    const annualise = (rappen: number) => Math.round(rappen * 12 * 1000 / reference.annual_kwh)
    const fees = annualise(monthly + regionalMonthly)
    const energy = rates.get('energy') ?? 0
    const grid = rates.get('grid_fees') ?? 0
    const total = energy + grid + regionalRates + fees
    const benchmark = Math.round(Number(reference.reference_rp_per_kwh) * 1000)
    const levy = Math.round(Number(reference.aidfee_rp_per_kwh) * 1000)

    // Regional fees are normally unticked. Remove them from both sides of the
    // diagnosis while keeping the headline comparison faithful to the selection.
    const coreBenchmark = benchmark - Math.round(Number(reference.charge_rp_per_kwh) * 1000)
    const coreTotal = energy + grid + annualise(monthly)
    const shortfall = coreBenchmark - coreTotal
    const comparable = standard && energy > 0 && grid > 0 && coreBenchmark > annualise(monthly)
    const unitMismatch = comparable && Math.abs(shortfall) > TOLERANCE && [energy, grid, energy + grid].some(amount =>
        [100, 0.01].some(factor => Math.abs(shortfall - amount * (factor - 1)) <= TOLERANCE),
    )
    return {
        total: total / 1000, fees: fees / 1000, benchmark: benchmark / 1000, shortfall: shortfall / 1000,
        coreTotal: coreTotal / 1000, coreBenchmark: coreBenchmark / 1000, comparable, unitMismatch,
        possibleMissingLevy: comparable && !unitMismatch && levy > 0 && shortfall > 0 && Math.abs(shortfall - levy) <= TOLERANCE,
    }
}
