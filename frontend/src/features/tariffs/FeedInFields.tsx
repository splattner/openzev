import { useId, useState, type ComponentProps } from 'react'
import { useTranslation } from 'react-i18next'
import { Notice } from '../../components/Notice'
import type { DynamicTariffSource } from '../../types/api'
import { isQuarterlyReferenceSource, type PremiumTechnology } from './dynamicSources'
import { calculateMinimum } from './feedInPricing'
import type { useTariffSources } from './useTariffSources'

type Sources = ReturnType<typeof useTariffSources>

export function SourceStatus({ query, marketUnavailable }: { query: Sources, marketUnavailable?: boolean }) {
  const { t } = useTranslation()
  if (query.isError) {
    return (
      <Notice tone={query.data ? 'warning' : 'error'} onRetry={() => void query.refetch()} isRetrying={query.isFetching}>
        {t(query.data ? 'pages.dynamicSources.refreshError' : 'pages.dynamicSources.loadError')}
      </Notice>
    )
  }
  if (!query.data) return <p role="status">{t('common.loading')}</p>
  return marketUnavailable ? <Notice tone="warning">{t('pages.tariffs.form.marketPriceUnavailable')}</Notice> : null
}

export function PricingMode({ premium, ...props }: ComponentProps<'select'> & { premium: boolean }) {
  const { t } = useTranslation()
  return (
    <label className="grid-span-full">
      <span>{t('pages.tariffs.form.feedInPricingMode')}</span>
      <select {...props}>
        <option value="floor">{t('pages.tariffs.form.feedInPricingModes.floor')}</option>
        <option value="statutory_premium">{t('pages.tariffs.form.feedInPricingModes.statutory_premium')}</option>
      </select>
      <small className="muted">
        {t(premium ? 'pages.tariffs.form.feedInPricingModeHintPremium' : 'pages.tariffs.form.feedInPricingModeHint')}
      </small>
      {premium && <small className="muted">{t('pages.tariffs.form.feedInAddOnHint')}</small>}
    </label>
  )
}

export function MarketSource({ sources, children, ...props }: ComponentProps<'select'> & { sources: DynamicTariffSource[] }) {
  const { t } = useTranslation()
  const selected = sources.find(source => source.id === props.value)
  return (
    <label className="grid-span-full">
      <span>{t('pages.tariffs.form.marketPriceSource')}</span>
      <select {...props} value={selected?.id ?? ''} disabled={!sources.length} required>
        <option value="">{t('pages.tariffs.form.sourcePlaceholder')}</option>
        {sources.map(source => <option key={source.id} value={source.id}>{source.label}</option>)}
      </select>
      {Boolean(props.value && sources.length && !selected) && (
        <small className="field-error" role="alert">{t('pages.tariffs.apiErrors.premiumMarketSource')}</small>
      )}
      {selected?.enabled === false && <small className="muted">{t('importDiagnostics.source_disabled', { name: selected.label })}</small>}
      {children}
    </label>
  )
}

export function QuarterlyReference({ query, children, ...props }: ComponentProps<'select'> & { query: Sources }) {
  const { t } = useTranslation()
  const references = query.data?.filter(isQuarterlyReferenceSource)
  const selected = references?.find(source => source.id === props.value)
  return (
    <label className="grid-span-full">
      <span>{t('pages.tariffs.form.rmpSource')}</span>
      <select {...props} value={selected?.id ?? ''} disabled={!query.data} required>
        <option value="">{t('pages.tariffs.form.sourcePlaceholder')}</option>
        {references?.map(source => (
          <option key={source.id} value={source.id}>
            {t(`pages.dynamicSources.bfeTechnologies.${source.tariff_name}` as Parameters<typeof t>[0])}
          </option>
        ))}
      </select>
      {selected?.enabled === false && <small className="muted">{t('importDiagnostics.source_disabled', { name: selected.label })}</small>}
      {query.isSuccess && references?.length === 0 && (
        <small className="muted">{t('pages.tariffs.form.rmpSourceMissing')}</small>
      )}
      {children}
    </label>
  )
}

