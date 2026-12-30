import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useFormModalGuard, useFormModalSaving } from './FormModal'

type FormModalFooterProps = {
  /** Leaves the form; asked about first when a surrounding `FormModal` holds unsaved input. */
  onCancel: () => void
  isPending: boolean
  /** Disables submission when the form is invalid. */
  disabled?: boolean
  submitIcon?: ReactNode
  submitLabel?: ReactNode
  pendingLabel?: ReactNode
  cancelIcon?: ReactNode
  /** Replaces "Cancel", e.g. with "Close" while a request that closing does not stop is pending. */
  cancelLabel?: ReactNode
  /** Tighter top margin for the assignment modal variant. */
  compact?: boolean
  /** The form this footer submits, when it sits outside the form element. */
  formId?: string
}

type FormModalCancelButtonProps = {
  onCancel: () => void
  disabled?: boolean
  autoFocus?: boolean
  icon?: ReactNode
  label?: ReactNode
}

/** A hand-written Cancel for a `FormModal`: leaving asks first when there is unsaved input. */
export function FormModalCancelButton({ onCancel, disabled, autoFocus, icon, label }: FormModalCancelButtonProps) {
  const { t } = useTranslation()
  const guard = useFormModalGuard()
  const saving = useFormModalSaving()
  return (
    <button className="button button-secondary" type="button" autoFocus={autoFocus} onClick={() => guard(onCancel)} disabled={disabled || saving}>
      {icon}
      {label ?? t('common.cancel')}
    </button>
  )
}

export function FormModalFooter({ onCancel, isPending, disabled, submitIcon, submitLabel, pendingLabel, cancelIcon, cancelLabel, compact, formId }: FormModalFooterProps) {
  const { t } = useTranslation()
  const saving = useFormModalSaving()
  return (
    <div className={`dialog-actions grid-span-full ${compact ? 'mt-05' : 'mt-1'}`}>
      <FormModalCancelButton onCancel={onCancel} icon={cancelIcon} label={cancelLabel} />
      <button className="button button-primary" type="submit" form={formId} disabled={isPending || disabled}>
        {submitIcon}
        {(isPending ? pendingLabel ?? (saving ? t('common.saving') : undefined) : undefined) ?? submitLabel ?? t('common.save')}
      </button>
    </div>
  )
}
