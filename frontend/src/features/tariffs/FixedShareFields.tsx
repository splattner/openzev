import type { ComponentProps } from 'react'
import { useTranslation } from 'react-i18next'
import { SupplyDemandGuidance } from '../../components/SupplyDemandExplanation'

export function FixedShareFields({ supply, share, addOns, floor, cap, invalid, capInvalid }: {
  supply?: boolean
  share: ComponentProps<'input'>
  addOns: ComponentProps<'input'>
  floor: ComponentProps<'input'>
  cap: ComponentProps<'input'>
  invalid: boolean
  capInvalid: boolean
}) {
  const { t } = useTranslation()
  return (
    <>
      {supply ? (
        <SupplyDemandGuidance />
      ) : <label className="grid-span-full">
        <span>{t('pages.tariffs.form.producerShare')}</span>
        <input type="number" step="0.01" min="0" max="100" required aria-invalid={invalid} {...share} />
        <span className="field-messages">
          <small className="muted">{t('pages.tariffs.form.shareHint')}</small>
          {invalid && <small className="field-error" role="alert">{t('pages.tariffs.form.shareError')}</small>}
        </span>
      </label>}
      <label className="checkbox-row grid-span-full">
        <input type="checkbox" {...addOns} />
        <span className="checkbox-row-text">
          <span>{t('pages.tariffs.form.includeAddOns')}</span>
          <small className="muted">{t('pages.tariffs.form.addOnsHint')}</small>
        </span>
      </label>
      <label className="checkbox-row grid-span-full">
        <input type="checkbox" {...floor} />
        <span>{t('pages.tariffs.form.localFloor')}</span>
      </label>
      <label className="grid-span-full">
        <span>{t('pages.tariffs.form.priceCap')}</span>
        <input type="number" step="0.01" min="0.01" max="100" aria-invalid={capInvalid} {...cap} />
        <span className="field-messages">
          <small className="muted">{t('pages.tariffs.form.capHint')}</small>
          {capInvalid && <small className="field-error" role="alert">{t('pages.tariffs.form.capError')}</small>}
        </span>
      </label>
      <small className="muted grid-span-full">
        {supply ? <>{t('supply.coverage')} {t('supply.risk')}</> : t('pages.tariffs.form.shareBounds')}
      </small>
    </>
  )
}
