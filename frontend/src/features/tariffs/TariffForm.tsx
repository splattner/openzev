import { zodResolver } from '@hookform/resolvers/zod'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faCheck, faXmark } from '@fortawesome/free-solid-svg-icons'
import { useTariffSources } from './useTariffSources'
import { Controller, useForm, useWatch } from 'react-hook-form'
import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { FormModalFooter } from '../../components/FormModalFooter'
import { CivilDateInput } from '../../components/CivilDateInput'
import type { ItemFieldErrors } from '../../lib/api/errors'
import type { DynamicTariffSource, Tariff, TariffBillingMode, TariffInput } from '../../types/api'
import {
  dynamicSourceOptions,
  impliedEnergyType,
  feedInChoices,
  isQuarterlyReferenceSource,
} from './dynamicSources'
import { useSourceEditor } from './useSourceEditor'
import {
  MarketSource, MinimumCalculator, MinimumPrice, PricingMode, QuarterlyReference, RemunerationRole, SettlementConfirmation, SourceStatus,
} from './FeedInFields'
import { FixedShareFields } from './FixedShareFields'
import { FIXED_PRICE_LABELS } from './labels'
import { Notice } from '../../components/Notice'
import { useFocusFirstField } from './useFocusFirstField'
import { TariffDraftBands } from './TariffDraftBands'
import {
  defaultTariffFormValues,
  isStatutoryPremium,
  mapTariffFormValuesToInput,
  mapTariffToFormValues,
  tariffFormSchema,
  type TariffFormValues,
} from './useTariffForms'

const SHARED_FEE_MODES: TariffBillingMode[] = ['shared_monthly_fee', 'shared_yearly_fee']

type TariffFormProps = {
  initialTariff?: Tariff
  selectedZevId: string
  isPending?: boolean
  /** A failure that belongs to no field: shown in the form, not only as a toast. */
  error?: string | null
  /** What the server rejected on the bands sent with this new tariff, by position. */
  bandErrors?: ItemFieldErrors[] | null
  onSubmit: (payload: TariffInput) => void
  onCancel: () => void
  /** Whether anything was changed, for the pane's unsaved-input guard. */
  onDirtyChange: (dirty: boolean) => void
}

/**
 * Create a tariff, or edit one version of it, in the detail pane. Creating a
 * dynamic source happens in a section of this form, not a dialog over it.
 */
