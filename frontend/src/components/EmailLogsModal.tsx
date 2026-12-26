import type { ReactNode, RefObject } from 'react'
import type { EmailLog } from '../types/api'
import { paymentErrorText } from '../features/invoices/paymentReference'
import { formatDateTime, useAppSettings } from '../lib/appSettings'
import { useTranslation } from 'react-i18next'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faRotate, faXmark } from '@fortawesome/free-solid-svg-icons'
import { Badge } from './Badge'
import { FormModal } from './FormModal'

interface EmailLogsModalProps {
    invoiceNumber: string
    emailLogs?: EmailLog[]
    feedback?: ReactNode
    deliveryLink?: ReactNode
    onClose: () => void
    retry?: { logId: string; submit: () => void; pending: boolean }
    returnFocusRef?: RefObject<HTMLElement | null>
}

export function EmailLogsModal({
    invoiceNumber,
    emailLogs,
    feedback,
    deliveryLink,
    onClose,
    retry,
    returnFocusRef,
}: EmailLogsModalProps) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()

    const statusLabels: Record<string, string> = {
        pending: t('pages.invoices.emailLogs.status.pending'),
        sent: t('pages.invoices.emailLogs.status.sent'),
        failed: t('pages.invoices.emailLogs.status.failed'),
        unknown: t('pages.invoices.emailLogs.status.unknown'),
    }

    return (
        <FormModal
            isOpen
            dirty={false}
            title={t('pages.invoices.emailLogs.title', { number: invoiceNumber })}
            onClose={onClose}
            returnFocusRef={returnFocusRef}
        >
            {feedback}
            {emailLogs?.length === 0 && (
                <p className="email-logs-empty">{t('pages.invoices.emailLogs.empty')}</p>
            )}
            {!!emailLogs?.length && (
                <div className="email-logs-list">
                    {emailLogs.map((log) => (
                        <div key={log.id} className="email-log">
                            <div className="email-log-header">
                                <div className="email-log-recipient">
                                    <strong>{log.recipient}</strong>
                                    <div className="email-log-subject">
                                        {t('pages.invoices.emailLogs.subject', { subject: log.subject })}
                                    </div>
                                </div>
                                <Badge status={log.status} domain="email">
                                    {statusLabels[log.status] ?? statusLabels.unknown}
                                </Badge>
                            </div>

                            <div className="email-log-meta">
                                <div>{t('pages.invoices.emailLogs.queued')} {formatDateTime(log.created_at, settings)}</div>
                                {log.sent_at && <div>{t('pages.invoices.emailLogs.sent')} {formatDateTime(log.sent_at, settings)}</div>}
                            </div>

                            {log.status === 'unknown' && (
                                <p className="muted m-0">{t('pages.invoices.emailLogs.unknownHint')}</p>
                            )}
                            {(log.payment_error || log.error_code || log.error_message) && (
                                <div className="email-log-error">
                                    {paymentErrorText(t, log.payment_error) ?? (log.error_code
                                        ? t(`pages.invoices.emailLogs.errorCodes.${log.error_code}`)
                                        : log.error_message)}
                                </div>
                            )}

                            {retry && retry.logId === log.id && (
                                <button
                                    className="button button-primary button-compact"
                                    onClick={retry.submit}
                                    disabled={retry.pending}
                                    type="button"
                                >
                                    <FontAwesomeIcon icon={faRotate} fixedWidth />
                                    {retry.pending ? t('pages.invoices.emailLogs.retrying') : t('pages.billingEmails.retry')}
                                </button>
                            )}
                        </div>
                    ))}
                </div>
            )}

            <div className="actions-row actions-row-end actions-row-wrap email-logs-footer">
                {deliveryLink}
                <button className="button button-secondary" onClick={onClose} type="button">
                    <FontAwesomeIcon icon={faXmark} fixedWidth />
                    {t('common.close')}
                </button>
            </div>
        </FormModal>
    )
}
