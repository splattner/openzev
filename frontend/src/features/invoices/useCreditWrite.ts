import { useMutation, useQueryClient } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import { useRef, useState } from 'react'
import { apiErrorPayload, formatApiError } from '../../lib/api/errors'
import { useAuth } from '../../lib/auth'
import { useToast } from '../../lib/toast'
import type { Invoice } from '../../types/api'
import { refreshCreditViews } from './refreshInvoiceViews'

/** A confirmation is submitted once, never queued for reconnect. */
export function useCreditWrite<Input, Result>(
    invoice: Invoice,
    write: (input: Input) => Promise<Result>,
    close: () => void,
    feedback: {
        success: (result: Result) => string
        failure: string
        unconfirmed: string
        conflict: 'invoice_credits_changed' | 'credit_balance_changed'
    },
) {
    const { isCurrentSession } = useAuth()
    const { pushToast } = useToast()
    const client = useQueryClient()
    const busy = useRef(false)
    const [warning, setWarning] = useState('')
    const mutation = useMutation({ mutationFn: write, networkMode: 'always', retry: false })

    function dismiss() {
        setWarning('')
        close()
    }

    async function submit(values: Input) {
        if (busy.current || !isCurrentSession()) return
        busy.current = true
        try {
            const result = await mutation.mutateAsync(values)
            if (!isCurrentSession()) return
            dismiss()
            pushToast(feedback.success(result), 'success')
            refreshCreditViews(client, invoice)
        } catch (error) {
            if (!isCurrentSession()) return
            const status = isAxiosError(error) ? error.response?.status : undefined
            if (!status || status >= 500) {
                // The refetch can remove the action and its dialog, e.g. after a reversal.
                setWarning(feedback.unconfirmed)
                pushToast(feedback.unconfirmed, 'error')
                refreshCreditViews(client, invoice)
                return
            }
            if (status === 409 && apiErrorPayload(error)?.code === feedback.conflict) {
                dismiss()
                refreshCreditViews(client, invoice)
            }
            pushToast(formatApiError(error, feedback.failure), 'error')
        } finally {
            busy.current = false
        }
    }

    return { submit, dismiss, warning, isPending: mutation.isPending }
}