export function TariffForm({
  initialTariff,
  selectedZevId,
  isPending = false,
  error = null,
  bandErrors = null,
  onSubmit,
  onCancel,
  onDirtyChange,
}: TariffFormProps) {
  const { t } = useTranslation()
  const formId = useId()
  // A band open in the editor is not part of the tariff until it is kept.
  const [bandEditorOpen, setBandEditorOpen] = useState(false)
  const [bandEditorDirty, setBandEditorDirty] = useState(false)
  const [bandEditorBlocked, setBandEditorBlocked] = useState(false)
  const formRef = useRef<HTMLFormElement>(null)
  useFocusFirstField(formRef)

  const form = useForm<TariffFormValues>({
    resolver: zodResolver(tariffFormSchema),
    // Seeded once, when the form opens: a refetch of the list behind it must
    // not overwrite what is being typed.
    defaultValues: initialTariff ? mapTariffToFormValues(initialTariff) : defaultTariffFormValues,
  })

  const billingMode = useWatch({
    control: form.control,
    name: 'billing_mode',
  })
  const isSharedFee = SHARED_FEE_MODES.includes(billingMode)
  const splitKey = useWatch({
    control: form.control,
    name: 'split_key',
  })
  // Keep both selects controlled. A newly saved source can reach the form
  // before React renders the corresponding option from the refreshed list.
  const dynamicSourceId = useWatch({
    control: form.control,
    name: 'dynamic_source',
  })
  const energyType = useWatch({
    control: form.control,
    name: 'energy_type',
  })
  const pricingMode = useWatch({ control: form.control, name: 'feed_in_pricing_mode' })
  const rmpSourceId = useWatch({ control: form.control, name: 'rmp_source' })
  const confirmed = useWatch({ control: form.control, name: 'feed_in_settlement_confirmed' })
  const category = useWatch({ control: form.control, name: 'category' })
  const draftBands = useWatch({ control: form.control, name: 'initial_periods' })
  const validFrom = useWatch({ control: form.control, name: 'valid_from' })
  const validTo = useWatch({ control: form.control, name: 'valid_to' })
  // An existing tariff is one version of a series; its identity fields are
  // fixed. Creating a new tariff still sets them freely.
  const isVersion = Boolean(initialTariff)
  // The backend refuses to link a dynamic source onto a version that already
  // has price bands (and, symmetrically, to add a band to an already-dynamic
  // version) — switching between the two happens by creating a new version
  // instead. Disabling the picker here surfaces that up front rather than
  // letting the pick fail at submit with a raw field-name toast.
  const hasExistingPeriods = isVersion && (initialTariff?.periods?.length ?? 0) > 0

  const sourcesQuery = useTariffSources()
  const sourcesData = sourcesQuery.data
  const isFeedInEnergy = billingMode === 'energy' && energyType === 'feed_in'
  const isPremium = isStatutoryPremium({ billing_mode: billingMode, energy_type: energyType, feed_in_pricing_mode: pricingMode })
  const retainedMarket = initialTariff?.feed_in_pricing_mode === 'statutory_premium' ? initialTariff.dynamic_source : null
  const choices = feedInChoices(sourcesData ?? [], isPremium, initialTariff, retainedMarket)
  const offersPremium = isFeedInEnergy && !hasExistingPeriods && choices.offersPremium
  const offersRole = isFeedInEnergy && choices.offersRole
  const marketUnavailable = isPremium && !choices.marketSources.length
  const availableSources = isPremium ? choices.marketSources
    : dynamicSourceOptions(sourcesData ?? [], initialTariff?.energy_type, initialTariff?.dynamic_source)
  const selectedSource = availableSources.find(source => source.id === dynamicSourceId)
  const staleSource = billingMode === 'energy' && Boolean(sourcesData && dynamicSourceId && !selectedSource)
  const selectedSourceAggregatedTypes = selectedSource?.aggregated_tariff_types ?? []

  // The confirmation covers the terms as shown, so any change to them asks again.
  function resetConfirmation() {
    form.setValue('feed_in_settlement_confirmed', false, { shouldDirty: true })
  }

  function changeReference(id: string) {
    // A suggested minimum belongs to one technology's reference price.
    if (rmpSourceId && id !== rmpSourceId) form.setValue('minimum_price_chf_per_kwh', '', { shouldDirty: true })
    form.setValue('rmp_source', id, { shouldValidate: true, shouldDirty: true })
    resetConfirmation()
  }

  function selectCreatedSource(source: DynamicTariffSource) {
    if (isPremium) {
      if (isQuarterlyReferenceSource(source)) changeReference(source.id)
      return
    }
    if (isVersion) return
    form.setValue('dynamic_source', source.id, { shouldValidate: true, shouldDirty: true })
    const energyType = impliedEnergyType(source)
    if (energyType) form.setValue('energy_type', energyType, { shouldValidate: true })
  }

  const editor = useSourceEditor(isPremium, selectCreatedSource)
  const blocked = editor.open || (isFeedInEnergy && !sourcesData) || marketUnavailable || staleSource
  const { dirtyFields } = form.formState
  const isDirty = form.formState.isDirty || editor.dirty || bandEditorDirty
  useEffect(() => { onDirtyChange(isDirty) }, [isDirty, onDirtyChange])

  // Native required/min checks run before the resolver. Show the same inline
  // translations for both paths, including when the browser language differs.
  function inlineValidation(name: 'producer_share_percent' | 'grid_price_cap_percent' | 'dynamic_source' | 'rmp_source' | 'minimum_price_chf_per_kwh') {
    const isShareField = name === 'producer_share_percent' || name === 'grid_price_cap_percent'
    if (!isShareField && !isPremium) return {}
    return {
      onInvalid(event: FormEvent) {
        event.preventDefault()
        form.setError(name, { type: 'validate' })
      },
      onInput(event: FormEvent<HTMLInputElement | HTMLSelectElement>) {
        if (event.currentTarget.validity.valid) form.clearErrors(name)
      },
    }
  }

  const errors = form.formState.errors
  const fieldError = (field: keyof TariffFormValues) => {
    if (!errors[field]) return null
    const value = form.getValues(field)
    const premiumError = isPremium && (
      field === 'dynamic_source' ? t('pages.tariffs.apiErrors.premiumMarketSource')
        : field === 'rmp_source' ? t('pages.tariffs.apiErrors.premiumQuarterlySource')
          : field === 'minimum_price_chf_per_kwh' ? t('pages.tariffs.apiErrors.premiumMinimumRequired')
            : null
    )
    return (
      <small className="field-error" role="alert">
        {premiumError || t(typeof value === 'string' && value.trim() ? 'pages.tariffs.form.errorNumber' : 'pages.tariffs.form.errorRequired')}
      </small>
    )
  }

  // Picking a source is what decides the energy type for a brand-new tariff
  // (there is nothing else to derive it from); an existing version's energy
  // type is already locked, so the picker above already only offers sources
  // that agree with it, and nothing here needs to change it.
  useEffect(() => {
    if (isVersion || !dynamicSourceId || !sourcesData) return
    const source = sourcesData.find((candidate) => candidate.id === dynamicSourceId)
    if (source) {
      const energyType = impliedEnergyType(source)
      if (energyType) form.setValue('energy_type', energyType, { shouldValidate: true })
    }
  }, [dynamicSourceId, isVersion, sourcesData, form])

  // A new static energy tariff can start with its bands; a fetched series
  // prices a dynamic one, and every other mode has none.
  const takesInitialBands = !isVersion && billingMode === 'energy' && !dynamicSourceId && !isPremium
  if (!takesInitialBands && bandEditorBlocked) setBandEditorBlocked(false)

  function changeEnergyType(type: string) {
    resetConfirmation()
    if (type !== 'feed_in') {
      form.setValue('feed_in_pricing_mode', 'floor', { shouldDirty: true })
      form.setValue('rmp_source', '', { shouldDirty: true })
      form.setValue('feed_in_role', 'base', { shouldDirty: true })
    }
    if (dynamicSourceId && (!selectedSource || impliedEnergyType(selectedSource) !== type)) {
      form.setValue('dynamic_source', '', { shouldDirty: true })
    }
  }

  function changePricingMode(mode: string) {
    form.clearErrors(['rmp_source', 'dynamic_source', 'minimum_price_chf_per_kwh'])
    resetConfirmation()
    if (mode === 'statutory_premium') {
      // A contractual floor cannot establish a statutory minimum.
      form.setValue('minimum_price_chf_per_kwh', '', { shouldDirty: true })
      if (!choices.marketSources.some(source => source.id === dynamicSourceId)) {
        form.setValue('dynamic_source', '', { shouldDirty: true })
      }
    } else {
      form.setValue('rmp_source', '', { shouldDirty: true })
    }
  }

  function submit(values: TariffFormValues) {
    if (blocked) return
    if (takesInitialBands && bandEditorOpen) {
      setBandEditorBlocked(true)
      return
    }
    const payload = mapTariffFormValuesToInput(values, selectedZevId)
    // PATCH inherits omitted values from the version locked on the server.
    if (isVersion && billingMode === 'fixed_share') {
      if (!dirtyFields.producer_share_percent) delete payload.producer_share_percent
      if (!dirtyFields.include_feed_in_add_ons) delete payload.include_feed_in_add_ons
      if (!dirtyFields.local_zero_floor) delete payload.local_zero_floor
      if (!dirtyFields.grid_price_cap_percent) delete payload.grid_price_cap_percent
    }
    onSubmit(payload)
  }

  return (
    <div className="tariff-pane-form">
      {error && <Notice tone="error">{error}</Notice>}
      {isVersion && <p className="muted m-0">{t('pages.tariffs.form.correctionHint')}</p>}
      {billingMode === 'energy' && <SourceStatus query={sourcesQuery} marketUnavailable={marketUnavailable} />}
      <form ref={formRef} id={formId} onSubmit={form.handleSubmit(submit)} className="form-grid" aria-busy={isPending || undefined}>
       <fieldset className="tariff-pane-fieldset" disabled={isPending || editor.open}>
        {/* Editing an existing tariff means editing one *version* of it: the pane
            header already names the tariff, and the name, category, billing mode
            and energy type are shared by all versions, so none of them is shown
            as a field. They still reach the payload from the form state seeded by
            reset(); registering them as disabled inputs would blank them. */}
        {isVersion ? null : (
          <>
            <label>
              <span>{t('pages.tariffs.form.name')}</span>
              <input {...form.register('name')} required />
              {fieldError('name')}
            </label>
            <label>
              <span>{t('pages.tariffs.form.category')}</span>
              <select {...form.register('category', { onChange: event => {
                if ((billingMode === 'fixed_share' && event.target.value !== 'energy')
                  || (billingMode === 'demand' && event.target.value !== 'grid_fees')) {
                  form.setValue('billing_mode', 'energy', { shouldDirty: true })
                }
              } })}>
                <option value="energy">{t('pages.tariffs.categories.energy')}</option>
                <option value="grid_fees">{t('pages.tariffs.categories.grid_fees')}</option>
                <option value="levies">{t('pages.tariffs.categories.levies')}</option>
                <option value="metering">{t('pages.tariffs.categories.metering')}</option>
              </select>
            </label>
            <label className={billingMode === 'fixed_share' ? 'grid-span-full' : undefined}>
              <span>{t('pages.tariffs.form.billingMode')}</span>
              <select {...form.register('billing_mode', { onChange: event => {
                if (event.target.value === 'demand' && validFrom && !form.getFieldState('valid_from').isDirty) {
                  form.setValue('valid_from', validFrom.slice(0, 7) + '-01', { shouldDirty: true })
                }
              } })}>
                <option value="energy">{t('pages.tariffs.billingModes.energy')}</option>
                <option value="percentage_of_energy">{t('pages.tariffs.billingModes.percentage_of_energy')}</option>
                {category === 'energy' && <option value="fixed_share">{t('pages.tariffs.billingModes.fixed_share')}</option>}
                {category === 'grid_fees' && <option value="demand">{t('pages.tariffs.billingModes.demand')}</option>}
                <option value="monthly_fee">{t('pages.tariffs.billingModes.monthly_fee')}</option>
                <option value="yearly_fee">{t('pages.tariffs.billingModes.yearly_fee')}</option>
                <option value="per_metering_point_monthly_fee">{t('pages.tariffs.billingModes.per_metering_point_monthly_fee')}</option>
                <option value="per_metering_point_yearly_fee">{t('pages.tariffs.billingModes.per_metering_point_yearly_fee')}</option>
                <option value="shared_monthly_fee">{t('pages.tariffs.billingModes.shared_monthly_fee')}</option>
                <option value="shared_yearly_fee">{t('pages.tariffs.billingModes.shared_yearly_fee')}</option>
              </select>
            </label>
          </>
        )}

        {!isVersion && (billingMode === 'energy' || billingMode === 'percentage_of_energy') && (
          <label className={billingMode === 'energy' ? 'grid-span-full' : undefined}>
            <span>{t('pages.tariffs.form.energyType')}</span>
            <select {...form.register('energy_type', { onChange: event => changeEnergyType(event.target.value) })}>
              <option value="local">{t('pages.tariffs.energyTypes.local')}</option>
              <option value="grid">{t('pages.tariffs.energyTypes.grid')}</option>
              <option value="feed_in">{t('pages.tariffs.energyTypes.feed_in')}</option>
            </select>
          </label>
        )}

        {offersPremium && (
          <PricingMode premium={isPremium} {...form.register('feed_in_pricing_mode', {
            onChange: event => changePricingMode(event.target.value),
          })} />
        )}

        {/* Only a plain energy tariff can be dynamic — a percentage-of-energy
            or fixed-fee tariff has nothing a fetched series could price. */}
        {billingMode === 'energy' && (
          <div style={{ gridColumn: '1 / -1', display: 'grid', gap: '0.5rem' }}>
            <Controller control={form.control} name="dynamic_source" render={({ field }) => isPremium ? (
              <MarketSource sources={choices.marketSources} {...field} {...inlineValidation('dynamic_source')}
                onChange={event => { field.onChange(event); resetConfirmation() }}>
                {fieldError('dynamic_source')}
              </MarketSource>
            ) : (
              <label>
                <span>{t('pages.tariffs.form.dynamicSource')}</span>
                <select {...field} disabled={!sourcesData || hasExistingPeriods}>
                  {staleSource && <option value={dynamicSourceId} disabled>{t('pages.tariffs.form.sourcePlaceholder')}</option>}
                  <option value="">{t('pages.tariffs.form.dynamicSourceNone')}</option>
                  {availableSources.map(source => <option key={source.id} value={source.id}>{source.label}</option>)}
                </select>
                <small className="muted">
                  {t(hasExistingPeriods ? 'pages.tariffs.form.dynamicSourceBlockedByPeriods'
                    : staleSource ? 'pages.tariffs.form.sourcePlaceholder'
                      : dynamicSourceId ? 'pages.tariffs.form.dynamicSourceHintActive' : 'pages.tariffs.form.dynamicSourceHint')}
                </small>
                {selectedSource?.enabled === false && (
                  <small className="muted">{t('importDiagnostics.source_disabled', { name: selectedSource.label })}</small>
                )}
                {fieldError('dynamic_source')}
              </label>
            )} />
            {isPremium && (
              <Controller control={form.control} name="rmp_source" render={({ field }) => (
                <QuarterlyReference query={sourcesQuery} {...field} {...inlineValidation('rmp_source')}
                  onChange={event => changeReference(event.target.value)}>{fieldError('rmp_source')}</QuarterlyReference>
              )} />
            )}
            <p className="muted m-0">{t('pages.tariffs.form.sharedSourceHint')}</p>
            {sourcesData && (!isVersion || isPremium) && editor.button}
          </div>
        )}

        {isPremium && (
          <MinimumCalculator sources={sourcesData} reference={rmpSourceId} onMinimumChange={price => {
            form.setValue('minimum_price_chf_per_kwh', price, { shouldDirty: true })
            form.clearErrors('minimum_price_chf_per_kwh')
            resetConfirmation()
          }} />
        )}

        {isFeedInEnergy && (dynamicSourceId || isPremium) && (
          <MinimumPrice premium={isPremium} {...form.register('minimum_price_chf_per_kwh', { onChange: resetConfirmation })}
            {...inlineValidation('minimum_price_chf_per_kwh')}>
            {fieldError('minimum_price_chf_per_kwh')}
          </MinimumPrice>
        )}

        {isPremium && (
          <SettlementConfirmation checked={confirmed} onChange={checked => form.setValue('feed_in_settlement_confirmed', checked, {
            shouldDirty: true, shouldValidate: form.formState.isSubmitted,
          })} />
        )}

        {offersRole && <RemunerationRole {...form.register('feed_in_role')} />}

        {billingMode === 'energy' && selectedSourceAggregatedTypes.length > 0 && (
          <div className="warning-banner grid-span-full">
            {t('pages.dynamicSources.form.doubleCountingWarning', {
              components: selectedSourceAggregatedTypes
                .map((type) => t(`pages.dynamicSources.types.${type}` as Parameters<typeof t>[0]))
                .join(', '),
            })}
          </div>
        )}

        {billingMode === 'demand' ? (
          <label className="grid-span-full">
            <span>{t('pages.tariffs.demand.rate')}</span>
            <input type="number" step="0.00001" min="0.00001" required {...form.register('price_chf_per_kw')}
              readOnly={initialTariff?.demand_rate_locked ?? Boolean(initialTariff?.source_component || initialTariff?.confirmed_months?.length)} />
            <small>{t('pages.tariffs.demand.scope')}</small>
            {fieldError('price_chf_per_kw')}
          </label>
        ) : billingMode === 'fixed_share' ? (
          <FixedShareFields
            share={{ ...form.register('producer_share_percent'), ...inlineValidation('producer_share_percent') }}
            addOns={form.register('include_feed_in_add_ons')}
            floor={form.register('local_zero_floor')}
            cap={{ ...form.register('grid_price_cap_percent'), ...inlineValidation('grid_price_cap_percent') }}
            invalid={Boolean(errors.producer_share_percent)}
            capInvalid={Boolean(errors.grid_price_cap_percent)} />
        ) : billingMode === 'percentage_of_energy' ? (
          // Editing a version already has bands to manage in the drawer, so
          // the field is create-only (§5.7) — it just seeds the first one.
          !isVersion && (
            <label>
              <span>{t('pages.tariffs.form.initialPercentage')}</span>
              <input type="number" step="0.01" min="0" {...form.register('initial_percentage')} required />
              <span className="field-messages">
                <small className="muted">{t('pages.tariffs.form.initialPercentageHint')}</small>
                {fieldError('initial_percentage')}
              </span>
            </label>
          )
        ) : billingMode !== 'energy' ? (
          <label>
            <span>{t(FIXED_PRICE_LABELS[billingMode] ?? 'pages.tariffs.form.monthlyFee')}</span>
            <input type="number" step="0.01" {...form.register('fixed_price_chf')} required />
            <span className="field-messages">
              {fieldError('fixed_price_chf')}
              {isSharedFee && (
                <small className="muted">
                  {t(splitKey === 'weight' ? 'pages.tariffs.form.sharedFeeHintWeight' : 'pages.tariffs.form.sharedFeeHint')}
                </small>
              )}
            </span>
          </label>
        ) : null}

        {isSharedFee && (
          <label>
            <span>{t('pages.tariffs.form.splitKey')}</span>
            <select {...form.register('split_key')}>
              <option value="equal">{t('pages.tariffs.form.splitKeyEqual')}</option>
              <option value="weight">{t('pages.tariffs.form.splitKeyWeight')}</option>
            </select>
          </label>
        )}

        <label>
          <span>{t('pages.tariffs.form.validFrom')}</span>
          <Controller
            control={form.control}
            name="valid_from"
            render={({ field }) => (
              <CivilDateInput
                value={field.value || null}
                onChange={(iso) => field.onChange(iso ?? '')}
              />
            )}
          />
        </label>
        <label>
          <span>{t('pages.tariffs.form.validTo')}</span>
          <Controller
            control={form.control}
            name="valid_to"
            render={({ field }) => (
              <CivilDateInput
                value={field.value || null}
                onChange={(iso) => field.onChange(iso ?? '')}
              />
            )}
          />
        </label>
        <label className="grid-span-full">
          <span>{t('pages.tariffs.form.notes')}</span>
          <textarea rows={3} {...form.register('notes')} />
        </label>

       </fieldset>
      </form>
      {/* Keep the editor, its form and indexed errors across temporary pricing changes. */}
      {!isVersion && (
        <div hidden={!takesInitialBands}>
          <TariffDraftBands
            bands={draftBands}
            onChange={(next) => form.setValue('initial_periods', next, { shouldDirty: true })}
            validity={{ valid_from: validFrom, valid_to: validTo || null }}
            serverErrors={bandErrors}
            disabled={!takesInitialBands || isPending || editor.open}
            onDirtyChange={setBandEditorDirty}
            onEditingChange={(open) => {
              setBandEditorOpen(open)
              if (!open) {
                setBandEditorDirty(false)
                setBandEditorBlocked(false)
              }
            }}
          />
        </div>
      )}
      {bandEditorBlocked && (
        <Notice tone="error">{t('pages.tariffs.form.finishBandFirst')}</Notice>
      )}
      {!takesInitialBands && (bandEditorDirty || draftBands.length > 0) && (
        <Notice tone="warning">{t('pages.tariffs.form.excludedBands')}</Notice>
      )}
      {editor.section}
      <FormModalFooter
        disabled={blocked}
        formId={formId}
        onCancel={onCancel}
        isPending={isPending}
        submitLabel={isPending ? t('common.saving') : initialTariff ? t('pages.tariffs.saveTariff') : t('pages.tariffs.createTariff')}
        submitIcon={<FontAwesomeIcon icon={faCheck} fixedWidth />}
        cancelIcon={<FontAwesomeIcon icon={faXmark} fixedWidth />}
      />
    </div>
  )
}
