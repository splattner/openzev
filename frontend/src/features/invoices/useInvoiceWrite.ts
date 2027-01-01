import { isAxiosError } from 'axios'
import { useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { apiErrorPayload, formatApiError } from '../../lib/api/errors'
import { approveInvoice, deletePayment, markInvoicePaid, recordPayment } from '../../lib/api/invoices'
import { queryKeys } from '../../lib/api/queryKeys'
import { useAuth } from '../../lib/auth'
import { useToast } from '../../lib/toast'
import type { WriteScopeGuard } from '../../lib/useWriteScope'
import type { Invoice, RecordPaymentRequest } from '../../types/api'
import { invoiceErrorText } from './paymentReference'
import { cacheUpdatedInvoice, refreshAfterInvoiceApproval } from './refreshInvoiceViews'

/** Refresh after navigation and show feedback only in the submitting view. */
function useInvoiceWrite<T>(
    { scope, isCurrent, assertWritable }: WriteScopeGuard<string>,
    write: (input: T) => Promise<Invoice>,
    refresh: (client: QueryClient, zevId: string, isCurrentSession: () => boolean) => void | Promise<void>,
    formatError: (error: unknown, fallback: string) => string = formatApiError,
    networkMode: 'online' | 'always' = 'online',
) {
    const { t } = useTranslation()
    const { pushToast } = useToast()
    const { isCurrentSession } = useAuth()
    const queryClient = useQueryClient()
    const busy = useRef(false)
    type Submission = { input: T; scope: typeof scope; isCurrentSession: () => boolean; refresh: typeof refresh }

    const mutation = useMutation({
        networkMode, retry: false,
        mutationFn: ({ input, scope: submittedScope, isCurrentSession: sessionActive }: Submission) => {
            assertWritable(submittedScope)
            if (!sessionActive()) throw new Error(t('common.error'))
            return write(input)
        },
        onSuccess: async (updated, submitted) => {
            const active = submitted.isCurrentSession
            await cacheUpdatedInvoice(queryClient, updated, active)
            if (active()) await submitted.refresh(queryClient, updated.zev, active)
        },
    })

    async function submit(
        input: T, feedback: { success: string; error: string }, closeDialog?: () => void,
        payment?: { invoiceId: string; refresh: () => void },
    ) {
        if (busy.current || !isCurrentSession()) return
        busy.current = true
        try {
            await mutation.mutateAsync({ input, scope, isCurrentSession, refresh })
            if (!isCurrentSession() || !isCurrent(scope)) return
            pushToast(t(feedback.success), 'success')
            closeDialog?.()
        } catch (error) {
            if (!isCurrentSession()) return
            const status = isAxiosError(error) ? error.response?.status : undefined
            const unconfirmed = !status || status >= 500
            const stale = status === 409 && apiErrorPayload(error)?.code === 'invoice_balance_changed'
            if (payment && (unconfirmed || stale)) {
                void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.detail(payment.invoiceId) })
                payment.refresh()
            }
            if (!isCurrent(scope)) return
            if (payment && stale) closeDialog?.()
            pushToast(payment && unconfirmed
                ? t('pages.invoiceDetail.payments.recordUnconfirmed')
                : formatError(error, t(feedback.error)), 'error')
        } finally {
            busy.current = false
        }
    }

    return { submit, isPending: mutation.isPending }
}

export function useInvoiceApproval(
    writeScope: WriteScopeGuard<string>,
    canApprove: (invoiceId: string) => boolean,
) {
    const { t } = useTranslation()
    const { submit, isPending } = useInvoiceWrite(writeScope, (invoiceId: string) => {
        if (!canApprove(invoiceId)) throw new Error(t('common.error'))
        return approveInvoice(invoiceId)
    }, refreshAfterInvoiceApproval, (error, fallback) => invoiceErrorText(t, error, fallback))

    return {
        isPending,
        mutate: (id: string) => submit(id, { success: 'pages.invoices.messages.approved', error: 'pages.invoices.messages.approveFailed' }),
    }
}

type PaymentAction =
    | { kind: 'record'; invoiceId: string; values: RecordPaymentRequest }
    | { kind: 'markPaid'; invoiceId: string }
    | { kind: 'remove'; invoiceId: string; paymentId: string }

const paymentFeedback = {
    record: { success: 'pages.invoiceDetail.payments.recorded', error: 'pages.invoiceDetail.payments.recordFailed' },
    markPaid: { success: 'pages.invoices.messages.markedPaid', error: 'pages.invoices.messages.markPaidFailed' },
    remove: { success: 'pages.invoiceDetail.payments.removed', error: 'pages.invoiceDetail.payments.removeFailed' },
}

export function useInvoicePayment(writeScope: WriteScopeGuard<string>, onChanged: () => void) {
    const { submit, isPending } = useInvoiceWrite(writeScope, (action: PaymentAction) => {
        switch (action.kind) {
            case 'record': return recordPayment(action.invoiceId, action.values)
            case 'markPaid': return markInvoicePaid(action.invoiceId)
            case 'remove': return deletePayment(action.invoiceId, action.paymentId)
        }
    }, () => onChanged(), formatApiError, 'always')

    function submitPayment(action: PaymentAction, closeDialog?: () => void) {
        return submit(action, paymentFeedback[action.kind], closeDialog,
            action.kind === 'record' ? { invoiceId: action.invoiceId, refresh: onChanged } : undefined)
    }

    return {
        paymentPending: isPending,
        markPaid: (invoiceId: string) => submitPayment({ kind: 'markPaid', invoiceId }),
        recordPayment: (invoiceId: string, values: RecordPaymentRequest, closeDialog: () => void) =>
            submitPayment({ kind: 'record', invoiceId, values }, closeDialog),
        removePayment: (invoiceId: string, paymentId: string) => submitPayment({ kind: 'remove', invoiceId, paymentId }),
    }
}
