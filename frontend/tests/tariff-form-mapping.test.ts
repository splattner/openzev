import { describe, expect, it } from 'vitest'
import {
  defaultTariffFormValues,
  defaultTariffPeriodFormValues,
  mapTariffFormValuesToInput,
  mapTariffPeriodFormValuesToInput,
  mapTariffPeriodToFormValues,
  mapTariffToFormValues,
  tariffBandDraftSchema,
  tariffFormSchema,
  tariffPeriodFormSchema,
  type TariffFormValues,
} from '../src/features/tariffs/useTariffForms'
import type { Tariff, TariffPeriod } from '../src/types/api'

describe('tariff form mapping', () => {
  it('keeps demand separate from fixed fees and energy bands', () => {
    const input: TariffFormValues = {
      ...defaultTariffFormValues, name: 'Connection', category: 'grid_fees', billing_mode: 'demand',
      price_chf_per_kw: '7.01234', fixed_price_chf: '50', split_key: 'weight',
      initial_periods: [defaultTariffPeriodFormValues], valid_from: '2026-02-01',
    }
    expect(tariffFormSchema.safeParse(input).success).toBe(true)
    expect(tariffFormSchema.safeParse({ ...input, price_chf_per_kw: '0' }).success).toBe(false)
    const payload = mapTariffFormValuesToInput(input, 'zev')
    expect(payload).toMatchObject({
      billing_mode: 'demand', price_chf_per_kw: '7.01234', fixed_price_chf: null,
      energy_type: null, dynamic_source: null, split_key: 'equal',
    })
    expect(payload).not.toHaveProperty('initial_periods')
  })

  it('maps tariff api model into form values', () => {
    const tariff = {
      id: 't-1',
      zev: 'z-1',
      name: 'Energy 2026',
      category: 'energy',
      billing_mode: 'percentage_of_energy',
      energy_type: 'grid',
      fixed_price_chf: null,
      valid_from: '2026-01-01',
      valid_to: null,
      notes: null,
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    } as unknown as Tariff

    expect(mapTariffToFormValues(tariff)).toEqual({
      ...defaultTariffFormValues,
      name: 'Energy 2026',
      billing_mode: 'percentage_of_energy',
      energy_type: 'grid',
      valid_from: '2026-01-01',
      is_new: false,
    })
  })

  it('maps tariff form values into energy payload', () => {
    const payload = mapTariffFormValuesToInput(
      {
        ...defaultTariffFormValues,
        name: 'Energy Local',
        billing_mode: 'energy',
        energy_type: 'local',
        fixed_price_chf: '',
      },
      'z-1',
    )

    expect(payload).toEqual({
      zev: 'z-1',
      name: 'Energy Local',
      category: 'energy',
      billing_mode: 'energy',
      energy_type: 'local',
      fixed_price_chf: null,
      // Not a shared fee mode, so split_key is forced to 'equal' regardless
      // of the form value — it only means something for SHARED_* tariffs.
      split_key: 'equal',
      valid_from: defaultTariffFormValues.valid_from,
      valid_to: null,
      notes: '',
      dynamic_source: null,
      minimum_price_chf_per_kwh: null,
      feed_in_pricing_mode: 'floor',
      rmp_source: null,
      feed_in_role: 'base',
      feed_in_settlement_confirmed: false,
    })
    // Not a percentage tariff at all, so the field is absent, not null.
    expect(payload).not.toHaveProperty('initial_percentage')
  })

  it('carries a picked dynamic source through for an energy tariff', () => {
    const payload = mapTariffFormValuesToInput(
      { ...defaultTariffFormValues, billing_mode: 'energy', dynamic_source: 'src-1' },
      'z-1',
    )

    expect(payload.dynamic_source).toBe('src-1')
  })

  it('drops a stale dynamic source when the billing mode is not energy', () => {
    // Only a plain energy tariff can be dynamic (Tariff.clean() rejects
    // anything else) — a value left over from switching billing modes must
    // never reach the server.
    const payload = mapTariffFormValuesToInput(
      { ...defaultTariffFormValues, billing_mode: 'monthly_fee', fixed_price_chf: '10.00', dynamic_source: 'src-1' },
      'z-1',
    )

    expect(payload.dynamic_source).toBeNull()
  })

  it('maps a tariff carrying a dynamic source into form values', () => {
    const tariff = {
      id: 't-1', zev: 'z-1', name: 'Grid (dynamic)', category: 'grid_fees',
      billing_mode: 'energy', energy_type: 'grid', fixed_price_chf: null,
      valid_from: '2026-01-01', valid_to: null, notes: '',
      dynamic_source: 'src-1',
    } as unknown as Tariff

    expect(mapTariffToFormValues(tariff).dynamic_source).toBe('src-1')
  })

  it('defaults dynamic_source to blank when the api omits it', () => {
    expect(defaultTariffFormValues.dynamic_source).toBe('')
  })

  it('carries a minimum price through for a dynamic feed-in tariff', () => {
    const payload = mapTariffFormValuesToInput(
      {
        ...defaultTariffFormValues, billing_mode: 'energy', energy_type: 'feed_in',
        dynamic_source: 'src-1', minimum_price_chf_per_kwh: '0.08000',
      },
      'z-1',
    )

    expect(payload.minimum_price_chf_per_kwh).toBe('0.08000')
  })

  it('drops a minimum price when there is no dynamic source', () => {
    const payload = mapTariffFormValuesToInput(
      {
        ...defaultTariffFormValues, billing_mode: 'energy', energy_type: 'feed_in',
        dynamic_source: '', minimum_price_chf_per_kwh: '0.08000',
      },
      'z-1',
    )

    expect(payload.minimum_price_chf_per_kwh).toBeNull()
  })

  it('drops a minimum price for a dynamic grid tariff, not just feed-in', () => {
    const payload = mapTariffFormValuesToInput(
      {
        ...defaultTariffFormValues, billing_mode: 'energy', energy_type: 'grid',
        dynamic_source: 'src-1', minimum_price_chf_per_kwh: '0.08000',
      },
      'z-1',
    )

    expect(payload.minimum_price_chf_per_kwh).toBeNull()
  })

  it('preserves split_key for a shared fee, and ignores it for a non-shared one', () => {
    const shared = mapTariffFormValuesToInput(
      { ...defaultTariffFormValues, billing_mode: 'shared_monthly_fee', fixed_price_chf: '90.00', split_key: 'weight' },
      'z-1',
    )
    expect(shared.split_key).toBe('weight')

    const nonShared = mapTariffFormValuesToInput(
      { ...defaultTariffFormValues, billing_mode: 'monthly_fee', fixed_price_chf: '10.00', split_key: 'weight' },
      'z-1',
    )
    expect(nonShared.split_key).toBe('equal')
  })

  describe('initial_percentage (SPEC-2026-percentage-tariff-bands §5.5)', () => {
    it('is sent when creating a percentage-of-energy tariff', () => {
      const payload = mapTariffFormValuesToInput(
        {
          ...defaultTariffFormValues, billing_mode: 'percentage_of_energy', energy_type: 'local',
          initial_percentage: '42.00', is_new: true,
        },
        'z-1',
      )

      expect(payload.initial_percentage).toBe('42.00')
    })

    it('is absent, not null, when updating an existing percentage tariff', () => {
      const payload = mapTariffFormValuesToInput(
        {
          ...defaultTariffFormValues, billing_mode: 'percentage_of_energy', energy_type: 'local',
          initial_percentage: '42.00', is_new: false,
        },
        'z-1',
      )

      expect(payload).not.toHaveProperty('initial_percentage')
    })

    it('is absent for a mode other than percentage-of-energy, even on create', () => {
      const payload = mapTariffFormValuesToInput(
        { ...defaultTariffFormValues, billing_mode: 'energy', energy_type: 'grid', is_new: true },
        'z-1',
      )

      expect(payload).not.toHaveProperty('initial_percentage')
    })
  })

  it('maps an energy tariff period api model and form values correctly', () => {
    const period = {
      id: 'tp-1',
      tariff: 't-1',
      period_type: 'high',
      price_chf_per_kwh: '0.45',
      percentage: null,
      time_from: '06:00',
      time_to: '22:00',
      weekdays: '1,2,3,4,5',
      created_at: '2026-01-01T00:00:00Z',
      updated_at: '2026-01-01T00:00:00Z',
    } as unknown as TariffPeriod

    expect(mapTariffPeriodToFormValues(period, 'energy')).toEqual({
      ...defaultTariffPeriodFormValues,
      tariff: 't-1',
      billing_mode: 'energy',
      period_type: 'high',
      price_chf_per_kwh: '0.45',
      percentage: '',
      time_from: '06:00',
      time_to: '22:00',
      weekdays: '1,2,3,4,5',
    })

    expect(
      mapTariffPeriodFormValuesToInput({
        tariff: 't-1',
        billing_mode: 'energy',
        period_type: 'low',
        label: '',
        price_chf_per_kwh: '0.12',
        percentage: '',
        time_from: '',
        time_to: '',
        weekdays: '',
        months: '',
      }),
    ).toEqual({
      tariff: 't-1',
      period_type: 'low',
      label: '',
      price_chf_per_kwh: '0.12',
      percentage: null,
      time_from: null,
      time_to: null,
      weekdays: '',
      months: '',
    })
  })

  it('ignores an unfinished window on flat bands in both forms, retaining validation for timed bands', () => {
    const partial = { ...defaultTariffPeriodFormValues, tariff: 't', price_chf_per_kwh: '0.22', time_from: '07:00', weekdays: '1' }
    for (const schema of [tariffPeriodFormSchema, tariffBandDraftSchema]) {
      expect(schema.safeParse({ ...partial, period_type: 'low' }).success).toBe(false)
      expect(schema.safeParse(partial).success).toBe(true)
    }
    expect(tariffBandDraftSchema.parse(partial)).toMatchObject({ time_from: '', time_to: '', weekdays: '' })
    expect(mapTariffPeriodFormValuesToInput(tariffPeriodFormSchema.parse(partial)))
      .toMatchObject({ time_from: null, time_to: null, weekdays: '' })
  })

  it('clears hidden restrictions for a new flat band and leaves legacy start times untouched on PATCH', () => {
    const legacy: TariffPeriod = {
      id: 'period', tariff: 't', period_type: 'flat', label: '', price_chf_per_kwh: '0.45', percentage: null,
      time_from: '06:00', time_to: '22:00', weekdays: '0,1', months: '1,2',
    }
    const values = mapTariffPeriodToFormValues(legacy, 'energy')
    expect(values).toMatchObject({ time_from: '', time_to: '', weekdays: '', months: '1,2' })
    const edit = mapTariffPeriodFormValuesToInput({ ...values, price_chf_per_kwh: '0.50' }, legacy)
    expect(edit).toMatchObject({ months: '1,2', price_chf_per_kwh: '0.50' })
    for (const field of ['weekdays', 'time_from', 'time_to']) expect(edit).not.toHaveProperty(field)
    const flat = { ...values, time_from: '07:00', time_to: '20:00', weekdays: '0' }
    const expected = { time_from: null, time_to: null, weekdays: '', months: '1,2' }
    expect(mapTariffPeriodFormValuesToInput(flat)).toMatchObject(expected)
    expect(mapTariffFormValuesToInput({ ...defaultTariffFormValues, initial_periods: [flat] }, 'z').initial_periods)
      .toMatchObject([expected])
  })

  it('maps a percentage tariff period by percentage instead of price', () => {
    const period = {
      id: 'tp-2',
      tariff: 't-2',
      period_type: 'flat',
      price_chf_per_kwh: null,
      percentage: '60.00',
      time_from: null,
      time_to: null,
      weekdays: '',
    } as unknown as TariffPeriod

    expect(mapTariffPeriodToFormValues(period, 'percentage_of_energy')).toEqual({
      ...defaultTariffPeriodFormValues,
      tariff: 't-2',
      billing_mode: 'percentage_of_energy',
      period_type: 'flat',
      price_chf_per_kwh: '',
      percentage: '60.00',
    })

    expect(
      mapTariffPeriodFormValuesToInput({
        tariff: 't-2',
        billing_mode: 'percentage_of_energy',
        period_type: 'flat',
        label: '',
        price_chf_per_kwh: '',
        percentage: '60.00',
        time_from: '',
        time_to: '',
        weekdays: '',
        months: '',
      }),
    ).toEqual({
      tariff: 't-2',
      period_type: 'flat',
      label: '',
      price_chf_per_kwh: null,
      percentage: '60.00',
      time_from: null,
      time_to: null,
      weekdays: '',
      months: '',
    })
  })

  it('keeps a band label, and drops one left behind by a type change', () => {
    const values = {
      tariff: 't-1',
      billing_mode: 'energy' as const,
      label: 'Spitzenlast',
      price_chf_per_kwh: '0.24',
      percentage: '',
      time_from: '07:00',
      time_to: '17:00',
      weekdays: '',
      months: '',
    }

    expect(mapTariffPeriodFormValuesToInput({ ...values, period_type: 'band' }).label)
      .toBe('Spitzenlast')
    // Only a band is named by hand. A label surviving a switch back to NT
    // would surface on the contract under a name nothing set.
    expect(mapTariffPeriodFormValuesToInput({ ...values, period_type: 'low' }).label)
      .toBe('')
  })
})

