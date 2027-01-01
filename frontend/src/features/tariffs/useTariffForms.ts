import { z } from '../../lib/zod'
import { todayBusinessIso } from '../../lib/dates'
import type { InitialTariffPeriodInput, Tariff, TariffBillingMode, TariffInput, TariffPeriod, TariffPeriodInput, TariffPeriodType } from '../../types/api'

export type TariffFormValues = {
  name: string
  category: Tariff['category']
  billing_mode: TariffBillingMode
  energy_type: Exclude<Tariff['energy_type'], '' | null>
  price_chf_per_kw: string
  fixed_price_chf: string
  producer_share_percent: string
  include_feed_in_add_ons: boolean
  local_zero_floor: boolean
  grid_price_cap_percent: string
  /** Create-only: the percentage of the one flat band a new tariff starts with. */
  initial_percentage: string
  /**
   * Create-only: the bands a new static energy tariff starts with, drafted in
   * the form and written with the tariff. Their `tariff` is blank.
   */
  initial_periods: TariffPeriodFormValues[]
  split_key: Tariff['split_key']
  valid_from: string
  valid_to: string
  notes: string
  /** A `DynamicTariffSource` id, or `''` to price from bands instead. */
  dynamic_source: string
  /** Floor under a fetched feed-in series, or the statutory minimum in premium mode; `''` for none. */
  minimum_price_chf_per_kwh: string
  /** Feed-in only: the fetched price with an optional floor, or spot plus the statutory premium. */
  feed_in_pricing_mode: NonNullable<TariffInput['feed_in_pricing_mode']>
  /** The quarterly BFE reference price a premium is computed from; `''` outside premium mode. */
  rmp_source: string
  /** Feed-in only: the base remuneration, or an add-on (HKN) credited beside it. */
  feed_in_role: NonNullable<TariffInput['feed_in_role']>
  feed_in_settlement_confirmed: boolean
  /** Internal only, never sent to the API: whether this is a create form. */
  is_new: boolean
}

export type TariffPeriodFormValues = {
  tariff: string
  /** The selected tariff's billing mode: decides `price_chf_per_kwh` vs `percentage` below. */
  billing_mode: TariffBillingMode
  period_type: TariffPeriodType
  label: string
  price_chf_per_kwh: string
  percentage: string
  time_from: string
  time_to: string
  weekdays: string
  months: string
}

export const tariffFormSchema = z
  .object({
    name: z.string().trim().min(1),
    category: z.enum(['energy', 'grid_fees', 'levies', 'metering']),
    billing_mode: z.enum([
      'energy',
      'monthly_fee',
      'yearly_fee',
      'per_metering_point_monthly_fee',
      'per_metering_point_yearly_fee',
      'shared_monthly_fee',
      'shared_yearly_fee',
      'percentage_of_energy',
      'fixed_share',
      'demand',
    ]),
    energy_type: z.enum(['local', 'grid', 'feed_in']),
    fixed_price_chf: z.string(),
    price_chf_per_kw: z.string(),
    producer_share_percent: z.string(),
    include_feed_in_add_ons: z.boolean(),
    local_zero_floor: z.boolean(),
    grid_price_cap_percent: z.string(),
    initial_percentage: z.string(),
    // Each draft was checked by the band editor when it was kept.
    initial_periods: z.array(z.custom<TariffPeriodFormValues>()),
    split_key: z.enum(['equal', 'weight']),
    valid_from: z.string().trim().min(1),
    valid_to: z.string(),
    notes: z.string(),
    dynamic_source: z.string(),
    minimum_price_chf_per_kwh: z.string(),
    feed_in_pricing_mode: z.enum(['floor', 'statutory_premium']),
    rmp_source: z.string(),
    feed_in_role: z.enum(['base', 'add_on']),
    feed_in_settlement_confirmed: z.boolean(),
    is_new: z.boolean(),
  })
  .superRefine((values, ctx) => {
    const isEnergyBased = values.billing_mode === 'energy' || values.billing_mode === 'percentage_of_energy' || values.billing_mode === 'fixed_share'

    if (values.billing_mode === 'fixed_share' && !validProducerShare(values.producer_share_percent)) {
      ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['producer_share_percent'] })
    }
    if (values.billing_mode === 'fixed_share' && !validPriceCap(values.grid_price_cap_percent)) {
      ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['grid_price_cap_percent'] })
    }
    const minimum = values.minimum_price_chf_per_kwh.trim()
    const premium = isStatutoryPremium(values)
    if ((minimum && !Number.isFinite(Number(minimum))) || (premium && Number(minimum) <= 0)) {
      ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['minimum_price_chf_per_kwh'] })
    }
    if (premium) {
      if (!values.feed_in_settlement_confirmed) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['feed_in_settlement_confirmed'] })
      }
      for (const field of ['dynamic_source', 'rmp_source'] as const) {
        if (!values[field].trim()) ctx.addIssue({ code: z.ZodIssueCode.custom, path: [field] })
      }
    }

    if (isEnergyBased && !values.energy_type) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['energy_type'],
        message: 'Energy type is required.',
      })
    }

    // The initial percentage only exists on create (§5.5): once the tariff
    // exists, its bands — including the first one — are managed from the
    // drawer, and this field is hidden and irrelevant.
    if (values.billing_mode === 'percentage_of_energy' && values.is_new) {
      if (!values.initial_percentage) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['initial_percentage'],
          message: 'Percentage is required.',
        })
      }
      if (values.initial_percentage && Number.isNaN(Number(values.initial_percentage))) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['initial_percentage'],
          message: 'Percentage must be a number.',
        })
      }
    }

    if (values.billing_mode === 'demand') {
      if (!(Number(values.price_chf_per_kw) > 0)) {
        ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['price_chf_per_kw'], message: 'Price is required.' })
      }
    } else if (!isEnergyBased) {
      if (!values.fixed_price_chf) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['fixed_price_chf'],
          message: 'Fixed price is required.',
        })
      }
      if (values.fixed_price_chf && Number.isNaN(Number(values.fixed_price_chf))) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ['fixed_price_chf'],
          message: 'Fixed price must be a number.',
        })
      }
    }
  })

