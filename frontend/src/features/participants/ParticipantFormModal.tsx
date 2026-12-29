import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { useEffect, useEffectEvent, useId, useRef, type ReactNode } from 'react'
import { Controller, useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { CivilDateInput } from '../../components/CivilDateInput'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { QueryErrorNotice } from '../../components/Notice'
import { fetchBuildings, fetchParties } from '../../lib/api/zev'
import { queryKeys } from '../../lib/api/queryKeys'
import { TITLE_KEYS } from '../../lib/participantTitle'
import type { Building, Participant, ParticipantInput } from '../../types/api'
import {
  defaultParticipantFormValues,
  mapParticipantFormValuesToInput,
  mapParticipantToFormValues,
  participantFormSchema,
  type ParticipantFormValues,
} from './useParticipantForm'

type ParticipantFormModalProps = {
  isOpen: boolean
  title: string
  onClose: () => void
  onSubmit: (payload: ParticipantInput) => void
  initialParticipant?: Participant
  refreshWarning?: ReactNode
  selectedZevId: string
  isPending?: boolean
  /** Deep-link contract (`?focus=<id>&field=valid_to`): focus this field after the modal opens. */
  focusField?: 'valid_to' | null
}

export function ParticipantFormModal({
  isOpen,
  title,
  onClose,
  onSubmit,
  initialParticipant,
  refreshWarning,
  selectedZevId,
  isPending = false,
  focusField = null,
}: ParticipantFormModalProps) {
  const { t } = useTranslation()
  const form = useForm<ParticipantFormValues>({
    resolver: zodResolver(participantFormSchema),
    defaultValues: defaultParticipantFormValues,
  })
  const validToRef = useRef<HTMLButtonElement | null>(null)
  const validToErrorId = useId()
  const partyHintId = useId()
  const isCreate = !initialParticipant
  // "Same person as …": a new participation of an existing party (ADR 0028).
  const partiesQuery = useQuery({
    queryKey: queryKeys.zev.parties(selectedZevId),
    queryFn: () => fetchParties(selectedZevId),
    enabled: isOpen && isCreate && Boolean(selectedZevId),
  })
  // "Copy address from building" (#890): a participant often lives where the meters are.
  const buildingsQuery = useQuery({
    queryKey: queryKeys.zev.buildings(selectedZevId),
    queryFn: () => fetchBuildings(selectedZevId),
    enabled: isOpen && isCreate && Boolean(selectedZevId),
  })
  const addressBuildings = (buildingsQuery.data ?? []).filter((building) => building.address_line1.trim())
  const kind = useWatch({ control: form.control, name: 'kind' })
  const partyId = useWatch({ control: form.control, name: 'party' })
  const shared = Boolean(partyId)
  const parties = partiesQuery.data ?? []
  const selectedParty = parties.find(party => party.id === partyId)
  const unavailable = shared && !selectedParty
  const missing = unavailable && partiesQuery.isSuccess
  const needsEmail = selectedParty !== undefined && !selectedParty.email?.trim()

  const { dirtyFields, isSubmitted } = form.formState
  const resetForm = useEffectEvent(() => {
    const refreshing = isOpen && !!initialParticipant
    form.reset(initialParticipant ? mapParticipantToFormValues(initialParticipant) : defaultParticipantFormValues, {
      keepDirtyValues: refreshing,
      keepIsSubmitted: refreshing,
    })
    if (refreshing && isSubmitted) void form.trigger()
  })
  useEffect(() => { resetForm() }, [initialParticipant, isOpen])

  useEffect(() => {
    if (!isOpen || focusField !== 'valid_to') return
    const timer = window.setTimeout(() => validToRef.current?.focus(), 60)
    return () => window.clearTimeout(timer)
  }, [isOpen, focusField])

  function copyBuildingAddress(building: Building) {
    for (const field of ['address_line1', 'address_line2', 'postal_code', 'city'] as const) {
      form.setValue(field, building[field] ?? '', { shouldDirty: true })
    }
  }

  function submit(values: ParticipantFormValues) {
    if (unavailable) return
    const payload = mapParticipantFormValuesToInput(values, selectedZevId, initialParticipant)
    if (needsEmail) {
      if (!values.party_email_if_missing) {
        form.setError('party_email_if_missing', { message: t('pages.participants.csv.errors.email') }, { shouldFocus: true })
        return
      }
      payload.party_email_if_missing = values.party_email_if_missing
    }
    onSubmit(payload)
  }

  const titleOptions = [
    { value: '' as const, label: t('pages.zevs.titles.none') },
    ...TITLE_KEYS.map((k) => ({ value: k, label: t(`pages.zevs.titles.${k}` as Parameters<typeof t>[0]) })),
  ]

  return (
    <FormModal
      isOpen={isOpen}
      title={title}
      onClose={onClose}
      size="lg"
      dirty={isCreate ? undefined : Object.keys(dirtyFields).length > 0}
    >
      {refreshWarning && <div className="mb-1">{refreshWarning}</div>}
      <form onSubmit={form.handleSubmit(submit)} className="form-grid">
        {isCreate && partiesQuery.isError && (
          <div className="grid-span-full">
            <QueryErrorNotice query={partiesQuery} messageKey="pages.participants.form.contactsFailed" />
          </div>
        )}
        {isCreate && (shared || parties.length > 0) && (
          <label className="grid-span-full">
            <span>{t('pages.participants.form.sameParty')}</span>
            <select
              value={partyId}
              aria-invalid={missing || undefined}
              aria-describedby={selectedParty || missing ? partyHintId : undefined}
              onChange={(event) => {
                form.setValue('party', event.target.value)
                form.resetField('party_email_if_missing', { defaultValue: '' })
                form.clearErrors(['first_name', 'last_name', 'organisation_name', 'email'])
              }}
            >
              <option value="">{t('pages.participants.form.newParty')}</option>
              {unavailable && <option value={partyId} disabled>{t('pages.participants.form.unavailableOption')}</option>}
              {parties.map((party) => (
                <option key={party.id} value={party.id}>{party.display_name}</option>
              ))}
            </select>
            {!shared && <small className="muted">{t('pages.participants.form.samePartyHint')}</small>}
          </label>
        )}
        {missing ? (
          <p className="field-error grid-span-full m-0" role="alert" id={partyHintId}>
            {t('pages.participants.form.partyUnavailable')}
          </p>
        ) : needsEmail ? (
          <label className="grid-span-full">
            <span>{t('pages.participants.form.email')}</span>
            <input type="email" {...form.register('party_email_if_missing', { shouldUnregister: true })}
              required maxLength={254} aria-describedby={partyHintId} />
            <small id={partyHintId} className="muted">
              {selectedParty.requires_independent_login && <>{t('pages.participants.form.independentLogin')} </>}
              {t('pages.participants.form.partyNeedsEmail', { name: selectedParty.display_name })}
            </small>
          </label>
        ) : selectedParty && (
          <p id={partyHintId} className="muted grid-span-full m-0">
            {t('pages.participants.form.samePartyKept', { name: selectedParty.display_name })}{' '}
            <bdi style={{ overflowWrap: 'anywhere' }}>{selectedParty.email}</bdi>
          </p>
        )}
        {!isCreate && (
          <p className="muted grid-span-full m-0">{t('pages.participants.form.sharedPartyHint')}</p>
        )}
        {!shared && (<>
        <label>
          <span>{t('pages.participants.form.kind')}</span>
          <select {...form.register('kind')}>
            <option value="person">{t('pages.participants.kind.person')}</option>
            <option value="organisation">{t('pages.participants.kind.organisation')}</option>
          </select>
        </label>
        {kind === 'organisation' && (
          <label>
            <span>{t('pages.participants.form.organisationName')}</span>
            <input {...form.register('organisation_name')} required />
          </label>
        )}
        <label>
          <span>{t('pages.participants.form.title')}</span>
          <select {...form.register('title')}>
            {titleOptions.map((option) => (
              <option key={option.value || 'none'} value={option.value}>{option.label}</option>
            ))}
          </select>
        </label>
        <label>
          <span>{t(kind === 'organisation' ? 'pages.participants.form.contactFirstName' : 'pages.participants.form.firstName')}</span>
          <input {...form.register('first_name')} required={kind === 'person'} />
        </label>
        <label>
          <span>{t(kind === 'organisation' ? 'pages.participants.form.contactLastName' : 'pages.participants.form.lastName')}</span>
          <input {...form.register('last_name')} required={kind === 'person'} />
        </label>
        <label className="grid-span-full">
          <span>{t('pages.participants.form.nameAddition')}</span>
          <input {...form.register('name_addition')} />
          <small className="muted">{t('pages.participants.form.nameAdditionHint')}</small>
        </label>
        <label>
          <span>{t('pages.participants.form.email')}</span>
          <input type="email" {...form.register('email')} required />
        </label>
        <label>
          <span>{t('pages.participants.form.phone')}</span>
          <input {...form.register('phone')} />
        </label>
        {isCreate && addressBuildings.length === 1 && (
          <div className="grid-span-full">
            <button
              type="button"
              className="button button-secondary button-compact"
              onClick={() => copyBuildingAddress(addressBuildings[0])}
            >
              {t('pages.participants.form.copyFromBuildingNamed', { name: addressBuildings[0].name })}
            </button>
          </div>
        )}
        {isCreate && addressBuildings.length > 1 && (
          <label className="grid-span-full">
            <span>{t('pages.participants.form.copyFromBuilding')}</span>
            <select
              value=""
              onChange={(event) => {
                const building = addressBuildings.find((candidate) => candidate.id === event.target.value)
                if (building) copyBuildingAddress(building)
              }}
            >
              <option value="">{t('pages.participants.form.copyFromBuildingPlaceholder')}</option>
              {addressBuildings.map((building) => (
                <option key={building.id} value={building.id}>{building.name}</option>
              ))}
            </select>
          </label>
        )}
        <label className="grid-span-full">
          <span>{t('pages.participants.form.addressLine1')}</span>
          <input {...form.register('address_line1')} />
        </label>
        <label className="grid-span-full">
          <span>{t('pages.participants.form.addressLine2')}</span>
          <input {...form.register('address_line2')} />
        </label>
        <label>
          <span>{t('pages.participants.form.postalCode')}</span>
          <input {...form.register('postal_code')} />
        </label>
        <label>
          <span>{t('pages.participants.form.city')}</span>
          <input {...form.register('city')} />
        </label>
        </>)}
        <label>
          <span>{t('pages.participants.form.validFrom')}</span>
          <Controller
            control={form.control}
            name="valid_from"
            rules={{ deps: 'valid_to' }}
            render={({ field }) => (
              <CivilDateInput
                ariaLabel={t('pages.participants.form.validFrom')}
                value={field.value || null}
                onChange={(iso) => field.onChange(iso ?? '')}
                clearable={false}
              />
            )}
          />
        </label>
        <label>
          <span>{t('pages.participants.form.validTo')}</span>
          <Controller
            control={form.control}
            name="valid_to"
            render={({ field, fieldState }) => (
              <CivilDateInput
                ariaLabel={t('pages.participants.form.validTo')}
                value={field.value || null}
                onChange={(iso) => field.onChange(iso ?? '')}
                inputRef={(input) => {
                  validToRef.current = input
                  field.ref(input)
                }}
                error={fieldState.error?.message}
                errorId={validToErrorId}
                announceError={false}
              />
            )}
          />
        </label>
        <label>
          <span>{t('pages.participants.form.allocationWeight')}</span>
          <input type="number" step="any" min="0" placeholder="1" {...form.register('allocation_weight')} />
        </label>
        <p className="muted grid-span-full m-0">
          {t('pages.participants.form.allocationWeightHint')}
        </p>
        <label className="grid-span-full">
          <span>{t('pages.participants.form.notes')}</span>
          <textarea {...form.register('notes')} rows={3} />
        </label>

        {Object.keys(form.formState.errors).some((key) => key !== 'valid_to') && (
          <div className="error-banner grid-span-full">
            {form.formState.errors.organisation_name?.message
              || form.formState.errors.first_name?.message
              || form.formState.errors.last_name?.message
              || form.formState.errors.party_email_if_missing?.message
              || form.formState.errors.email?.message
              || form.formState.errors.valid_from?.message
              || form.formState.errors.allocation_weight?.message
              || t('common.error')}
          </div>
        )}

        <FormModalFooter
          onCancel={onClose}
          isPending={isPending}
          disabled={unavailable}
          submitLabel={initialParticipant ? t('pages.participants.saveParticipant')
            : needsEmail ? t('pages.participants.form.addEmailAndCreate') : t('common.create')}
        />
      </form>
    </FormModal>
  )
}