describe('tariff form mapping: initial bands', () => {
  const band = {
    ...defaultTariffPeriodFormValues,
    period_type: 'high' as const,
    price_chf_per_kwh: '0.295',
    time_from: '07:00',
    time_to: '21:00',
    weekdays: '0,1,2,3,4',
  }
  const nt = { ...defaultTariffPeriodFormValues, period_type: 'low' as const, price_chf_per_kwh: '0.225' }
  const newEnergy = { ...defaultTariffFormValues, name: 'Grid', initial_periods: [band, nt] }

  it('sends the drafted bands of a new static energy tariff, without a tariff reference', () => {
    const payload = mapTariffFormValuesToInput(newEnergy, 'z-1')

    expect(payload.initial_periods).toEqual([
      {
        period_type: 'high', label: '', price_chf_per_kwh: '0.295', percentage: null,
        time_from: '07:00', time_to: '21:00', weekdays: '0,1,2,3,4', months: '',
      },
      {
        period_type: 'low', label: '', price_chf_per_kwh: '0.225', percentage: null,
        time_from: null, time_to: null, weekdays: '', months: '',
      },
    ])
    expect(payload.initial_periods?.[0]).not.toHaveProperty('tariff')
  })

  it('omits the key without bands', () => {
    expect(mapTariffFormValuesToInput(defaultTariffFormValues, 'z-1')).not.toHaveProperty('initial_periods')
  })

  it('omits the key on an existing tariff, a fetched series and every other billing mode', () => {
    expect(mapTariffFormValuesToInput({ ...newEnergy, is_new: false }, 'z-1')).not.toHaveProperty('initial_periods')
    expect(mapTariffFormValuesToInput({ ...newEnergy, dynamic_source: 's-1' }, 'z-1')).not.toHaveProperty('initial_periods')
    expect(mapTariffFormValuesToInput({ ...newEnergy, billing_mode: 'percentage_of_energy', initial_percentage: '10' }, 'z-1'))
      .not.toHaveProperty('initial_periods')
    expect(mapTariffFormValuesToInput({ ...newEnergy, billing_mode: 'monthly_fee', fixed_price_chf: '5' }, 'z-1'))
      .not.toHaveProperty('initial_periods')
  })

  it('names a band only when it is a free band', () => {
    const labelled = { ...band, label: 'Peak' }
    const payload = mapTariffFormValuesToInput({ ...newEnergy, initial_periods: [labelled, { ...labelled, period_type: 'band' }] }, 'z-1')

    expect(payload.initial_periods?.map((entry) => entry.label)).toEqual(['', 'Peak'])
  })
})