export function validProducerShare(value: string) {
  return /^(?:[0-9]{1,3}(?:\.[0-9]{1,2})?|\.[0-9]{1,2})$/.test(value) && Number(value) <= 100
}

/** Empty means no cap. */
export function validPriceCap(value: string) {
  return !value || (validProducerShare(value) && Number(value) > 0)
}

function isFeedInEnergy(values: Pick<TariffFormValues, 'billing_mode' | 'energy_type'>): boolean {
  return values.billing_mode === 'energy' && values.energy_type === 'feed_in'
}

/** Whether the form prices this tariff at spot plus the statutory premium. */
export function isStatutoryPremium(
  values: Pick<TariffFormValues, 'billing_mode' | 'energy_type' | 'feed_in_pricing_mode'>,
): boolean {
  return isFeedInEnergy(values) && values.feed_in_pricing_mode === 'statutory_premium'
}

const billingModeSchema = z.enum([
  'energy',
  'monthly_fee',
  'yearly_fee',
  'per_metering_point_monthly_fee',
  'per_metering_point_yearly_fee',
  'shared_monthly_fee',
  'shared_yearly_fee',
  'percentage_of_energy',
  'fixed_share',
  'demand',
])

const bandShape = {
  billing_mode: billingModeSchema,
  period_type: z.enum(['flat', 'high', 'low', 'band']),
  label: z.string(),
  price_chf_per_kwh: z.string(),
  percentage: z.string(),
  time_from: z.string(),
  time_to: z.string(),
  weekdays: z.string(),
  months: z.string(),
}

function refineBand(values: z.infer<z.ZodObject<typeof bandShape>>, ctx: z.RefinementCtx) {
  // A band carries a price or a percentage, never both — the same §4.1
  // rule the backend enforces, checked here too so the field can be
  // required without the server round trip.
  if (values.billing_mode === 'percentage_of_energy') {
    if (!values.percentage.trim()) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ['percentage'],
        message: 'Percentage is required.',
      })
    }
  } else if (!values.price_chf_per_kwh.trim()) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ['price_chf_per_kwh'],
      message: 'Price is required.',
    })
  }
  // A band takes both times or neither (neither = all other hours); the
  // backend rejects a single time too.
  if (values.period_type !== 'flat' && Boolean(values.time_from) !== Boolean(values.time_to)) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: [values.time_from ? 'time_to' : 'time_from'],
      message: 'Enter both times, or neither.',
    })
  }
}

