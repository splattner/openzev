import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faCheck, faTriangleExclamation, faXmark } from '@fortawesome/free-solid-svg-icons'
import { useTariffSources } from './useTariffSources'
import dayjs from 'dayjs'
import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { useFocusFirstField } from './useFocusFirstField'
import { CivilDateInput } from '../../components/CivilDateInput'
import { formatShortDate } from '../../lib/appSettings'
import { todayBusinessIso } from '../../lib/dates'
import { formatChf, formatPercent } from '../../lib/numbers'
import type { AppSettings, DynamicTariffSource, FeedInRole, TariffPeriodType, TariffVersion, TariffVersionInput } from '../../types/api'
import { feedInChoices, isMarketPriceSource, isQuarterlyReferenceSource } from './dynamicSources'
import { useSourceEditor } from './useSourceEditor'
import {
  MarketSource, MinimumCalculator, MinimumPrice, PricingMode, QuarterlyReference, RemunerationRole, SettlementConfirmation, SourceStatus,
} from './FeedInFields'
import { FixedShareFields } from './FixedShareFields'
import { validPriceCap, validProducerShare } from './useTariffForms'
import { fixedShareText, formatBandApplies, formatBandPrices } from './rateLines'
import { MONTH_KEYS, WEEKDAY_KEYS, bandsForDisplay } from './recurrence'
import { validityRange } from './datePresentation'
import { versionBefore } from './validity'
import type { VersionDialog } from './useTariffVersions'

type PeriodDraft = {
  period_type: TariffPeriodType
  label: string
  price_chf_per_kwh: string
  percentage: string
  time_from: string | null
  time_to: string | null
  weekdays: string
  months: string
}

type TariffVersionFormProps = {
  /** The task and the version it starts from. */
  dialog: NonNullable<VersionDialog>
  settings: AppSettings
  isPending: boolean
  /** A failure that belongs to no field: shown in the form, not only as a toast. */
  error?: string | null
  onCancel: () => void
  /** Whether anything was changed, for the pane's unsaved-input guard. */
  onDirtyChange: (dirty: boolean) => void
  onSubmitNewVersion: (id: string, payload: TariffVersionInput) => void
  onSubmitDuplicate: (id: string, payload: TariffVersionInput & { name: string }) => void
  onSubmitRename: (id: string, name: string) => void
}

function draftsFrom(source: TariffVersion): PeriodDraft[] {
  return bandsForDisplay(source.periods).map((period) => ({
    period_type: period.period_type,
    // A band is named by its label; dropping it here would leave the copy
    // showing a bare time window on the contract.
    label: period.label ?? '',
    price_chf_per_kwh: period.price_chf_per_kwh != null ? String(period.price_chf_per_kwh) : '',
    percentage: period.percentage != null ? String(period.percentage) : '',
    time_from: period.time_from ?? null,
    time_to: period.time_to ?? null,
    weekdays: period.weekdays ?? '',
    // Carried through the copy or the new version keeps the price and loses
    // the season it applied in, which prices the whole year at it.
    months: period.months ?? '',
  }))
}

function seedFor(dialog: NonNullable<VersionDialog>) {
  const { source, series, kind } = dialog
  const pricingMode: NonNullable<TariffVersion['feed_in_pricing_mode']> = source.feed_in_pricing_mode ?? 'floor'
  const role: FeedInRole = source.feed_in_role ?? 'base'
  const today = todayBusinessIso()
  const start = series.billing_mode === 'demand'
    ? dayjs(kind === 'new-version' && source.valid_from > today ? source.valid_from : today)
        .add(1, 'month').startOf('month').format('YYYY-MM-DD')
    : today
  return {
    validFrom: kind === 'rename' ? '' : start,
    name: kind === 'duplicate' ? '' : series.name,
    producerShare: source.producer_share_percent ?? '50',
    includeAddOns: source.include_feed_in_add_ons ?? false,
    localFloor: source.local_zero_floor ?? false,
    priceCap: source.grid_price_cap_percent ?? '',
    fixedPrice: source.price_chf_per_kw ?? source.fixed_price_chf ?? '',
    minimumPrice: source.minimum_price_chf_per_kwh ? String(source.minimum_price_chf_per_kwh) : '',
    pricingMode,
    marketSource: source.dynamic_source ?? '',
    rmpSource: source.rmp_source ?? '',
    role,
    periods: draftsFrom(source),
  }
}

