import { describe, expect, it } from 'vitest'
import {
  applyPrefillToFormValues,
  convertedInternalPriceForMode,
  defaultFeasibilityFormValues,
  feasibilityFormSchema,
  mapFormValuesToPayload,
  participantResultRows,
  priceRangeError,
  resolveAnnualProductionKwh,
  resolveInternalEnergyPriceChf,
  resolveParticipantTotals,
  type FeasibilityFormValues,
} from '../src/features/feasibility/useFeasibilityForm'
import type { FeasibilityPrefill } from '../src/types/api'

describe('feasibility form mapping', () => {
  it('keeps same-name results distinct in the table and chart without changing submitted names', () => {
    const rows = [{ name: 'Ben' }, { name: 'Anna' }, { name: 'Ben' }]
    const results = participantResultRows(rows)
    expect(results.map(row => row.name)).toEqual(['Ben (1)', 'Anna', 'Ben (2)'])
    expect(new Set(results.map(row => row.rowId)).size).toBe(3)
    expect(rows[0].name).toBe('Ben')
  })

  it('reserves literal participant names before assigning suffixes in response order', () => {
    const rows = ['Flat', 'Flat  (1)', 'Flat', 'Flat (3)', ' Flat '].map(name => ({ name }))
    expect(participantResultRows(rows).map(row => row.name)).toEqual([
      'Flat (2)', 'Flat (1)', 'Flat (4)', 'Flat (3)', 'Flat (5)',
    ])
  })

  it('validates only the energy inputs used in the payload, including the unnamed-row fallback', () => {
    const values: FeasibilityFormValues = { ...defaultFeasibilityFormValues, annual_production_kwh: '' }
    expect(feasibilityFormSchema.safeParse(values).success).toBe(false)
    expect(feasibilityFormSchema.safeParse({ ...values, annual_production_mode: 'from_kwp' }).success).toBe(true)
    const row = { name: 'A', annual_production_kwh: '300', annual_consumption_kwh: '200' }
    const byPerson = { ...values, energy_input_mode: 'participants', participants: [row] }
    expect(feasibilityFormSchema.safeParse(byPerson).success).toBe(true)
    expect(feasibilityFormSchema.safeParse({ ...byPerson, participants: [{ ...row, name: ' ' }] }).success).toBe(false)
    const invalidRow = { ...row, annual_consumption_kwh: '-1' }
    expect(feasibilityFormSchema.safeParse({ ...byPerson, participants: [invalidRow] }).success).toBe(false)
    expect(feasibilityFormSchema.safeParse({ ...defaultFeasibilityFormValues, participants: [invalidRow] }).success).toBe(true)
  })

  it.each([
    ['annual_consumption_kwh', '8000.12345'],
    ['annual_opex_chf', '300.123'],
    ['capex_chf', '1e-3'],
    ['retail_price_chf_per_kwh', '0.123456'],
    ['feed_in_price_chf_per_kwh', '0.100000'],
  ])('rejects excess precision for %s before submitting', (field, value) => {
    expect(feasibilityFormSchema.safeParse({ ...defaultFeasibilityFormValues, [field]: value }).success).toBe(false)
  })

  it('keeps a blank internal price distinct from zero when switching units', () => {
    const blank = { ...defaultFeasibilityFormValues, internal_energy_price_chf_per_kwh: '' }
    expect(convertedInternalPriceForMode(blank, 'percentage_of_retail')?.value).toBe('')
    expect(convertedInternalPriceForMode({ ...blank, internal_energy_price_chf_per_kwh: '0' }, 'percentage_of_retail')?.value).toBe('0')
  })

  it('maps default form values into a payload matching the backend defaults', () => {
    const payload = mapFormValuesToPayload(defaultFeasibilityFormValues)

    expect(payload.annual_production_kwh).toBe('10000.0000')
    expect(payload.annual_consumption_kwh).toBe('8000')
    expect(payload.self_consumption_rate).toBe('0.5000')
    expect(payload.internal_energy_price_chf_per_kwh).toBe('0.20000')
    expect(payload.discount_rate).toBe('0.0300')
    expect(payload.horizon_years).toBe(20)
  })

  describe('regression: JS float arithmetic must not overflow DecimalField precision', () => {
    // 0.35 * 45 / 100 === 0.15749999999999997 in plain JS float math — 17
    // digits, which blew past the backend's max_digits=8 on
    // internal_energy_price_chf_per_kwh and 400'd with "Ensure that there
    // are no more than 8 digits in total."
    const values: FeasibilityFormValues = {
      ...defaultFeasibilityFormValues,
      internal_energy_price_mode: 'percentage_of_retail',
      retail_price_chf_per_kwh: '0.35',
      internal_energy_price_pct_of_retail: '45',
    }

    it('resolves to a float artifact internally', () => {
      // Documents *why* the fix is needed — this is the raw, unrounded value.
      expect(resolveInternalEnergyPriceChf(values)).toBe(0.15749999999999997)
    })

    it('but the payload sent to the API is rounded to the field\'s decimal_places', () => {
      const payload = mapFormValuesToPayload(values)
      expect(payload.internal_energy_price_chf_per_kwh).toBe('0.15750')
      // Never more than 8 total digits (max_digits=8) for this field.
      expect(payload.internal_energy_price_chf_per_kwh.replace(/[.-]/g, '').length).toBeLessThanOrEqual(8)
    })

    it('also rounds self_consumption_rate and discount_rate cleanly', () => {
      const payload = mapFormValuesToPayload({
        ...defaultFeasibilityFormValues,
        self_consumption_rate_pct: '33.333',
        discount_rate_pct: '3.7',
      })
      expect(payload.self_consumption_rate).toBe('0.3333')
      expect(payload.discount_rate).toBe('0.0370')
    })

    it('also rounds annual_production_kwh when derived from kWp x specific yield', () => {
      const payload = mapFormValuesToPayload({
        ...defaultFeasibilityFormValues,
        annual_production_mode: 'from_kwp',
        pv_kwp: '15.7',
        specific_yield_kwh_per_kwp: '1013',
      })
      // 15.7 * 1013 happens to be exact here, but the point is the string is
      // always fixed to 4 decimal places, never a raw float artifact.
      expect(payload.annual_production_kwh).toBe(resolveAnnualProductionKwh({
        ...defaultFeasibilityFormValues,
        annual_production_mode: 'from_kwp',
        pv_kwp: '15.7',
        specific_yield_kwh_per_kwp: '1013',
      }).toFixed(4))
    })
  })

  describe('convertedInternalPriceForMode', () => {
    it('converts an absolute price into the equivalent percentage of retail', () => {
      const values: FeasibilityFormValues = {
        ...defaultFeasibilityFormValues,
        retail_price_chf_per_kwh: '0.32',
        internal_energy_price_chf_per_kwh: '0.20',
      }
      // 0.20 / 0.32 = 62.5%
      expect(convertedInternalPriceForMode(values, 'percentage_of_retail')).toEqual({
        field: 'internal_energy_price_pct_of_retail',
        value: '62.5',
      })
    })

    it('converts a percentage of retail back into the equivalent absolute price', () => {
      const values: FeasibilityFormValues = {
        ...defaultFeasibilityFormValues,
        retail_price_chf_per_kwh: '0.32',
        internal_energy_price_pct_of_retail: '62.5',
      }
      // 0.32 * 62.5% = 0.20
      expect(convertedInternalPriceForMode(values, 'absolute')).toEqual({
        field: 'internal_energy_price_chf_per_kwh',
        value: '0.2',
      })
    })

    it('round-trips through the all-in retail without drifting', () => {
      const base: FeasibilityFormValues = {
        ...defaultFeasibilityFormValues,
        retail_price_chf_per_kwh: '0.348',
        internal_energy_price_chf_per_kwh: '0.18',
      }
      const toPct = convertedInternalPriceForMode(base, 'percentage_of_retail')!
      expect(toPct.value).toBe('51.7241')
      const backToAbs = convertedInternalPriceForMode(
        { ...base, internal_energy_price_pct_of_retail: toPct.value },
        'absolute',
      )!
      expect(backToAbs.value).toBe('0.18')
    })

    it('returns null when retail is not a positive number to convert against', () => {
      const values: FeasibilityFormValues = { ...defaultFeasibilityFormValues, retail_price_chf_per_kwh: '0' }
      expect(convertedInternalPriceForMode(values, 'percentage_of_retail')).toBeNull()
      expect(convertedInternalPriceForMode({ ...values, retail_price_chf_per_kwh: '' }, 'absolute')).toBeNull()
    })
  })

  describe('multi-participant mode', () => {
    const participantValues: FeasibilityFormValues = {
      ...defaultFeasibilityFormValues,
      energy_input_mode: 'participants',
      participants: [
        { name: 'Producer A', annual_production_kwh: '6000', annual_consumption_kwh: '0' },
        { name: 'Producer B', annual_production_kwh: '4000', annual_consumption_kwh: '0' },
        { name: 'Consumer C', annual_production_kwh: '0', annual_consumption_kwh: '5000' },
        { name: '', annual_production_kwh: '999', annual_consumption_kwh: '999' }, // mid-edit, no name yet
      ],
    }

    it('sums the named rows into the aggregate totals, dropping unnamed rows', () => {
      expect(resolveParticipantTotals(participantValues)).toEqual({ production: 10000, consumption: 5000 })
    })

    it('sends the aggregate totals and only the named rows in the payload', () => {
      const payload = mapFormValuesToPayload(participantValues)
      expect(payload.annual_production_kwh).toBe('10000.0000')
      expect(payload.annual_consumption_kwh).toBe('5000.0000')
      expect(payload.participants).toEqual([
        { name: 'Producer A', annual_production_kwh: '6000.0000', annual_consumption_kwh: '0.0000' },
        { name: 'Producer B', annual_production_kwh: '4000.0000', annual_consumption_kwh: '0.0000' },
        { name: 'Consumer C', annual_production_kwh: '0.0000', annual_consumption_kwh: '5000.0000' },
      ])
    })

    it('sums the same four-decimal row values that it sends to the API', () => {
      const values: FeasibilityFormValues = {
        ...participantValues,
        participants: [
          { name: 'A', annual_production_kwh: '1.23456', annual_consumption_kwh: '2.34564' },
          { name: 'B', annual_production_kwh: '1.23456', annual_consumption_kwh: '2.34564' },
        ],
      }
      const payload = mapFormValuesToPayload(values)

      expect(payload.participants).toEqual([
        { name: 'A', annual_production_kwh: '1.2346', annual_consumption_kwh: '2.3456' },
        { name: 'B', annual_production_kwh: '1.2346', annual_consumption_kwh: '2.3456' },
      ])
      expect(payload.annual_production_kwh).toBe('2.4692')
      expect(payload.annual_consumption_kwh).toBe('4.6912')
      expect(resolveParticipantTotals(values)).toEqual({ production: 2.4692, consumption: 4.6912 })
    })

    it('falls back to the aggregate fields when no rows are named yet', () => {
      const values: FeasibilityFormValues = {
        ...defaultFeasibilityFormValues,
        energy_input_mode: 'participants',
        participants: [{ name: '', annual_production_kwh: '999', annual_consumption_kwh: '999' }],
      }
      expect(resolveParticipantTotals(values)).toBeNull()
      const payload = mapFormValuesToPayload(values)
      expect(payload.annual_production_kwh).toBe(
        resolveAnnualProductionKwh(defaultFeasibilityFormValues).toFixed(4),
      )
      expect(payload.participants).toEqual([])
    })

    it('ignores participant rows when energy_input_mode is aggregate', () => {
      const payload = mapFormValuesToPayload({ ...participantValues, energy_input_mode: 'aggregate' })
      expect(payload.participants).toEqual([])
      expect(payload.annual_production_kwh).toBe(resolveAnnualProductionKwh(defaultFeasibilityFormValues).toFixed(4))
    })
  })

  describe('applyPrefillToFormValues', () => {
    const prefill: FeasibilityPrefill = {
      participants: [
        { name: 'Alice', annual_production_kwh: '3200', annual_consumption_kwh: '4100', has_metering_data: true },
        { name: 'Bob', annual_production_kwh: '0', annual_consumption_kwh: '4500', has_metering_data: false },
      ],
      self_consumption_rate: '0.5833',
      retail_price_chf_per_kwh: '0.31000',
      feed_in_price_chf_per_kwh: null,
      internal_energy_price_chf_per_kwh: '0.18000',
      internal_price_requires_input: false,
    }

    it('clears both prior price choices until a manager supplies a planning estimate', () => {
      const values = applyPrefillToFormValues(
        { ...prefill, internal_energy_price_chf_per_kwh: null, internal_price_requires_input: true },
        { ...defaultFeasibilityFormValues, internal_energy_price_mode: 'percentage_of_retail' },
      )
      expect(values.internal_energy_price_mode).toBe('absolute')
      expect(values.internal_energy_price_chf_per_kwh).toBe('')
      expect(feasibilityFormSchema.safeParse(values).success).toBe(false)
      expect(feasibilityFormSchema.safeParse({ ...values, internal_energy_price_chf_per_kwh: '0' }).success).toBe(true)
    })

    it('blocks a negative local estimate until corrected and accepts a floored zero', () => {
      const values = applyPrefillToFormValues(
        { ...prefill, internal_energy_price_chf_per_kwh: '-0.10000' }, defaultFeasibilityFormValues,
      )
      expect(priceRangeError(values)).toBe('negativePrice')
      expect(feasibilityFormSchema.safeParse(values).success).toBe(false)
      const zero = { ...values, internal_energy_price_chf_per_kwh: '0.00000' }
      expect(priceRangeError(zero)).toBeNull()
      expect(feasibilityFormSchema.safeParse(zero).success).toBe(true)
      expect(mapFormValuesToPayload(zero).internal_energy_price_chf_per_kwh).toBe('0.00000')
    })

    it('switches to participant mode with one row per participant', () => {
      const result = applyPrefillToFormValues(prefill, defaultFeasibilityFormValues)
      expect(result.energy_input_mode).toBe('participants')
      expect(result.participants).toEqual([
        { name: 'Alice', annual_production_kwh: '3200', annual_consumption_kwh: '4100' },
        { name: 'Bob', annual_production_kwh: '0', annual_consumption_kwh: '4500' },
      ])
    })

    it('overrides only the prices the ZEV could actually determine', () => {
      const result = applyPrefillToFormValues(prefill, defaultFeasibilityFormValues)
      expect(result.retail_price_chf_per_kwh).toBe('0.31000')
      expect(result.internal_energy_price_chf_per_kwh).toBe('0.18000')
      // feed_in was null in the prefill -> untouched default survives.
      expect(result.feed_in_price_chf_per_kwh).toBe(defaultFeasibilityFormValues.feed_in_price_chf_per_kwh)
    })

    it.each([
      [null, '0.16000'],
      ['0.40000', '0.20000'],
    ])('keeps the active percentage with retail %s', (retail, expected) => {
      const result = applyPrefillToFormValues(
        { ...prefill, retail_price_chf_per_kwh: retail, internal_energy_price_chf_per_kwh: null },
        {
          ...defaultFeasibilityFormValues,
          internal_energy_price_mode: 'percentage_of_retail',
          internal_energy_price_pct_of_retail: '50',
        },
      )
      expect(result.internal_energy_price_mode).toBe('percentage_of_retail')
      expect(mapFormValuesToPayload(result).internal_energy_price_chf_per_kwh).toBe(expected)
    })

    it('blocks a retained percentage that puts the internal price over the API limit', () => {
      const result = applyPrefillToFormValues(
        { ...prefill, retail_price_chf_per_kwh: '900.00000', internal_energy_price_chf_per_kwh: null },
        {
          ...defaultFeasibilityFormValues,
          internal_energy_price_mode: 'percentage_of_retail',
          internal_energy_price_pct_of_retail: '125',
        },
      )
      expect(priceRangeError(result)).toBe('priceTooHigh')
      expect(feasibilityFormSchema.safeParse(result).success).toBe(false)
      const corrected = { ...result, internal_energy_price_pct_of_retail: '100' }
      expect(feasibilityFormSchema.safeParse(corrected).success).toBe(true)
    })

    it.each(['0.18000', '0.00000'])('uses a supplied internal price of %s as an absolute amount', (price) => {
      const result = applyPrefillToFormValues({ ...prefill, internal_energy_price_chf_per_kwh: price }, {
        ...defaultFeasibilityFormValues,
        internal_energy_price_mode: 'percentage_of_retail',
      })
      expect(result.internal_energy_price_mode).toBe('absolute')
      expect(mapFormValuesToPayload(result).internal_energy_price_chf_per_kwh).toBe(price)
    })

    it('applies the measured self-consumption rate as a percentage', () => {
      const result = applyPrefillToFormValues(prefill, defaultFeasibilityFormValues)
      // 0.5833 ratio -> 58.33% (cleanly, without float artifacts).
      expect(result.self_consumption_rate_pct).toBe('58.33')
    })

    it('keeps the current self-consumption rate when the ZEV could not measure one', () => {
      const result = applyPrefillToFormValues(
        { ...prefill, self_consumption_rate: null },
        { ...defaultFeasibilityFormValues, self_consumption_rate_pct: '42' },
      )
      expect(result.self_consumption_rate_pct).toBe('42')
    })
  })
})
