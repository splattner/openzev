import { skipToken, useIsMutating, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { EmailTemplateMutationResponse, PdfTemplateMutationResponse, TemplateFieldGroup } from '../types/api'
import { useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { apiErrorPayload, formatApiError } from './api/errors'
import { useAuth } from './auth'
import { useToast } from './toast'

/** Keep local edits during background refreshes; accept clean server changes. */
export function useTemplateDraft<TData, TValue>(
    data: TData | undefined,
    busy: boolean,
    select: (data: TData) => TValue,
    equal: (left: TValue, right: TValue) => boolean,
) {
    const [draft, setDraft] = useState<TValue | null>(null)
    const [saved, setSaved] = useState<TValue | null>(null)
    const changed = saved !== null && draft !== null && !equal(draft, saved)

    useLayoutEffect(() => {
        if (!data || (busy && saved !== null) || changed) return
        const next = select(data)
        if (draft === null || !equal(draft, next)) setDraft(next)
        if (saved === null || !equal(saved, next)) setSaved(next)
    }, [data, busy, changed, draft, saved, select, equal])

    function accept(value: TValue) {
        setDraft(value)
        setSaved(value)
    }

    return { draft, setDraft, changed, accept }
}

type WriteResult = EmailTemplateMutationResponse | PdfTemplateMutationResponse

/** Writes outlive the tab that started them. Keep progress and late failures scoped to the template. */
export function useTemplateWrites<Draft, Result extends WriteResult>(
    queryKey: readonly string[],
    template: string,
    save: (draft: Draft) => Promise<Result>,
    reset: () => Promise<Result>,
) {
    const { t } = useTranslation()
    const { isCurrentSession } = useAuth()
    const { pushToast } = useToast()
    const client = useQueryClient()
    const saveKey = [...queryKey, 'save']
    const resetKey = [...queryKey, 'reset']
    const saving = useIsMutating({ mutationKey: saveKey }) > 0
    const resetting = useIsMutating({ mutationKey: resetKey }) > 0
    const [error, setError] = useState<{ message: string; subject: boolean } | null>(null)
    // Remember only a flag, never the discarded draft. Session changes clear the query client.
    const failureKey = ['template-write-failed', ...queryKey]
    const { data: failedAway } = useQuery<boolean>({ queryKey: failureKey, queryFn: skipToken, gcTime: Infinity })
    const mounted = useRef(false)
    useLayoutEffect(() => {
        mounted.current = true
        return () => { mounted.current = false }
    }, [])

    function clearError() {
        setError(null)
        if (failedAway) client.setQueryData(failureKey, false)
    }

    function reportError(cause: unknown) {
        if (!isCurrentSession()) return
        if (mounted.current) {
            setError({
                message: formatApiError(cause, t('common.error')),
                subject: apiErrorPayload(cause)?.code === 'email_template_subject_too_long',
            })
        } else {
            client.setQueryData(failureKey, true)
            pushToast(t('admin.templateWriteFailed', { template }), 'error')
        }
    }

    async function acceptResult(result: Result) {
        if (!isCurrentSession()) return
        await client.cancelQueries({ queryKey })
        if (!isCurrentSession()) return
        const previous = client.getQueryData<{ fields: TemplateFieldGroup[] }>(queryKey)
        if (previous) {
            client.setQueryData(queryKey, { ...result, fields: previous.fields })
        } else {
            // A very late response may have cancelled a reopened editor's first catalog request.
            void client.invalidateQueries({ queryKey, exact: true })
        }
        if ('template_key' in result) {
            // Reset active previews too: a failed refetch must not expose the old text for copying.
            void client.resetQueries({ queryKey, predicate: query => query.queryKey.length > queryKey.length })
        }
        pushToast(result.detail, 'success')
    }

    const saveMutation = useMutation({ mutationKey: saveKey, mutationFn: save, onSuccess: acceptResult, onError: reportError })
    const resetMutation = useMutation({ mutationKey: resetKey, mutationFn: reset, onSuccess: acceptResult, onError: reportError })

    return {
        saving, resetting, busy: saving || resetting,
        error, failedAway, clearError,
        save(draft: Draft, accept: (result: Result) => void) {
            clearError()
            saveMutation.mutate(draft, { onSuccess: result => { if (isCurrentSession()) accept(result) } })
        },
        async reset(accept: (result: Result) => void) {
            clearError()
            try {
                const result = await resetMutation.mutateAsync()
                if (isCurrentSession() && mounted.current) accept(result)
            } catch {
                // reportError already surfaced the rejection.
            }
        },
    }
}