export function MinimumPrice({ premium, children, ...props }: ComponentProps<'input'> & { premium: boolean }) {
  const { t } = useTranslation()
  return (
    <label className="grid-span-full">
      <span>{t(premium ? 'pages.tariffs.form.statutoryMinimum' : 'pages.tariffs.form.minimumPrice')}</span>
      <input {...props} type="number" step="0.00001" min={premium ? '0.00001' : '0'} required={premium}
        placeholder={t('pages.tariffs.form.minimumPricePlaceholder')} />
      <small className="muted">
        {t(premium ? 'pages.tariffs.form.statutoryMinimumHint' : 'pages.tariffs.form.minimumPriceHint')}
      </small>
      {children}
    </label>
  )
}

export function RemunerationRole(props: ComponentProps<'select'>) {
  const { t } = useTranslation()
  return (
    <label className="grid-span-full">
      <span>{t('pages.tariffs.form.feedInRole')}</span>
      <select {...props}>
        <option value="base">{t('pages.tariffs.form.feedInRoles.base')}</option>
        <option value="add_on">{t('pages.tariffs.form.feedInRoles.add_on')}</option>
      </select>
      <small className="muted">{t('pages.tariffs.form.feedInRoleHint')}</small>
    </label>
  )
}

function TechnologyCalculator({ technology, onMinimumChange }: {
  technology: PremiumTechnology
  onMinimumChange: (value: string) => void
}) {
  const { t } = useTranslation()
  const [capacity, setCapacity] = useState('')
  const [consumption, setConsumption] = useState('')
  const result = calculateMinimum(technology, capacity, consumption)
  const error = result.error ? t(result.error) : ''

  function recalculate(power: string, selfConsumption: string) {
    const next = calculateMinimum(technology, power, selfConsumption)
    setCapacity(power)
    setConsumption(next.needsConsumption ? selfConsumption : '')
    onMinimumChange(next.price ?? '')
  }

  return (
    <>
      <label className="grid-span-full">
        <span>{t(technology === 'pv' ? 'pages.tariffs.form.pvCapacity' : 'pages.tariffs.form.hydroCapacity')}</span>
        <input
          type="text"
          inputMode="decimal"
          maxLength={24}
          value={capacity}
          onChange={event => recalculate(event.target.value, consumption)}
          ref={input => { input?.setCustomValidity(error) }}
        />
        <small className="muted">{t('pages.tariffs.form.capacityHint')}</small>
        {error && <small className="field-error" role="alert">{error}</small>}
      </label>
      {result.needsConsumption && (
        <label className="grid-span-full">
          <span>{t('pages.tariffs.form.selfConsumption')}</span>
          <select value={consumption} required onChange={event => recalculate(capacity, event.target.value)}>
            <option value="">{t('pages.tariffs.form.chooseConsumption')}</option>
            <option value="yes">{t('common.yes')}</option>
            <option value="no">{t('common.no')}</option>
          </select>
        </label>
      )}
    </>
  )
}

/** Suggest the statutory minimum from the plant's capacity (Art. 12a EnV) for the chosen reference. */
export function MinimumCalculator({ sources, reference, onMinimumChange }: {
  sources: DynamicTariffSource[] | undefined
  reference: string
  onMinimumChange: (value: string) => void
}) {
  const technology = sources?.filter(isQuarterlyReferenceSource).find(source => source.id === reference)?.tariff_name
  return technology ? <TechnologyCalculator key={technology} technology={technology} onMinimumChange={onMinimumChange} /> : null
}

export function SettlementConfirmation({ checked, onChange }: { checked: boolean, onChange: (checked: boolean) => void }) {
  const { t } = useTranslation()
  const errorId = useId()
  const [invalid, setInvalid] = useState(false)
  return (
    <div className="grid-span-full">
      <label className="checkbox-row align-start">
        <input type="checkbox" required checked={checked}
          aria-invalid={invalid || undefined} aria-describedby={invalid ? errorId : undefined}
          onInvalid={event => {
            event.preventDefault()
            setInvalid(true)
            const box = event.currentTarget
            if (box.form?.querySelector('input:invalid, select:invalid, textarea:invalid') === box) box.focus()
          }}
          onChange={event => {
            setInvalid(false)
            onChange(event.target.checked)
          }}
        />
        <span>{t('pages.tariffs.form.settlementConfirmation')}</span>
      </label>
      {invalid && <small id={errorId} className="field-error" role="alert">{t('pages.tariffs.apiErrors.premiumSettlementRequired')}</small>}
    </div>
  )
}
