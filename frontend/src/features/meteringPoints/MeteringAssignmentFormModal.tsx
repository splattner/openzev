import type { UseQueryResult } from '@tanstack/react-query'
import { useEffect, useRef, type Dispatch, type FormEvent, type SetStateAction } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Notice, QueryErrorNotice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { FormModal, useFormModalGuard } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { CivilDateInput } from '../../components/CivilDateInput'
import { formatParticipantName } from '../../lib/participantFormat'
import { assignmentChanges } from './useMeteringPointForms'
import type { MeteringPointAssignmentInput, Participant } from '../../types/api'

type MeteringAssignmentFormModalProps = {
  initial: MeteringPointAssignmentInput
  editing: boolean
  error: string
  title: string
  form: MeteringPointAssignmentInput
  participants: Participant[]
  isPending: boolean
  participantsQuery: UseQueryResult<Participant[]>
  onEditOpenEnded?: () => void
  onClose: () => void
  onSubmit: (event: FormEvent<HTMLFormElement>) => void
  setForm: Dispatch<SetStateAction<MeteringPointAssignmentInput>>
  submitLabel: string
}

function EditOpenAssignment({ onEdit, disabled }: { onEdit: () => void; disabled: boolean }) {
  const { t } = useTranslation()
  const guard = useFormModalGuard()
  return (
    <button type="button" className="button button-secondary button-compact" disabled={disabled} onClick={() => guard(onEdit)}>
      {t('pages.meteringPoints.editAssignTitle')}
    </button>
  )
}

export function MeteringAssignmentFormModal({
  initial,
  editing,
  error,
  title,
  form,
  participants,
  isPending,
  participantsQuery,
  onEditOpenEnded,
  onClose,
  onSubmit,
  setForm,
  submitLabel,
}: MeteringAssignmentFormModalProps) {
  const { t } = useTranslation()

  const endDateRef = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (editing) endDateRef.current?.focus()
  }, [editing])

  // A successful retry mounts the fields without editing the draft.
  const dirty = Object.keys(assignmentChanges(initial, form)).length > 0
  const hasParticipants = participants.length > 0

  return (
    <FormModal isOpen dirty={dirty} title={title} onClose={onClose} saving={isPending}>
      {error && <Notice tone="error">{error}</Notice>}
      {participantsQuery.isPaused && !error && <Notice tone="warning">{t('common.offlineSave')}</Notice>}
      {participantsQuery.isLoading && <PageSkeleton variant="lines" />}
      {participantsQuery.isError && !participantsQuery.isPaused && (
        <QueryErrorNotice query={participantsQuery} messageKey="common.participantsLoadFailed" hasContent={hasParticipants} />
      )}
      {participantsQuery.isSuccess && !participantsQuery.isPaused && !hasParticipants && (
        <div className="page-stack">
          <p className="m-0">{t('pages.meteringPoints.assignForm.noParticipants')}</p>
          <Link className="button button-primary" to="/participants">{t('pages.meteringPoints.emptyState.participantsAction')}</Link>
        </div>
      )}
      {hasParticipants && <form onSubmit={onSubmit} className="form-grid">
        {onEditOpenEnded && (
          <div className="grid-span-full">
            <Notice tone="warning" actions={<EditOpenAssignment onEdit={onEditOpenEnded} disabled={isPending} />}>
              {t('pages.meteringPoints.assignForm.openEndedWarning')}
            </Notice>
          </div>
        )}

        <label className="grid-span-full">
          <span>{t('pages.meteringPoints.assignForm.participant')}</span>
          <select
            disabled={isPending}
            value={form.participant}
            onChange={(event) => {
              const value = event.target.value
              setForm((previous) => ({ ...previous, participant: value }))
            }}
            required
          >
            <option value="">{t('pages.meteringPoints.assignForm.selectParticipant')}</option>
            {participants.map((participant) => (
              <option key={participant.id} value={participant.id}>
                {formatParticipantName(participant)}
              </option>
            ))}
          </select>
        </label>

        <label>
          <span>{t('pages.meteringPoints.assignForm.validFrom')}</span>
          <CivilDateInput
            disabled={isPending}
            value={form.valid_from || null}
            onChange={(iso) => setForm((previous) => ({ ...previous, valid_from: iso ?? '' }))}
          />
        </label>
        <label>
          <span>{t('pages.meteringPoints.assignForm.validTo')}</span>
          <CivilDateInput
            disabled={isPending}
            inputRef={endDateRef}
            value={form.valid_to || null}
            onChange={(iso) => setForm((previous) => ({ ...previous, valid_to: iso }))}
          />
        </label>

        <p className="muted grid-span-full m-0">
          {t('pages.meteringPoints.assignForm.validToHint')}
        </p>

        <label className="grid-span-full">
          <span>{t('pages.meteringPoints.assignForm.allocationMode')}</span>
          <select
            disabled={isPending}
            value={form.allocation_mode}
            onChange={(event) => {
              const value = event.target.value as MeteringPointAssignmentInput['allocation_mode']
              setForm((previous) => ({
                ...previous,
                allocation_mode: value,
              }))
            }}
          >
            <option value="personal">{t('pages.meteringPoints.assignForm.allocationModePersonal')}</option>
            <option value="community">{t('pages.meteringPoints.assignForm.allocationModeCommunity')}</option>
          </select>
        </label>
        <p className="muted grid-span-full m-0">
          {t('pages.meteringPoints.assignForm.allocationModeHint')}
        </p>

        <FormModalFooter
          onCancel={onClose}
          isPending={isPending}
          submitLabel={submitLabel}
          compact
        />
      </form>}
    </FormModal>
  )
}