export const tariffPeriodFormSchema = z
  .object({ tariff: z.string().trim().min(1), ...bandShape })
  .superRefine(refineBand)

const unrestricted = { time_from: '', time_to: '', weekdays: '' }

/** Preview and submission must ignore fields hidden by a temporary switch to flat. */
export function bandSchedule(values: Pick<TariffPeriodFormValues, 'period_type' | 'time_from' | 'time_to' | 'weekdays' | 'months'>) {
  const { time_from, time_to, weekdays } = values.period_type === 'flat' ? unrestricted : values
  return { time_from: time_from || null, time_to: time_to || null, weekdays, months: values.months }
}

/** The same band, drafted before its tariff exists: there is no tariff to name yet. */
export const tariffBandDraftSchema = z
  .object({ tariff: z.string(), ...bandShape })
  .superRefine(refineBand)
  .transform(band => band.period_type === 'flat' ? { ...band, ...unrestricted } : band)

export const defaultTariffFormValues: TariffFormValues = {
  name: '',
  category: 'energy',
  billing_mode: 'energy',
  energy_type: 'local',
  price_chf_per_kw: '',
  fixed_price_chf: '',
  producer_share_percent: '50',
  include_feed_in_add_ons: false,
  local_zero_floor: false,
  grid_price_cap_percent: '',
  initial_percentage: '',
  initial_periods: [],
  split_key: 'equal',
  valid_from: todayBusinessIso(),
  valid_to: '',
  notes: '',
  dynamic_source: '',
  minimum_price_chf_per_kwh: '',
  feed_in_pricing_mode: 'floor',
  rmp_source: '',
  feed_in_role: 'base',
  feed_in_settlement_confirmed: false,
  is_new: true,
}

export const defaultTariffPeriodFormValues: TariffPeriodFormValues = {
  tariff: '',
  billing_mode: 'energy',
  period_type: 'flat',
  label: '',
  price_chf_per_kwh: '',
  percentage: '',
  time_from: '',
  time_to: '',
  weekdays: '',
  months: '',
}

export function mapTariffToFormValues(tariff: Tariff): TariffFormValues {
  return {
    name: tariff.name,
    category: tariff.category,
    billing_mode: tariff.billing_mode,
    energy_type: tariff.energy_type || 'local',
    producer_share_percent: tariff.producer_share_percent ?? '50',
    include_feed_in_add_ons: tariff.include_feed_in_add_ons ?? false,
    local_zero_floor: tariff.local_zero_floor ?? false,
    grid_price_cap_percent: tariff.grid_price_cap_percent ?? '',
    price_chf_per_kw: tariff.price_chf_per_kw ?? '',
    fixed_price_chf: tariff.fixed_price_chf ? String(tariff.fixed_price_chf) : '',
    // Write-only and create-only: an existing tariff never carries it back,
    // and editing one never sends it (bands are managed from the drawer).
    initial_percentage: '',
    initial_periods: [],
    split_key: tariff.split_key || 'equal',
    valid_from: tariff.valid_from,
    valid_to: tariff.valid_to || '',
    notes: tariff.notes || '',
    dynamic_source: tariff.dynamic_source || '',
    minimum_price_chf_per_kwh: tariff.minimum_price_chf_per_kwh
      ? String(tariff.minimum_price_chf_per_kwh)
      : '',
    feed_in_pricing_mode: tariff.feed_in_pricing_mode ?? 'floor',
    rmp_source: tariff.rmp_source ?? '',
    feed_in_role: tariff.feed_in_role ?? 'base',
    feed_in_settlement_confirmed: false,
    is_new: false,
  }
}

