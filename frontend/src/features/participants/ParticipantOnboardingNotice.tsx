import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faXmark } from '@fortawesome/free-solid-svg-icons'
import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { CopyButton } from '../../components/CopyButton'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'

export type ParticipantOnboardingNoticeData = {
  participantName: string
  onboardingUrl: string
  onboardingExpiresAt?: string | null
  message: string
}

type ParticipantOnboardingNoticeProps = {
  notice: ParticipantOnboardingNoticeData
  onDismiss: () => void
}

/**
 * Treat the onboarding URL as a bearer credential. Clear it on dismissal or when the account,
 * community or write access changes.
 */
export function ParticipantOnboardingNotice({ notice, onDismiss }: ParticipantOnboardingNoticeProps) {
  const { t } = useTranslation()
  const { settings } = useAppSettings()
  const titleId = useId()

  return (
    <section className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '1rem', alignItems: 'flex-start', flexWrap: 'wrap' }}>
        <div>
          <h3 id={titleId} style={{ marginTop: 0, marginBottom: '0.5rem' }}>{t('pages.participants.onboardingLinkTitle')}</h3>
          <p className="muted mt-0">{notice.message}</p>
          <p style={{ marginBottom: '0.35rem' }}><strong>{notice.participantName}</strong></p>
          <div className="copy-row" style={{ margin: '0.2rem 0' }}>
            <code>{notice.onboardingUrl}</code>
            <CopyButton value={notice.onboardingUrl} labelId={titleId} />
          </div>
          {notice.onboardingExpiresAt && (
            <p className="muted" style={{ margin: '0.2rem 0' }}>
              {t('pages.participants.onboardingLinkExpires', { date: formatShortDate(notice.onboardingExpiresAt, settings) })}
            </p>
          )}
        </div>
        <div className="actions-row actions-row-wrap actions-row-end">
          <button className="button button-secondary button-compact" type="button" onClick={onDismiss}>
            <FontAwesomeIcon icon={faXmark} fixedWidth />
            {t('pages.participants.dismiss')}
          </button>
        </div>
      </div>
    </section>
  )
}
