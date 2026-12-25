import type { ComponentProps } from 'react'
import { useTranslation } from 'react-i18next'

export function FixedShareFields({ share, addOns, floor, invalid }: {
  share: ComponentProps<'input'>
  addOns: ComponentProps<'input'>
  floor: ComponentProps<'input'>
  invalid: boolean
}) {
  const { t } = useTranslation()
  return (
    <>
      <label className="grid-span-full">
        <span>{t('pages.tariffs.form.producerShare')}</span>
        <input type="number" step="0.01" min="0" max="100" required aria-invalid={invalid} {...share} />
        <span className="field-messages">
          <small className="muted">{t('pages.tariffs.form.shareHint')}</small>
          {invalid && <small className="field-error" role="alert">{t('pages.tariffs.form.shareError')}</small>}
        </span>
      </label>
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
      <small className="muted grid-span-full">{t('pages.tariffs.form.shareBounds')}</small>
    </>
  )
}
