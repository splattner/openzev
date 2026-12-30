import { Switch } from '@mantine/core'
import { type Dispatch, type FormEvent, type SetStateAction } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { METER_TYPE_OPTIONS } from '../../lib/options'
import type { Building, MeteringPointInput } from '../../types/api'

type MeteringPointFormModalProps = {
  isOpen: boolean
  title: string
  submitLabel: string
  form: MeteringPointInput
  isPending: boolean
  historyProtected?: boolean
  /** Field-keyed server validation errors, shown under their field. */
  fieldErrors?: Record<string, string>
  onClose: () => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  setForm: Dispatch<SetStateAction<MeteringPointInput>>
  /** The ZEV's buildings; the select shows only when there is more than one (#890). */
  buildings?: Building[]
}

export function MeteringPointFormModal({
  isOpen,
  title,
  submitLabel,
  form,
  isPending,
  historyProtected = false,
  fieldErrors = {},
  onClose,
  onSubmit,
  setForm,
  buildings = [],
}: MeteringPointFormModalProps) {
  const { t } = useTranslation()
  const secondaryError = fieldErrors.secondary_meter_id
  const meterIdError = fieldErrors.meter_id

  return (
    <FormModal isOpen={isOpen} title={title} onClose={onClose}>
      <form onSubmit={onSubmit} className="form-grid">
        {fieldErrors.gridBalance && <div className="grid-span-full">
          <Notice tone="error">
            {fieldErrors.gridBalance}{' '}
            <Link className="text-link" to="/dashboard?tab=grid-balance">{t('pages.gridBalance.title')}</Link>
          </Notice>
        </div>}
        <label>
          <span>{t('pages.meteringPoints.form.meterId')}</span>
          <input
            value={form.meter_id}
            aria-invalid={meterIdError ? true : undefined}
            aria-describedby={meterIdError ? 'metering-point-form-meter_id-error' : undefined}
            onChange={(event) => {
              const value = event.target.value
              setForm((previous) => ({ ...previous, meter_id: value }))
            }}
            required
          />
          {meterIdError && (
            <span className="field-error" id="metering-point-form-meter_id-error" role="alert">{meterIdError}</span>
          )}
        </label>

        <label>
          <span>{t('pages.meteringPoints.form.secondaryMeterId')}</span>
          <input
            value={form.secondary_meter_id ?? ''}
            aria-invalid={secondaryError ? true : undefined}
            aria-describedby={secondaryError ? 'metering-point-form-secondary_meter_id-error' : undefined}
            onChange={(event) => {
              const value = event.target.value
              setForm((previous) => ({ ...previous, secondary_meter_id: value }))
            }}
            placeholder={t('pages.meteringPoints.form.secondaryMeterIdPlaceholder')}
          />
          <span className="field-messages">
            <small className="muted">{t('pages.meteringPoints.form.secondaryMeterIdHint')}</small>
            {secondaryError && (
              <span className="field-error" id="metering-point-form-secondary_meter_id-error" role="alert">{secondaryError}</span>
            )}
          </span>
        </label>

        <label>
          <span>{t('pages.meteringPoints.form.meterType')}</span>
          <select
            value={form.meter_type}
            disabled={historyProtected}
            aria-describedby={historyProtected ? 'metering-point-history-hint' : undefined}
            onChange={(event) => {
              const value = event.target.value as MeteringPointInput['meter_type']
              setForm((previous) => ({
                ...previous,
                meter_type: value,
                // A consumption-only meter cannot have surplus behind it.
                has_behind_meter_generation: value === 'consumption' ? false : previous.has_behind_meter_generation,
              }))
            }}
          >
            {METER_TYPE_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {t(option.labelKey)}
              </option>
            ))}
          </select>
          <span className="field-messages">
            {historyProtected && (
              <small className="muted" id="metering-point-history-hint">{t('pages.meteringPoints.form.historyProtected')}</small>
            )}
            {fieldErrors.meter_type && <span className="field-error" role="alert">{fieldErrors.meter_type}</span>}
          </span>
        </label>

        <div className="grid-span-full">
          <Switch
            checked={form.is_active}
            onChange={(event) => {
              const checked = event.currentTarget.checked
              setForm((previous) => ({ ...previous, is_active: checked }))
            }}
            label={t('pages.meteringPoints.form.active')}
            description={t('pages.meteringPoints.form.activeHint')}
          />
        </div>

        {(form.meter_type === 'bidirectional' || form.meter_type === 'production') && (
          <div className="grid-span-full">
            <Switch
              checked={form.has_behind_meter_generation ?? false}
              onChange={(event) => {
                const checked = event.currentTarget.checked
                setForm((previous) => ({ ...previous, has_behind_meter_generation: checked }))
              }}
              label={t('pages.meteringPoints.form.behindMeterGeneration')}
              description={t('pages.meteringPoints.form.behindMeterGenerationHelp')}
            />
          </div>
        )}

        {buildings.length > 1 && (
          <label className="grid-span-full">
            <span>{t('pages.meteringPoints.form.building')}</span>
            <select
              value={form.building ?? ''}
              onChange={(event) => {
                const value = event.target.value
                setForm((previous) => ({ ...previous, building: value || undefined }))
              }}
              required
            >
              <option value="">{t('pages.meteringPoints.form.buildingPlaceholder')}</option>
              {buildings.map((building) => (
                <option key={building.id} value={building.id}>{building.name}</option>
              ))}
            </select>
          </label>
        )}

        <label className="grid-span-full">
          <span>{t('pages.meteringPoints.form.location')}</span>
          <input
            value={form.location_description ?? ''}
            onChange={(event) => {
              const value = event.target.value
              setForm((previous) => ({ ...previous, location_description: value }))
            }}
          />
        </label>

        <FormModalFooter
          onCancel={onClose}
          isPending={isPending}
          submitLabel={submitLabel}
        />
      </form>
    </FormModal>
  )
}
