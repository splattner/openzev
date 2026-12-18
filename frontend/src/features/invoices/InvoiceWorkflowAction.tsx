import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { InvoiceActionButton } from '../../components/InvoicePresentation'
import { IssueText } from '../../components/IssueText'
import { Notice } from '../../components/Notice'
import { sendInvoiceEmail } from '../../lib/api/invoices'
import { invoiceErrorText, paymentErrorText } from './paymentReference'
import { queryKeys } from '../../lib/api/queryKeys'
import { useAuth } from '../../lib/auth'
import { useToast } from '../../lib/toast'
import { useWriteScope } from '../../lib/useWriteScope'
import type { Invoice } from '../../types/api'
import { getLatestEmailLog } from './emailLogs'
import { nextInvoiceWorkflowAction } from './invoiceStatus'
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
        void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.detail(invoice.id) })
    }, [queryClient, invoice.id])
    const refreshRelated = useCallback(() => refreshInvoiceViews(queryClient), [queryClient])
    const rows = useMemo(() => [{ invoice }], [invoice])
    const delivery = useEmailDelivery({ rows, scope, refreshOverview: refreshInvoice, refreshRelated, showTimeoutToast: false })
    const latestLog = getLatestEmailLog(invoice)
    const observedPendingLog = useRef<string | null>(null)
    const nextAction = nextInvoiceWorkflowAction(invoice)
    useEffect(() => {
        if (!canManage || nextAction !== 'send-email' || latestLog?.status !== 'pending' || observedPendingLog.current === latestLog.id) return
        observedPendingLog.current = latestLog.id
        if (!delivery.isTracking(invoice.id)) delivery.track([{ invoiceId: invoice.id, previousLogId: null }])
    }, [canManage, nextAction, latestLog, delivery, invoice.id])
    const approval = useInvoiceApproval(writeScope, id =>
        id === invoice.id && !invoice.needs_data_review && nextAction === 'approve')
    const email = useMutation({
        mutationFn: ({ submittedScope }: {
            submittedScope: typeof scope; previousLogId: string | null
        }) => {
            assertWritable(submittedScope)
            if (invoice.needs_data_review || nextAction !== 'send-email') throw new Error(t('common.error'))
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
    // Sent invoices already have their next action in the payments card.
    if (!canManage || invoice.needs_data_review || nextAction === null || nextAction === 'mark-paid') return null
    const sending = nextAction === 'send-email' && !delivery.hasTimedOut && (delivery.isTracking(invoice.id) || latestLog?.status === 'pending')
    const busy = approval.isPending || email.isPending || sending
    const labelKey = nextAction === 'approve' ? 'approve' : sending || email.isPending ? 'sending' : 'sendEmail'
    return (
        <div aria-busy={busy}>
            {delivery.hasTimedOut && <Notice tone="warning" onRetry={() => { refreshInvoice(); delivery.resumePolling() }}>{t('pages.invoices.messages.emailPollingTimeout')}</Notice>}
            {nextAction === 'send-email' && latestLog?.status === 'failed' && !sending && !delivery.hasTimedOut && <p className="m-0"><IssueText>{paymentErrorText(t, latestLog.payment_error) ?? t('pages.invoices.issues.delivery')}</IssueText></p>}
            <div className="actions-row actions-row-end">
                <InvoiceActionButton compact={false} action={{
                    label: t(`pages.invoices.${labelKey}`),
                    disabled: busy || delivery.hasTimedOut,
                    onClick: () => nextAction === 'approve'
                        ? approval.mutate(invoice.id)
                        : email.mutate({ submittedScope: scope, previousLogId: latestLog?.id ?? null }),
                }} />
            </div>
        </div>
    )
}
