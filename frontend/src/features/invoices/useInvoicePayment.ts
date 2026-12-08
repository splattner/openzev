import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { formatApiError } from '../../lib/api/errors'
import { deletePayment, markInvoicePaid, recordPayment } from '../../lib/api/invoices'
import { useAuth } from '../../lib/auth'
import { useToast } from '../../lib/toast'
import type { WriteScopeGuard } from '../../lib/useWriteScope'
import type { Invoice } from '../../types/api'
import type { RecordPaymentValues } from './RecordPaymentModal'
import { cacheUpdatedInvoice } from './refreshInvoiceViews'

type PaymentAction =
    | { kind: 'record'; values: RecordPaymentValues }
    | { kind: 'markPaid' }
    | { kind: 'remove'; paymentId: string }

const feedback = {
    record: { success: 'pages.invoiceDetail.payments.recorded', error: 'pages.invoiceDetail.payments.recordFailed' },
    markPaid: { success: 'pages.invoices.messages.markedPaid', error: 'pages.invoices.messages.markPaidFailed' },
    remove: { success: 'pages.invoiceDetail.payments.removed', error: 'pages.invoiceDetail.payments.removeFailed' },
}

export function useInvoicePayment(
    { scope, isCurrent, assertWritable }: WriteScopeGuard<string>,
    onChanged: (updated: Invoice) => void,
) {
    const { t } = useTranslation()
    const { pushToast } = useToast()
    const { isCurrentSession } = useAuth()
    const queryClient = useQueryClient()
    const busy = useRef(false)
    type Submission = { invoiceId: string; action: PaymentAction; scope: typeof scope; isCurrentSession: () => boolean }

    const payment = useMutation({
        mutationFn: ({ invoiceId, action, scope: submittedScope, isCurrentSession: sessionActive }: Submission) => {
            assertWritable(submittedScope)
            if (!sessionActive()) throw new Error(t('common.error'))
            switch (action.kind) {
                case 'record': return recordPayment(invoiceId, action.values)
                case 'markPaid': return markInvoicePaid(invoiceId)
                case 'remove': return deletePayment(invoiceId, action.paymentId)
            }
        },
        onSuccess: (updated, submitted) => cacheUpdatedInvoice(queryClient, updated, submitted.isCurrentSession),
    })

    async function submit(invoiceId: string, action: PaymentAction, onSaved?: () => void) {
        if (busy.current || !isCurrentSession()) return
        busy.current = true
        try {
            const updated = await payment.mutateAsync({ invoiceId, action, scope, isCurrentSession })
            if (!isCurrentSession()) return
            onChanged(updated)
            if (!isCurrent(scope)) return
            pushToast(t(feedback[action.kind].success), 'success')
            onSaved?.()
        } catch (error) {
            if (isCurrentSession() && isCurrent(scope)) {
                pushToast(formatApiError(error, t(feedback[action.kind].error)), 'error')
            }
        } finally {
            busy.current = false
        }
    }

    return {
        paymentPending: payment.isPending,
        markPaid: (id: string) => submit(id, { kind: 'markPaid' }),
        recordPayment: (id: string, values: RecordPaymentValues, onSaved: () => void) => submit(id, { kind: 'record', values }, onSaved),
        removePayment: (id: string, paymentId: string) => submit(id, { kind: 'remove', paymentId }),
    }
}