describe('tariff form mapping: statutory premium and feed-in role (SPEC-2026-feed-in-spot-premium §7.1)', () => {
  const premium: TariffFormValues = {
    ...defaultTariffFormValues,
    name: 'Feed-in',
    billing_mode: 'energy',
    energy_type: 'feed_in',
    dynamic_source: 'bfe-market',
    feed_in_pricing_mode: 'statutory_premium',
    feed_in_settlement_confirmed: true,
    rmp_source: 'rmp-pv',
    minimum_price_chf_per_kwh: '0.06000',
  }

  it('defaults to floor pricing, no reference price and the base remuneration', () => {
    expect(defaultTariffFormValues).toMatchObject({ feed_in_pricing_mode: 'floor', rmp_source: '', feed_in_role: 'base' })
  })

  it('reads the pricing model, reference price and role of an existing tariff', () => {
    const older = {
      id: 't-1', zev: 'z-1', name: 'Feed-in', category: 'energy', billing_mode: 'energy', energy_type: 'feed_in',
      fixed_price_chf: null, valid_from: '2027-01-01', valid_to: null, notes: '',
      dynamic_source: 'bfe-market', minimum_price_chf_per_kwh: '0.06000',
    } as unknown as Tariff
    const tariff: Tariff = { ...older, feed_in_settlement_confirmed: true, feed_in_pricing_mode: 'statutory_premium', rmp_source: 'rmp-pv', feed_in_role: 'base' }

    expect(mapTariffToFormValues(tariff)).toMatchObject({
      feed_in_settlement_confirmed: false,
      feed_in_pricing_mode: 'statutory_premium', rmp_source: 'rmp-pv', feed_in_role: 'base',
    })
    // A response without the fields reads as the defaults.
    expect(mapTariffToFormValues(older)).toMatchObject({ feed_in_pricing_mode: 'floor', rmp_source: '', feed_in_role: 'base' })
  })

  it('sends the premium with its sources and minimum, always as the base remuneration', () => {
    expect(mapTariffFormValuesToInput({ ...premium, feed_in_role: 'add_on' }, 'z-1')).toMatchObject({
      dynamic_source: 'bfe-market',
      feed_in_settlement_confirmed: true,
      feed_in_pricing_mode: 'statutory_premium',
      rmp_source: 'rmp-pv',
      minimum_price_chf_per_kwh: '0.06000',
      feed_in_role: 'base',
    })
  })

  it('clears the reference price in floor mode', () => {
    expect(mapTariffFormValuesToInput({ ...premium, feed_in_pricing_mode: 'floor' }, 'z-1')).toMatchObject({
      feed_in_settlement_confirmed: false,
      dynamic_source: 'bfe-market', feed_in_pricing_mode: 'floor', rmp_source: null, minimum_price_chf_per_kwh: '0.06000',
    })
  })

  it('drops a premium left behind by a switch away from feed-in energy', () => {
    expect(mapTariffFormValuesToInput({ ...premium, energy_type: 'grid' }, 'z-1')).toMatchObject({
      feed_in_pricing_mode: 'floor', rmp_source: null, feed_in_role: 'base', minimum_price_chf_per_kwh: null,
    })
    expect(mapTariffFormValuesToInput({ ...premium, billing_mode: 'monthly_fee', fixed_price_chf: '5.00' }, 'z-1')).toMatchObject({
      feed_in_pricing_mode: 'floor', rmp_source: null, feed_in_role: 'base', dynamic_source: null,
    })
  })

  it('keeps an add-on role only for a feed-in tariff billed by energy', () => {
    const addOn: TariffFormValues = { ...defaultTariffFormValues, billing_mode: 'energy', energy_type: 'feed_in', feed_in_role: 'add_on' }
    expect(mapTariffFormValuesToInput(addOn, 'z-1').feed_in_role).toBe('add_on')
    expect(mapTariffFormValuesToInput({ ...addOn, energy_type: 'local' }, 'z-1').feed_in_role).toBe('base')
    expect(mapTariffFormValuesToInput({ ...addOn, billing_mode: 'percentage_of_energy', initial_percentage: '10' }, 'z-1').feed_in_role).toBe('base')
  })

  it('never sends drafted bands with a premium tariff', () => {
    const band = { ...defaultTariffPeriodFormValues, price_chf_per_kwh: '0.10' }
    expect(mapTariffFormValuesToInput({ ...premium, dynamic_source: '', initial_periods: [band] }, 'z-1')).not.toHaveProperty('initial_periods')
  })

  it.each(['', '0', '-0.01', 'Infinity', 'invalid'])('rejects premium minimum %s', minimum => {
    expect(tariffFormSchema.safeParse({ ...premium, minimum_price_chf_per_kwh: minimum }).success).toBe(false)
  })

  it('requires both BFE sources and the minimum in premium mode only', () => {
    const issues = (values: TariffFormValues) => {
      const result = tariffFormSchema.safeParse(values)
      return result.success ? [] : result.error.issues.map((issue) => issue.path.join('.')).sort()
    }
    expect(issues(premium)).toEqual([])
    expect(issues({ ...premium, feed_in_settlement_confirmed: false })).toEqual(['feed_in_settlement_confirmed'])
    expect(issues({ ...premium, minimum_price_chf_per_kwh: '0.00000' })).toEqual(['minimum_price_chf_per_kwh'])
    expect(issues({ ...premium, dynamic_source: '', rmp_source: '', minimum_price_chf_per_kwh: '' }))
      .toEqual(['dynamic_source', 'minimum_price_chf_per_kwh', 'rmp_source'])
    expect(issues({ ...premium, feed_in_pricing_mode: 'floor', rmp_source: '', minimum_price_chf_per_kwh: '' })).toEqual([])
  })
})
