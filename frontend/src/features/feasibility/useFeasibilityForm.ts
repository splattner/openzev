import { z } from '../../lib/zod'
import type { FeasibilityInput, FeasibilityPrefill } from '../../types/api'

export type InternalEnergyPriceMode = 'absolute' | 'percentage_of_retail'
type AnnualProductionMode = 'absolute' | 'from_kwp'
type EnergyInputMode = 'aggregate' | 'participants'

const PARTICIPANT_ENERGY_DECIMALS = 4

type ParticipantFormRow = {
  name: string
  annual_production_kwh: string
  annual_consumption_kwh: string
}

export const emptyParticipantRow: ParticipantFormRow = {
  name: '',
  annual_production_kwh: '0',
  annual_consumption_kwh: '0',
}

// A household can have several participations under one name. Keep their identities
// in response order even when the results table is sorted. These labels stay local.
export function participantResultRows<T extends { name: string }>(participants: T[]) {
  const names = participants.map(row => row.name.trim().replace(/\s+/g, ' '))
  const totals = new Map<string, number>()
  const seen = new Map<string, number>()
  for (const name of names) totals.set(name, (totals.get(name) ?? 0) + 1)
  return participants.map((row, index) => {
    const base = names[index]
    let name = base
    if (totals.get(base) !== 1) {
      // A literal name such as "Flat (1)" belongs to its original row.
      let sequence = seen.get(base) ?? 0
      do {
        sequence += 1
        name = `${base} (${sequence})`
      } while (totals.has(name))
      seen.set(base, sequence)
    }
    return { ...row, name, rowId: `scenario-${index}` }
  })
}

export type FeasibilityFormValues = {
  energy_input_mode: EnergyInputMode
  annual_production_mode: AnnualProductionMode
  annual_production_kwh: string
  pv_kwp: string
  specific_yield_kwh_per_kwp: string
  annual_consumption_kwh: string
  participants: ParticipantFormRow[]
  self_consumption_rate_pct: string
  retail_price_chf_per_kwh: string
  feed_in_price_chf_per_kwh: string
  internal_energy_price_mode: InternalEnergyPriceMode
  internal_energy_price_chf_per_kwh: string
  internal_energy_price_pct_of_retail: string
  annual_opex_chf: string
  capex_chf: string
  horizon_years: string
  discount_rate_pct: string
}

function isNonNegativeNumber(value: string): boolean {
  if (value.trim() === '') return false
  const n = Number(value)
  return Number.isFinite(n) && n >= 0
}

function activePriceField(mode: InternalEnergyPriceMode) {
  return mode === 'absolute' ? 'internal_energy_price_chf_per_kwh' : 'internal_energy_price_pct_of_retail'
}

export function priceRangeError(values: FeasibilityFormValues): 'negativePrice' | 'priceTooHigh' | null {
  const retail = Number(values.retail_price_chf_per_kwh)
  const feedIn = Number(values.feed_in_price_chf_per_kwh)
  if (retail < 0 || feedIn < 0 || Number(values[activePriceField(values.internal_energy_price_mode)]) < 0) {
    return 'negativePrice'
  }
  // A retained percentage can put the derived price over the API limit after rounding.
  const internal = Number(toFixedString(resolveInternalEnergyPriceChf(values), 5))
  return Math.max(retail, feedIn, internal) > 999.99999 ? 'priceTooHigh' : null
}

// Only these fields reach DecimalField as entered. Other values are rounded in the mapper.
const decimalPlaces: Record<string, number> = {
  annual_consumption_kwh: 4,
  retail_price_chf_per_kwh: 5,
  feed_in_price_chf_per_kwh: 5,
  annual_opex_chf: 2,
  capex_chf: 2,
}

export function numberError(name: string, value: string) {
  const n = Number(value)
  if (name === 'horizon_years') {
    return Number.isInteger(n) && n >= 1 && n <= 50 ? null : { key: 'invalidYears' }
  }
  if (name === 'self_consumption_rate_pct' || name === 'discount_rate_pct') {
    return isNonNegativeNumber(value) && n <= 100 ? null : { key: 'invalidPercentage' }
  }
  if (!isNonNegativeNumber(value)) return { key: 'nonNegative' }
  const count = decimalPlaces[name]
  if (count) {
    // DecimalField counts trailing zeros and applies the exponent, e.g. 1e-3.
    const [mantissa, exponent = '0'] = value.toLowerCase().split('e')
    if ((mantissa.split('.')[1]?.length ?? 0) - Number(exponent) > count) {
      return { key: 'maxDecimals', count }
    }
  }
  return null
}

function numberField(name: keyof FeasibilityFormValues) {
  return z.string().refine(value => !numberError(name, value))
}

const participantRowSchema = z.object({
  name: z.string(),
  annual_production_kwh: z.string(),
  annual_consumption_kwh: z.string(),
})

