import type { ComponentProps } from 'react'
import { useTranslation } from 'react-i18next'
import { Notice } from '../../components/Notice'
import { isQuarterlyReferenceSource } from './dynamicSources'
import type { useTariffSources } from './useTariffSources'

type Sources = ReturnType<typeof useTariffSources>

export function SourceStatus({ query }: { query: Sources }) {
  const { t } = useTranslation()
  if (query.isError) {
    return (
      <Notice tone={query.data ? 'warning' : 'error'} onRetry={() => void query.refetch()} isRetrying={query.isFetching}>
        {t(query.data ? 'pages.dynamicSources.refreshError' : 'pages.dynamicSources.loadError')}
      </Notice>
    )
  }
  return query.data ? null : <p role="status">{t('common.loading')}</p>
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

export function QuarterlyReference({ query, children, ...props }: ComponentProps<'select'> & { query: Sources }) {
  const { t } = useTranslation()
  const references = query.data?.filter(isQuarterlyReferenceSource)
  return (
    <label className="grid-span-full">
      <span>{t('pages.tariffs.form.rmpSource')}</span>
      <select {...props} disabled={!query.data} required>
        <option value="">{t('pages.tariffs.form.sourcePlaceholder')}</option>
        {references?.map(source => (
          <option key={source.id} value={source.id}>
            {t(`pages.dynamicSources.bfeTechnologies.${source.tariff_name}` as Parameters<typeof t>[0])}
          </option>
        ))}
      </select>
      <small className="muted">
        {t(query.isSuccess && references?.length === 0 ? 'pages.tariffs.form.rmpSourceMissing' : 'pages.tariffs.form.rmpSourceHint')}
      </small>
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