/**
 * Schedule a price change, duplicate a tariff or rename it, in the detail
 * pane. Prices start from the source version, because a new version almost
 * always exists to change them and retyping HT/NT bands from scratch would be
 * busywork. Mount it fresh for each task.
 */
export function TariffVersionForm({
  dialog,
  settings,
  isPending,
  error = null,
  onCancel,
  onDirtyChange,
  onSubmitNewVersion,
  onSubmitDuplicate,
  onSubmitRename,
}: TariffVersionFormProps) {
  const { t } = useTranslation()
  const formId = useId()
  const formRef = useRef<HTMLFormElement>(null)
  useFocusFirstField(formRef)
  const seed = useMemo(() => seedFor(dialog), [dialog])
  const [validFrom, setValidFrom] = useState(seed.validFrom)
  const [name, setName] = useState(seed.name)
  const [producerShare, setProducerShare] = useState(seed.producerShare)
  const [includeAddOns, setIncludeAddOns] = useState(seed.includeAddOns)
  const [localFloor, setLocalFloor] = useState(seed.localFloor)
  const [priceCap, setPriceCap] = useState(seed.priceCap)
  // Unreadable input reports an empty value, which would otherwise pass as no cap.
  const [capInvalid, setCapInvalid] = useState(false)
  const [checkShare, setCheckShare] = useState(false)
  const [fixedPrice, setFixedPrice] = useState(seed.fixedPrice)
  const [minimumPrice, setMinimumPrice] = useState(seed.minimumPrice)
  const [pricingMode, setPricingMode] = useState(seed.pricingMode)
  const [marketSource, setMarketSource] = useState(seed.marketSource)
  const priorFloor = useRef(seed.minimumPrice)
  const [rmpSource, setRmpSource] = useState(seed.rmpSource)
  const [confirmed, setConfirmed] = useState(false)
  const [role, setRole] = useState<FeedInRole>(seed.role)
  const [periods, setPeriods] = useState<PeriodDraft[]>(seed.periods)

  const monthNames = MONTH_KEYS.map((key) => t(`pages.tariffs.monthsShort.${key}` as Parameters<typeof t>[0]))
  const dayNames = WEEKDAY_KEYS.map((key) => t(`pages.tariffs.weekdaysShort.${key}` as Parameters<typeof t>[0]))

  const { kind, series, source } = dialog
  const isFeedInEnergy = series.billing_mode === 'energy' && series.energy_type === 'feed_in'
  const isPremium = isFeedInEnergy && pricingMode === 'statutory_premium'
  const isDynamic = isPremium || Boolean(source.dynamic_source)
  // A percentage tariff carries the same kind of bands an energy tariff does
  // (§5.7) — it is never dynamic, so no `!isDynamic` guard is needed for it.
  const isPercentage = series.billing_mode === 'percentage_of_energy'
  const usesPeriods = (series.billing_mode === 'energy' && !isDynamic) || isPercentage
  const isFixedShare = series.billing_mode === 'fixed_share'
  const usesFixedPrice = !usesPeriods && !isDynamic && !isFixedShare
  const usesMinimumPrice = isDynamic && isFeedInEnergy

  const needsSources = isFeedInEnergy && kind !== 'rename'
  const sourcesQuery = useTariffSources(needsSources)
  const sources = sourcesQuery.data ?? []
  const choices = feedInChoices(sources, isPremium, source)
  const { marketSources } = choices
  const offersPremium = isFeedInEnergy && choices.offersPremium
  const offersRole = isFeedInEnergy && choices.offersRole
  const inherited = sources.find(candidate => candidate.id === seed.marketSource)
  const disabledFloor = !isPremium && inherited?.enabled === false && isMarketPriceSource(inherited)
  const marketUnavailable = isPremium && !marketSources.length
  const staleMarket = isPremium && Boolean(marketSource) && !marketSources.some(candidate => candidate.id === marketSource)

  function changeReference(id: string) {
    // A suggested minimum belongs to one technology's reference price.
    if (rmpSource && id !== rmpSource) setMinimumPrice('')
    setRmpSource(id)
    setConfirmed(false)
  }

  function selectCreatedSource(created: DynamicTariffSource) {
    if (isQuarterlyReferenceSource(created)) changeReference(created.id)
  }

  const editor = useSourceEditor(true, selectCreatedSource)
  const blocked = editor.open || (needsSources && (!sourcesQuery.data || marketUnavailable || staleMarket || disabledFloor))

  const isDirty = validFrom !== seed.validFrom
    || name !== seed.name
    || producerShare !== seed.producerShare || includeAddOns !== seed.includeAddOns || localFloor !== seed.localFloor
    || priceCap !== seed.priceCap
    || fixedPrice !== seed.fixedPrice
    || minimumPrice !== seed.minimumPrice
    || pricingMode !== seed.pricingMode
    || marketSource !== seed.marketSource
    || rmpSource !== seed.rmpSource
    || confirmed
    || role !== seed.role
    || JSON.stringify(periods) !== JSON.stringify(seed.periods)
    || editor.dirty
  useEffect(() => { onDirtyChange(isDirty) }, [isDirty, onDirtyChange])

  function changePricingMode(mode: string) {
    setConfirmed(false)
    const wasMarket = marketSources.some(candidate => candidate.id === seed.marketSource)
    if (mode === 'statutory_premium') {
      setPricingMode('statutory_premium')
      // A contractual floor cannot establish a statutory minimum.
      priorFloor.current = minimumPrice
      setMinimumPrice('')
      if (!wasMarket) setMarketSource('')
    } else {
      setPricingMode('floor')
      // Return to the original bands or series. A minimum only carries over
      // when the same market-price series is still in use.
      if (!wasMarket || marketSource !== seed.marketSource) setMinimumPrice(priorFloor.current)
      setMarketSource(seed.marketSource)
      // A reference price goes with the premium alone.
      setRmpSource('')
    }
  }

  function buildPayload(): TariffVersionInput {
    const payload: TariffVersionInput = { valid_from: validFrom }
    if (isFixedShare) {
      if (producerShare !== seed.producerShare) payload.producer_share_percent = producerShare
      if (includeAddOns !== seed.includeAddOns) payload.include_feed_in_add_ons = includeAddOns
      if (localFloor !== seed.localFloor) payload.local_zero_floor = localFloor
      if (priceCap !== seed.priceCap) payload.grid_price_cap_percent = priceCap || null
    }
    if (series.billing_mode === 'demand') payload.price_chf_per_kw = fixedPrice
    else if (usesFixedPrice) payload.fixed_price_chf = fixedPrice || null
    if (usesMinimumPrice) payload.minimum_price_chf_per_kwh = minimumPrice || null
    // Omitted values are copied from the source version.
    if (offersPremium) {
      payload.feed_in_pricing_mode = isPremium ? 'statutory_premium' : 'floor'
      payload.feed_in_settlement_confirmed = isPremium && confirmed
      payload.rmp_source = isPremium ? (rmpSource || null) : null
    }
    // A premium tariff is always the base remuneration.
    if (isPremium) {
      payload.dynamic_source = marketSource
      payload.feed_in_role = 'base'
    } else if (offersRole) payload.feed_in_role = role
    if (usesPeriods) {
      payload.periods = periods.map((period) => ({
        period_type: period.period_type,
        label: period.label,
        price_chf_per_kwh: isPercentage ? null : period.price_chf_per_kwh,
        percentage: isPercentage ? period.percentage : null,
        time_from: period.time_from || null,
        time_to: period.time_to || null,
        weekdays: period.weekdays,
        months: period.months,
      }))
    }
    return payload
  }

  function submit(event: React.FormEvent) {
    event.preventDefault()
    if (kind !== 'rename' && isFixedShare && !(validProducerShare(producerShare) && validPriceCap(priceCap))) {
      setCheckShare(true)
      setCapInvalid(!validPriceCap(priceCap))
      return
    }
    if (blocked || (kind !== 'rename' && isPremium && (!marketSource || !rmpSource || !confirmed))) return
    if (kind === 'rename') {
      onSubmitRename(source.id, name.trim())
      return
    }
    if (kind === 'duplicate') {
      onSubmitDuplicate(source.id, { ...buildPayload(), name: name.trim() })
      return
    }
    onSubmitNewVersion(source.id, buildPayload())
  }

  // The source supplies the prices. The chosen date determines which version, if any, ends.
  function scheduleHint() {
    if (kind !== 'new-version' || !validFrom) return null
    if (series.versions.some(version => version.valid_from === validFrom)) {
      return t('pages.tariffs.versions.startTaken', { date: formatShortDate(validFrom, settings) })
    }
    const previous = versionBefore(series.versions, validFrom)
    if (!previous) return null
    const dayBefore = dayjs(validFrom).subtract(1, 'day').format('YYYY-MM-DD')
    if (!previous.valid_to || previous.valid_to >= validFrom) {
      return t('pages.tariffs.versions.closesPrevious', { date: formatShortDate(dayBefore, settings) })
    }
    if (previous.valid_to === dayBefore) return null
    const gapStart = dayjs(previous.valid_to).add(1, 'day').format('YYYY-MM-DD')
    return t('pages.tariffs.versions.gapRemains', { range: validityRange(gapStart, dayBefore, settings) })
  }

  const hint = scheduleHint()
  const fixedAmount = Number(fixedPrice)
  const resultingPrices = series.billing_mode === 'demand'
    ? `${fixedPrice} CHF/kW/M`
    : isFixedShare
      ? fixedShareText(t, producerShare, localFloor, includeAddOns, Number(priceCap))
    : isPercentage
    ? periods.map(period => formatPercent(period.percentage)).join(' / ') || '—'
    : usesPeriods ? formatBandPrices(periods, t) : (fixedPrice.trim() && Number.isFinite(fixedAmount) ? formatChf(fixedAmount) : '—')
  const submitDisabled = isPending
    || (kind === 'rename' && (!name.trim() || name.trim() === series.name))
    || (kind === 'duplicate' && (!name.trim() || !validFrom))
    || (kind === 'new-version' && !validFrom)

  const submitLabel = isPending
    ? t('common.saving')
    : kind === 'new-version'
      ? t('pages.tariffs.versions.schedule')
      : kind === 'duplicate'
        ? t('pages.tariffs.versions.duplicate')
        : t('common.save')

  return (
    <div className="tariff-pane-form">
      {error && <Notice tone="error">{error}</Notice>}
      {needsSources && <SourceStatus query={sourcesQuery} marketUnavailable={marketUnavailable} />}
      {needsSources && disabledFloor && <Notice tone="warning">{t('pages.tariffs.apiErrors.marketSourceDisabled')}</Notice>}
      <form ref={formRef} id={formId} onSubmit={submit} className="form-grid" aria-busy={isPending || undefined}>
       <fieldset className="tariff-pane-fieldset" disabled={isPending || editor.open}>
        {kind === 'rename' && (
          <p className="muted grid-span-full m-0">
            {t('pages.tariffs.versions.renameHint', { count: series.version_count })}
          </p>
        )}

        {(kind === 'rename' || kind === 'duplicate') && (
          <label className="grid-span-full">
            <span>{t('pages.tariffs.form.name')}</span>
            <input value={name} onChange={(event) => setName(event.target.value)} required />
          </label>
        )}

        {kind !== 'rename' && (
          <label>
            <span>
              {kind === 'new-version'
                ? t('pages.tariffs.versions.effectiveFrom')
                : t('pages.tariffs.form.validFrom')}
            </span>
            <CivilDateInput
              value={validFrom || null}
              onChange={(iso) => setValidFrom(iso ?? '')}
            />
          </label>
        )}

        {hint && <p className="muted grid-span-full m-0">{hint}</p>}

        {kind === 'new-version' && validFrom && !isDynamic && (
          <p className="muted grid-span-full m-0">
            {t('pages.tariffs.versions.resultingPrices', {
              date: formatShortDate(validFrom, settings),
              prices: resultingPrices,
            })}
          </p>
        )}

        {kind !== 'rename' && isFixedShare && (
          <FixedShareFields
            share={{ value: producerShare, onChange: event => setProducerShare(event.target.value), onInvalid: event => { event.preventDefault(); setCheckShare(true) } }}
            addOns={{ checked: includeAddOns, onChange: event => setIncludeAddOns(event.target.checked) }}
            floor={{ checked: localFloor, onChange: event => setLocalFloor(event.target.checked) }}
            cap={{
              value: priceCap,
              onChange: event => setPriceCap(event.target.value),
              onInvalid: event => { event.preventDefault(); setCapInvalid(true) },
              onInput: event => { if (event.currentTarget.validity.valid) setCapInvalid(false) },
            }}
            invalid={checkShare && !validProducerShare(producerShare)}
            capInvalid={capInvalid} />
        )}

        {kind !== 'rename' && usesFixedPrice && (
          <label>
            <span>{t(series.billing_mode === 'demand' ? 'pages.tariffs.demand.rate' : 'pages.tariffs.versions.amountChf')}</span>
            <input
              type="number"
              min={series.billing_mode === 'demand' ? '0.00001' : undefined}
              step={series.billing_mode === 'demand' ? '0.00001' : '0.01'}
              value={fixedPrice}
              onChange={(event) => setFixedPrice(event.target.value)}
              required
            />
          </label>
        )}

        {kind !== 'rename' && offersPremium && (
          <PricingMode premium={isPremium} value={pricingMode} onChange={event => changePricingMode(event.target.value)} />
        )}

        {kind !== 'rename' && isPremium && (
          <>
            <MarketSource sources={marketSources} value={marketSource}
              onChange={event => { setMarketSource(event.target.value); setConfirmed(false) }} />
            <QuarterlyReference query={sourcesQuery} value={rmpSource} onChange={event => changeReference(event.target.value)} />
            {sourcesQuery.data && editor.button}
            <MinimumCalculator sources={sourcesQuery.data} reference={rmpSource}
              onMinimumChange={price => { setMinimumPrice(price); setConfirmed(false) }} />
          </>
        )}

        {kind !== 'rename' && usesMinimumPrice && (
          <MinimumPrice premium={isPremium} value={minimumPrice}
            onChange={event => { setMinimumPrice(event.target.value); setConfirmed(false) }} />
        )}

        {kind !== 'rename' && isPremium && (
          <SettlementConfirmation checked={confirmed} onChange={setConfirmed} />
        )}

        {kind !== 'rename' && offersRole && (
          <RemunerationRole value={role} onChange={event => setRole(event.target.value === 'add_on' ? 'add_on' : 'base')} />
        )}

        {kind !== 'rename' && usesPeriods && (
          <div className="grid-span-full">
            <strong>{t('pages.tariffs.versions.prices')}</strong>
            {periods.length === 0 ? (
              <p className="muted mt-05">
                <FontAwesomeIcon icon={faTriangleExclamation} fixedWidth />{' '}
                {t('pages.tariffs.versions.noPricesToCopy')}
              </p>
            ) : (
              <div className="tariff-version-price-list">
                {periods.map((period, index) => (
                  <label key={`${period.period_type}-${index}`} className="tariff-version-price-row">
                    <span className="tariff-band-name">{formatBandApplies(period, t, dayNames, monthNames)}</span>
                    {isPercentage ? (
                      <>
                        <input
                          type="number"
                          step="0.01"
                          min="0"
                          value={period.percentage}
                          onChange={(event) => setPeriods((current) => current.map(
                            (entry, entryIndex) => entryIndex === index
                              ? { ...entry, percentage: event.target.value }
                              : entry,
                          ))}
                          required
                        />
                        <span className="muted">%</span>
                      </>
                    ) : (
                      <>
                        <input
                          type="number"
                          step="0.00001"
                          value={period.price_chf_per_kwh}
                          onChange={(event) => setPeriods((current) => current.map(
                            (entry, entryIndex) => entryIndex === index
                              ? { ...entry, price_chf_per_kwh: event.target.value }
                              : entry,
                          ))}
                          required
                        />
                        <span className="muted">{t('pages.tariffs.chfPerKwh')}</span>
                      </>
                    )}
                  </label>
                ))}
              </div>
            )}
          </div>
        )}

       </fieldset>
      </form>
      {editor.section}
      <FormModalFooter
        disabled={blocked}
        formId={formId}
        onCancel={onCancel}
        isPending={submitDisabled}
        submitLabel={submitLabel}
        submitIcon={<FontAwesomeIcon icon={faCheck} fixedWidth />}
        cancelIcon={<FontAwesomeIcon icon={faXmark} fixedWidth />}
      />
    </div>
  )
}