export const feasibilityFormSchema = z.object({
  energy_input_mode: z.enum(['aggregate', 'participants']),
  annual_production_mode: z.enum(['absolute', 'from_kwp']),
  annual_production_kwh: z.string(),
  pv_kwp: z.string(),
  specific_yield_kwh_per_kwp: z.string(),
  annual_consumption_kwh: z.string(),
  participants: z.array(participantRowSchema),
  self_consumption_rate_pct: numberField('self_consumption_rate_pct'),
  retail_price_chf_per_kwh: numberField('retail_price_chf_per_kwh'),
  feed_in_price_chf_per_kwh: numberField('feed_in_price_chf_per_kwh'),
  internal_energy_price_mode: z.enum(['absolute', 'percentage_of_retail']),
  internal_energy_price_chf_per_kwh: z.string(),
  internal_energy_price_pct_of_retail: z.string(),
  annual_opex_chf: numberField('annual_opex_chf'),
  capex_chf: numberField('capex_chf'),
  horizon_years: numberField('horizon_years'),
  discount_rate_pct: numberField('discount_rate_pct'),
}).refine(values => isNonNegativeNumber(values[activePriceField(values.internal_energy_price_mode)]))
  .refine(values => !priceRangeError(values))
  .refine(hasValidEnergyInputs)

function hasValidEnergyInputs(values: FeasibilityFormValues): boolean {
  // Match the payload: until there is a named row the aggregate values still apply.
  const rows = namedParticipants(values)
  if (rows.length) {
    return rows.every(row => isNonNegativeNumber(row.annual_production_kwh) && isNonNegativeNumber(row.annual_consumption_kwh))
  }
  if (numberError('annual_consumption_kwh', values.annual_consumption_kwh)) return false
  return values.annual_production_mode === 'from_kwp'
    ? isNonNegativeNumber(values.pv_kwp) && isNonNegativeNumber(values.specific_yield_kwh_per_kwp)
    : isNonNegativeNumber(values.annual_production_kwh)
}

// Illustrative starting values plus Swiss planning-stage defaults mirroring
// backend/feasibility/defaults.py. Kept in sync manually — these only seed
// the form so it shows a live result immediately; the backend remains the
// single source of truth for the actual calculation.
export const defaultFeasibilityFormValues: FeasibilityFormValues = {
  energy_input_mode: 'aggregate',
  annual_production_mode: 'absolute',
  annual_production_kwh: '10000',
  pv_kwp: '10',
  specific_yield_kwh_per_kwp: '950',
  annual_consumption_kwh: '8000',
  participants: [],
  self_consumption_rate_pct: '50',
  retail_price_chf_per_kwh: '0.32',
  feed_in_price_chf_per_kwh: '0.09',
  internal_energy_price_mode: 'absolute',
  internal_energy_price_chf_per_kwh: '0.20',
  internal_energy_price_pct_of_retail: '62.5',
  annual_opex_chf: '300',
  capex_chf: '2000',
  horizon_years: '20',
  discount_rate_pct: '3',
}

// Round floating-point results to the API field's precision. Extra digits from arithmetic can
// exceed DecimalField.max_digits.
function toFixedString(value: number, decimalPlaces: number): string {
  return value.toFixed(decimalPlaces)
}

// The API expects annual kWh even when the user enters capacity and specific yield.
export function resolveAnnualProductionKwh(values: FeasibilityFormValues): number {
  if (values.annual_production_mode === 'from_kwp') {
    return Number(values.pv_kwp) * Number(values.specific_yield_kwh_per_kwp)
  }
  return Number(values.annual_production_kwh)
}

// The API expects CHF/kWh even when the user enters a percentage of retail.
export function resolveInternalEnergyPriceChf(values: FeasibilityFormValues): number {
  if (values.internal_energy_price_mode === 'percentage_of_retail') {
    return (Number(values.retail_price_chf_per_kwh) * Number(values.internal_energy_price_pct_of_retail)) / 100
  }
  return Number(values.internal_energy_price_chf_per_kwh)
}

function trimNumber(value: number, decimals: number): string {
  return String(Number(value.toFixed(decimals)))
}

// Preserve the effective CHF/kWh price when switching modes. Return null if the current value is
// invalid or the retail price is missing, invalid or non-positive.
export function convertedInternalPriceForMode(
  values: FeasibilityFormValues,
  newMode: InternalEnergyPriceMode,
): { field: 'internal_energy_price_chf_per_kwh' | 'internal_energy_price_pct_of_retail'; value: string } | null {
  if (!values[activePriceField(values.internal_energy_price_mode)].trim()) {
    return { field: activePriceField(newMode), value: '' }
  }
  const retail = Number(values.retail_price_chf_per_kwh)
  if (!Number.isFinite(retail) || retail <= 0) return null

  if (newMode === 'percentage_of_retail') {
    const absolute = Number(values.internal_energy_price_chf_per_kwh)
    if (!Number.isFinite(absolute)) return null
    return { field: 'internal_energy_price_pct_of_retail', value: trimNumber((absolute / retail) * 100, 4) }
  }

  const pct = Number(values.internal_energy_price_pct_of_retail)
  if (!Number.isFinite(pct)) return null
  return { field: 'internal_energy_price_chf_per_kwh', value: trimNumber((retail * pct) / 100, 5) }
}

