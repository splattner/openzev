import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import type { Participant } from '../../types/api'

type Audience = 'all' | 'selected'

export type Recipients =
  | { status: 'loading' }
  | { status: 'paused' }
  | { status: 'error'; retry: () => void; retrying: boolean }
  | { status: 'ready'; participants: readonly Participant[]; refreshing?: boolean }

export function useAudience(recipients: Recipients, requiresCurrent: boolean) {
  const [audience, setAudience] = useState<Audience>('all')
  const [selected, setSelected] = useState<string[]>([])
  const ready = recipients.status === 'ready'
  const empty = ready && recipients.participants.length === 0
  const available = ready && audience === 'selected'
    ? new Set(recipients.participants.map(participant => participant.id))
    : null
  const remaining = available ? selected.filter(id => available.has(id)) : selected
  const changed = remaining.length !== selected.length
  const blocked = !ready || recipients.refreshing || changed || (empty && (requiresCurrent || audience === 'selected'))
  return {
    audience,
    selected,
    blocked,
    missing: !blocked && audience === 'selected' && selected.length === 0,
    fields: { recipients, audience, selected, onAudienceChange: setAudience, onSelectedChange: setSelected, remaining, requiresCurrent },
  }
}

export function participantLabel(participant: Participant): string {
  return participant.display_name || participant.full_name || `${participant.first_name} ${participant.last_name}`.trim()
}

type AudienceFieldsProps = ReturnType<typeof useAudience>['fields'] & {
  /** Radio group name; unique per dialog on the page. */
  name: string
  allLabel: string
  disabled?: boolean
}

export function AudienceFields({
  recipients, remaining, requiresCurrent, audience, onAudienceChange, selected, onSelectedChange, name, allLabel, disabled,
}: AudienceFieldsProps) {
  const { t } = useTranslation()
  const changed = remaining.length !== selected.length
  const group = useRef<HTMLFieldSetElement>(null)
  // Retry and removal can replace the focused control. Leave focus alone if the user moved on.
  useEffect(() => {
    if (document.activeElement === document.body) {
      group.current?.querySelector<HTMLInputElement>('input:checked')?.focus()
    }
  }, [recipients.status, changed])

  const toggle = (id: string) =>
    onSelectedChange(selected.includes(id) ? selected.filter((value) => value !== id) : [...selected, id])

  if (recipients.status === 'paused') {
    return <p role="status" className="grid-span-full m-0">{t('inbox.offline')}</p>
  }
  if (recipients.status === 'loading') {
    return (
      <div className="grid-span-full" role="status" aria-label={t('inbox.audience.legend')} aria-busy="true">
        <span className="visually-hidden">{t('common.loading')}</span>
        <PageSkeleton variant="lines" />
      </div>
    )
  }
  if (recipients.status === 'error') {
    return (
      <div className="grid-span-full">
        <Notice tone="error" onRetry={recipients.retry} isRetrying={recipients.retrying} focusRetryIfLost>
          {t('common.participantsLoadFailed')}
        </Notice>
      </div>
    )
  }
  const { participants } = recipients
  if (!participants.length && (requiresCurrent || audience === 'all')) {
    return (
      <p className="grid-span-full m-0" role="status">
        {recipients.refreshing ? t('inbox.audience.refreshing')
          : requiresCurrent ? t('inbox.audience.empty') : `${t('inbox.audience.legend')} · ${allLabel}`}
      </p>
    )
  }

  return (
    <fieldset ref={group} className="grid-span-full inbox-fieldset" disabled={disabled}>
      <legend>{t('inbox.audience.legend')}</legend>
      {recipients.refreshing && <p role="status" className="muted m-0">{t('inbox.audience.refreshing')}</p>}
      {changed && (
        <Notice tone="warning" actions={
          <button type="button" className="button button-secondary button-compact" disabled={recipients.refreshing} onClick={() => onSelectedChange(remaining)}>
            {t('inbox.audience.removeUnavailable')}
          </button>
        }>
          {t('inbox.audience.changed')}
        </Notice>
      )}
      <label className="checkbox-row">
        <input type="radio" name={name} checked={audience === 'all'} onChange={() => onAudienceChange('all')} />
        <span>{allLabel}</span>
      </label>
      <label className="checkbox-row">
        <input type="radio" name={name} checked={audience === 'selected'} onChange={() => onAudienceChange('selected')} />
        <span>{t('inbox.audience.selected')}</span>
      </label>
      {audience === 'selected' && participants.length === 0 && <p role="status" className="m-0">{t('inbox.audience.empty')}</p>}
      {audience === 'selected' && participants.length > 0 && (
        <ul className="inbox-audience-list" aria-label={t('inbox.audience.participants')}>
          {participants.map((participant) => (
            <li key={participant.id}>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={selected.includes(participant.id)}
                  onChange={() => toggle(participant.id)}
                />
                <span>{participantLabel(participant)}</span>
              </label>
            </li>
          ))}
        </ul>
      )}
    </fieldset>
  )
}
