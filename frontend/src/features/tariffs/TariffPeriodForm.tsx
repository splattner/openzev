import { zodResolver } from '@hookform/resolvers/zod'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faCheck, faXmark } from '@fortawesome/free-solid-svg-icons'
import { useEffect, useId, useRef } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Notice } from '../../components/Notice'
import { useFocusFirstField } from './useFocusFirstField'
import { TariffBandFields, useWatchedBand } from './TariffBandFields'
import type { BandSeed } from './bandCoverage'
import { TariffBandCoverage } from './TariffBandCoverage'
import { FormModalFooter } from '../../components/FormModalFooter'
import type { Tariff, TariffPeriod, TariffPeriodInput } from '../../types/api'
import {
  defaultTariffPeriodFormValues,
  mapTariffPeriodFormValuesToInput,
  mapTariffPeriodToFormValues,
  tariffPeriodFormSchema,
  type TariffPeriodFormValues,
} from './useTariffForms'

type TariffPeriodFormProps = {
  /** A new band's starting values, from the coverage notice's offer. */
  seed?: BandSeed
  onSubmit: (payload: TariffPeriodInput) => void
  onCancel: () => void
  /** Whether anything was changed, for the pane's unsaved-input guard. */
  onDirtyChange: (dirty: boolean) => void
  initialPeriod?: TariffPeriod
  /** The version the band belongs to: the one the pane shows. */
  defaultTariffId?: string
  /** Energy and percentage-of-energy tariffs: the only two modes that take bands. */
  tariffs: Tariff[]
  /** Check for conflicts against other bands of the same tariff version. */
  periods: TariffPeriod[]
  isPending?: boolean
  /** A failure that belongs to no field: shown in the form, not only as a toast. */
  error?: string | null
}

export function TariffPeriodForm({
  seed,
  onSubmit,
  onCancel,
  onDirtyChange,
  initialPeriod,
  defaultTariffId,
  tariffs,
  periods,
  isPending = false,
  error = null,
}: TariffPeriodFormProps) {
  const { t } = useTranslation()
  const formId = useId()
  const formRef = useRef<HTMLFormElement>(null)
  useFocusFirstField(formRef)

  const owner = tariffs.find((tariff) => tariff.id === (initialPeriod?.tariff ?? defaultTariffId))
  const form = useForm<TariffPeriodFormValues>({
    resolver: zodResolver(tariffPeriodFormSchema),
    // Seeded once, when the form opens: a refetch of the list behind it must
    // not overwrite what is being typed.
    defaultValues: initialPeriod
      ? mapTariffPeriodToFormValues(initialPeriod, owner?.billing_mode ?? 'energy')
      : {
        ...defaultTariffPeriodFormValues,
        tariff: defaultTariffId ?? defaultTariffPeriodFormValues.tariff,
        billing_mode: owner?.billing_mode ?? 'energy',
        ...seed,
      },
  })

  const isDirty = form.formState.isDirty
  useEffect(() => { onDirtyChange(isDirty) }, [isDirty, onDirtyChange])

  function submit(values: TariffPeriodFormValues) {
    onSubmit(mapTariffPeriodFormValuesToInput(values, initialPeriod))
  }

  // The version's bands as they would be if this one were saved now.
  const { band, complete: draftComplete } = useWatchedBand(form.control)
  const siblings = periods.filter((period) => period.tariff === owner?.id && period.id !== initialPeriod?.id)
  // Coverage uses the same fallback order as billing, including legacy flat start times.
  const time_from = band.period_type === 'flat' && initialPeriod?.period_type === 'flat'
    ? initialPeriod.time_from : band.time_from
  const versionBands = [...siblings, { ...band, time_from, id: initialPeriod?.id }]

  return (
    <div className="tariff-pane-form">
      {error && <Notice tone="error">{error}</Notice>}
      {initialPeriod && <p className="muted m-0">{t('pages.tariffs.form.correctionHint')}</p>}
      <form ref={formRef} id={formId} onSubmit={form.handleSubmit(submit)} className="form-grid" aria-busy={isPending || undefined}>
       <fieldset className="tariff-pane-fieldset" disabled={isPending}>
        <TariffBandFields form={form} />
        {draftComplete && <TariffBandCoverage bands={versionBands} validity={owner} showCovered />}
       </fieldset>
      </form>
      <FormModalFooter
        formId={formId}
        onCancel={onCancel}
        isPending={isPending}
        submitLabel={isPending ? t('common.saving') : initialPeriod ? t('pages.tariffs.savePeriod') : t('pages.tariffs.createPeriod')}
        submitIcon={<FontAwesomeIcon icon={faCheck} fixedWidth />}
        cancelIcon={<FontAwesomeIcon icon={faXmark} fixedWidth />}
      />
    </div>
  )
}