export function mapTariffFormValuesToInput(values: TariffFormValues, zevId: string): TariffInput {
  const isEnergyBased = values.billing_mode === 'energy' || values.billing_mode === 'percentage_of_energy' || values.billing_mode === 'fixed_share'
  const isShared = values.billing_mode === 'shared_monthly_fee' || values.billing_mode === 'shared_yearly_fee'
  const premium = isStatutoryPremium(values)

  return {
    zev: zevId,
    name: values.name.trim(),
    category: values.category,
    billing_mode: values.billing_mode,
    energy_type: values.billing_mode === 'fixed_share' ? 'local' : isEnergyBased ? values.energy_type : null,
    ...(values.billing_mode === 'fixed_share' ? {
      producer_share_percent: values.producer_share_percent,
      include_feed_in_add_ons: values.include_feed_in_add_ons,
      local_zero_floor: values.local_zero_floor,
      grid_price_cap_percent: values.grid_price_cap_percent || null,
    } : {}),
    ...(values.billing_mode === 'demand' ? { price_chf_per_kw: values.price_chf_per_kw } : {}),
    fixed_price_chf: isEnergyBased || values.billing_mode === 'demand' ? null : (values.fixed_price_chf || null),
    // Create-only (§5.5): sending it on update is rejected by the API, so it
    // is only ever included while creating a new percentage tariff.
    ...(values.is_new && values.billing_mode === 'percentage_of_energy'
      ? { initial_percentage: values.initial_percentage }
      : {}),
    // Create-only, static energy tariff only (the API rejects it anywhere
    // else). Bands drafted before switching to another mode or to a fetched
    // series stay in the form but are not sent.
    ...(values.is_new && values.billing_mode === 'energy' && !values.dynamic_source && !premium && values.initial_periods.length > 0
      ? { initial_periods: values.initial_periods.map(mapBandDraftToInput) }
      : {}),
    split_key: isShared ? values.split_key : 'equal',
    valid_from: values.valid_from,
    valid_to: values.valid_to || null,
    notes: values.notes,
    // Only a plain energy tariff can be dynamic (Tariff.clean() rejects
    // anything else) — clearing it here as well as hiding the picker means a
    // stale value from switching billing modes can never reach the server.
    dynamic_source: values.billing_mode === 'energy' ? (values.dynamic_source || null) : null,
    // A minimum price only applies to a feed-in tariff priced from a fetched
    // series — same reasoning as dynamic_source above.
    minimum_price_chf_per_kwh:
      isFeedInEnergy(values) && values.dynamic_source
        ? (values.minimum_price_chf_per_kwh || null)
        : null,
    // Sent in full, so an edit that leaves feed-in pricing also leaves the
    // premium: a reference price only goes with premium mode, and a premium
    // tariff is always the base remuneration.
    feed_in_settlement_confirmed: premium && values.feed_in_settlement_confirmed,
    feed_in_pricing_mode: premium ? 'statutory_premium' : 'floor',
    rmp_source: premium ? (values.rmp_source || null) : null,
    feed_in_role: isFeedInEnergy(values) && !premium ? values.feed_in_role : 'base',
  }
}

export function mapTariffPeriodToFormValues(
  period: TariffPeriod,
  billingMode: TariffBillingMode,
): TariffPeriodFormValues {
  return {
    tariff: period.tariff,
    billing_mode: billingMode,
    period_type: period.period_type,
    label: period.label ?? '',
    price_chf_per_kwh: period.price_chf_per_kwh != null ? String(period.price_chf_per_kwh) : '',
    percentage: period.percentage != null ? String(period.percentage) : '',
    // A legacy flat band's unused fields must not become active on a type change.
    ...(period.period_type === 'flat' ? unrestricted : {
      time_from: period.time_from || '', time_to: period.time_to || '', weekdays: period.weekdays || '',
    }),
    months: period.months || '',
  }
}

/** A band without the tariff it will belong to, as the create request carries it. */
export function mapBandDraftToInput(values: TariffPeriodFormValues): InitialTariffPeriodInput {
  const isPercentage = values.billing_mode === 'percentage_of_energy'
  return {
    period_type: values.period_type,
    // Only a `band` is named by hand; the others name themselves, and a label
    // left behind by a type change would surface on the contract.
    label: values.period_type === 'band' ? values.label : '',
    price_chf_per_kwh: isPercentage ? null : values.price_chf_per_kwh,
    percentage: isPercentage ? values.percentage : null,
    ...bandSchedule(values),
  }
}

export function mapTariffPeriodFormValuesToInput(values: TariffPeriodFormValues, initial?: TariffPeriod): TariffPeriodInput {
  const input = mapBandDraftToInput(values)
  if (initial?.period_type === 'flat' && values.period_type === 'flat') {
    // Omit the unchanged legacy fields on PATCH.
    delete input.time_from
    delete input.time_to
    delete input.weekdays
  }
  return { tariff: values.tariff, ...input }
}