export function namedParticipants(values: FeasibilityFormValues): ParticipantFormRow[] {
  if (values.energy_input_mode !== 'participants') return []
  return values.participants.filter((row) => row.name.trim() !== '')
}

function serializeParticipantRows(values: FeasibilityFormValues): ParticipantFormRow[] {
  return namedParticipants(values)
    .map((row) => ({
      name: row.name,
      annual_production_kwh: toFixedString(Number(row.annual_production_kwh || '0'), PARTICIPANT_ENERGY_DECIMALS),
      annual_consumption_kwh: toFixedString(Number(row.annual_consumption_kwh || '0'), PARTICIPANT_ENERGY_DECIMALS),
    }))
}

function sumParticipantRows(rows: ParticipantFormRow[]): { production: number; consumption: number } {
  // Sum in units of 0.0001 kWh so the API sees exact decimal row totals.
  const scale = 10 ** PARTICIPANT_ENERGY_DECIMALS
  const sumKwh = (field: 'annual_production_kwh' | 'annual_consumption_kwh') =>
    rows.reduce((sum, row) => sum + Math.round(Number(row[field]) * scale), 0) / scale
  return {
    production: sumKwh('annual_production_kwh'),
    consumption: sumKwh('annual_consumption_kwh'),
  }
}

export function resolveParticipantTotals(values: FeasibilityFormValues) {
  if (!hasValidEnergyInputs(values)) return null
  const rows = serializeParticipantRows(values)
  return rows.length ? sumParticipantRows(rows) : null
}

export function mapFormValuesToPayload(values: FeasibilityFormValues): FeasibilityInput {
  const participants = serializeParticipantRows(values)
  const useParticipants = participants.length > 0
  const participantTotals = sumParticipantRows(participants)

  return {
    // decimal_places below mirror each field's DecimalField in feasibility/serializers.py.
    annual_production_kwh: useParticipants
      ? toFixedString(participantTotals.production, PARTICIPANT_ENERGY_DECIMALS)
      : toFixedString(resolveAnnualProductionKwh(values), 4),
    annual_consumption_kwh: useParticipants
      ? toFixedString(participantTotals.consumption, PARTICIPANT_ENERGY_DECIMALS)
      : values.annual_consumption_kwh,
    self_consumption_rate: toFixedString(Number(values.self_consumption_rate_pct) / 100, 4),
    retail_price_chf_per_kwh: values.retail_price_chf_per_kwh,
    feed_in_price_chf_per_kwh: values.feed_in_price_chf_per_kwh,
    internal_energy_price_chf_per_kwh: toFixedString(resolveInternalEnergyPriceChf(values), 5),
    annual_opex_chf: values.annual_opex_chf,
    capex_chf: values.capex_chf,
    horizon_years: Number(values.horizon_years),
    discount_rate: toFixedString(Number(values.discount_rate_pct) / 100, 4),
    participants,
  }
}

// Switch to participant mode and keep existing values wherever the prefill returns null. Convert
// the self-consumption ratio to a percentage.
export function applyPrefillToFormValues(
  prefill: FeasibilityPrefill,
  current: FeasibilityFormValues,
): FeasibilityFormValues {
  const selfConsumptionPct =
    prefill.self_consumption_rate !== null
      ? String(Number((Number(prefill.self_consumption_rate) * 100).toFixed(2)))
      : current.self_consumption_rate_pct

  return {
    ...current,
    energy_input_mode: 'participants',
    participants: prefill.participants.map((p) => ({
      name: p.name,
      annual_production_kwh: p.annual_production_kwh,
      annual_consumption_kwh: p.annual_consumption_kwh,
    })),
    self_consumption_rate_pct: selfConsumptionPct,
    retail_price_chf_per_kwh: prefill.retail_price_chf_per_kwh ?? current.retail_price_chf_per_kwh,
    feed_in_price_chf_per_kwh: prefill.feed_in_price_chf_per_kwh ?? current.feed_in_price_chf_per_kwh,
    internal_energy_price_mode:
      !prefill.internal_price_requires_input && prefill.internal_energy_price_chf_per_kwh === null ? current.internal_energy_price_mode : 'absolute',
    internal_energy_price_chf_per_kwh:
      prefill.internal_price_requires_input ? '' : prefill.internal_energy_price_chf_per_kwh ?? current.internal_energy_price_chf_per_kwh,
    internal_energy_price_pct_of_retail: prefill.internal_price_requires_input ? '' : current.internal_energy_price_pct_of_retail,
  }
}
