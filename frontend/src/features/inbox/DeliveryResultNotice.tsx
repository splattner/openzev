import { useTranslation } from 'react-i18next'
import { Notice } from '../../components/Notice'
import type { DeliveryResult } from '../../types/api'

/** What a delivery did: how many rows, and how many recipients cannot see them yet. */
export function DeliveryResultNotice({ result }: { result: DeliveryResult }) {
  const { t } = useTranslation()
  const unconfirmed = result.email_queue_unconfirmed ?? []
  const skipped = result.email_queue_skipped ?? []
  const names = new Map(result.documents?.map(document => [document.id, document.participant_name]))
  const recipients = (ids: string[]) => ids.map(id => names.get(id) || t('inbox.result.unnamedRecipient')).join(', ')
  return (
    <>
      <div role="status" className="inbox-result">
        <p className="m-0"><strong>{t('inbox.result.delivered', { count: result.delivered })}</strong></p>
        {result.emailed > 0 && <p className="muted m-0">{t('inbox.result.emailed', { count: result.emailed })}</p>}
        {result.without_email > 0 && (
          <p className="muted m-0">{t('inbox.result.withoutEmail', { count: result.without_email })}</p>
        )}
        {result.without_account > 0 && (
          <p className="muted m-0">{t('inbox.result.withoutAccount', { count: result.without_account })}</p>
        )}
      </div>
      {(unconfirmed.length > 0 || skipped.length > 0) && (
        <Notice tone="warning">
          {unconfirmed.length > 0 && (
            <p className="doc-participant-cell m-0">
              {t('inbox.result.emailUnconfirmed', { count: unconfirmed.length, recipients: recipients(unconfirmed) })}
            </p>
          )}
          {skipped.length > 0 && (
            <p className="doc-participant-cell m-0">
              {t('inbox.result.emailSkipped', { count: skipped.length, recipients: recipients(skipped) })}
            </p>
          )}
          <p className="m-0">{t('inbox.result.doNotRepeat')}</p>
        </Notice>
      )}
    </>
  )
}
