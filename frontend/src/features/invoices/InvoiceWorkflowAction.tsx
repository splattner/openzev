import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { InvoiceActionButton } from '../../components/InvoicePresentation'
import { IssueText } from '../../components/IssueText'
import { Notice } from '../../components/Notice'
import { markInvoiceSent, sendInvoiceEmail } from '../../lib/api/invoices'
import { invoiceErrorText, paymentErrorText } from './paymentReference'
import { queryKeys } from '../../lib/api/queryKeys'
import { useAuth } from '../../lib/auth'
import { useToast } from '../../lib/toast'
import { useWriteScope } from '../../lib/useWriteScope'
import type { Invoice } from '../../types/api'
import { getLatestEmailLog } from './emailLogs'
import { isDeliveryUnknown } from './invoiceRowState'
import { isAllowed, nextInvoiceWorkflowAction } from './invoiceStatus'
import { refreshInvoiceViews } from './refreshInvoiceViews'
import { useEmailDelivery } from './useEmailDelivery'
import { useInvoiceApproval } from './useInvoiceWrite'

export function InvoiceWorkflowAction({ invoice, canManage }: {
    invoice: Invoice
    canManage: boolean
}) {
    const { t } = useTranslation()
    const { user } = useAuth()
    const { pushToast } = useToast()
    const queryClient = useQueryClient()
    const writeScope = useWriteScope({
        selectedZevId: invoice.zev, accountId: user?.id, scopeKey: invoice.id, canWrite: canManage,
    }, t('common.error'))
    const { scope, isCurrent, assertWritable } = writeScope
    const refreshInvoice = useCallback(() => {
        // The correction preview shares this key prefix. Poll only the invoice.
        void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.detail(invoice.id), exact: true })
    }, [queryClient, invoice.id])
    const refreshRelated = useCallback(() => refreshInvoiceViews(queryClient), [queryClient])
    const rows = useMemo(() => [{ invoice }], [invoice])
    const delivery = useEmailDelivery({ rows, scope, refreshOverview: refreshInvoice, refreshRelated, showTimeoutToast: false })
    const latestLog = getLatestEmailLog(invoice)
    const nextAction = nextInvoiceWorkflowAction(invoice)
    const deliveryUnknown = isDeliveryUnknown(invoice)
    useEffect(() => {
        if (!canManage || nextAction !== 'send-email' || latestLog?.status !== 'pending') return
        if (delivery.hasTimedOut || delivery.isTracking(invoice.id)) return
        delivery.track([{ invoiceId: invoice.id, previousLogId: null }])
    }, [canManage, nextAction, latestLog?.status, delivery, invoice.id])
    const approval = useInvoiceApproval(writeScope, id =>
        id === invoice.id && !invoice.needs_data_review && nextAction === 'approve')
    const email = useMutation({
        mutationFn: ({ submittedScope }: {
            submittedScope: typeof scope; previousLogId: string | null
        }) => {
            assertWritable(submittedScope)
            if (nextAction !== 'send-email' || (invoice.needs_data_review && !deliveryUnknown)) throw new Error(t('common.error'))
            return sendInvoiceEmail(invoice.id)
        },
        onSuccess: (_result, { submittedScope, previousLogId }) => {
            if (!isCurrent(submittedScope)) { refreshInvoice(); return }
            delivery.track([{ invoiceId: invoice.id, previousLogId, announce: true }])
            refreshRelated()
            refreshInvoice()
            pushToast(t('pages.invoices.messages.emailQueued'), 'success')
        },
        onError: (error, { submittedScope }) => {
            if (isCurrent(submittedScope)) pushToast(invoiceErrorText(t, error, t('pages.invoices.messages.sendEmailFailed')), 'error')
        },
    })
    const markSent = useMutation({
        mutationFn: ({ submittedScope }: { submittedScope: typeof scope }) => {
            assertWritable(submittedScope)
            return markInvoiceSent(invoice.id)
        },
        onSuccess: (_result, { submittedScope }) => {
            refreshInvoice()
            refreshRelated()
            if (isCurrent(submittedScope)) pushToast(t('pages.invoices.markedSent'), 'success')
        },
        onError: (error, { submittedScope }) => {
            if (isCurrent(submittedScope)) pushToast(invoiceErrorText(t, error, t('pages.invoices.messages.markSentFailed')), 'error')
        },
    })
    // Sent invoices already have their next action in the payments card.
    if (!canManage || nextAction === null || nextAction === 'mark-paid') return null
    const sending = nextAction === 'send-email' && !delivery.hasTimedOut && (delivery.isTracking(invoice.id) || latestLog?.status === 'pending')
    const busy = approval.isPending || email.isPending || markSent.isPending || sending
    const sendEmail = () => email.mutate({ submittedScope: scope, previousLogId: latestLog?.id ?? null })
    const labelKey = nextAction === 'approve' ? 'approve' : sending || email.isPending ? 'sending' : 'sendEmail'
    if (nextAction === 'send-email' && deliveryUnknown && !sending && !delivery.hasTimedOut) {
        // Neither choice is recommended: only the recipient knows whether the email arrived.
        return (
            <div aria-busy={busy}>
                <Notice tone="warning" actions={<>
                    {isAllowed(invoice, 'mark_sent') && (
                        <button type="button" className="button button-secondary button-compact" disabled={busy} onClick={() => markSent.mutate({ submittedScope: scope })}>
                            {t('pages.invoices.markSent')}
                        </button>
                    )}
                    <button type="button" className="button button-secondary button-compact" disabled={busy} onClick={sendEmail}>
                        {t(email.isPending ? 'pages.invoices.sending' : 'pages.invoices.resendEmail')}
                    </button>
                </>}>
                    <div>
                        <p className="m-0"><IssueText tone="warning">{t('pages.invoices.issues.deliveryUnknown')}</IssueText></p>
                        <p className="m-0">{t('pages.invoices.deliveryUnknown')}</p>
                    </div>
                </Notice>
            </div>
        )
    }
    const failure = nextAction === 'send-email' && latestLog?.status === 'failed' && !sending && !delivery.hasTimedOut
        ? <p className="m-0"><IssueText>{paymentErrorText(t, latestLog.payment_error) ?? t('pages.invoices.issues.delivery')}</IssueText></p>
        : null
    // Corrections replace the ordinary action. Keep the result of a resend visible.
    if (invoice.needs_data_review && !sending && !delivery.hasTimedOut) return failure
    return (
        <div aria-busy={busy}>
            {delivery.hasTimedOut && <Notice tone="warning" onRetry={() => { refreshInvoice(); delivery.resumePolling() }}>{t('pages.invoices.messages.emailPollingTimeout')}</Notice>}
            {failure}
            <div className="actions-row actions-row-end">
                <InvoiceActionButton compact={false} action={{
                    label: t(`pages.invoices.${labelKey}`),
                    disabled: busy || delivery.hasTimedOut,
                    onClick: () => nextAction === 'approve'
                        ? approval.mutate(invoice.id)
                        : sendEmail(),
                }} />
            </div>
        </div>
    )
}
