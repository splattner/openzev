import { useEffect, useId, useRef, useState, type AriaAttributes } from 'react'
import { apiErrorPayload, formatApiError, formatApiErrorRest } from '../lib/api/errors'

export type FormFieldFeedback = {
    error?: string
    errorId: string
    controlProps: Pick<AriaAttributes, 'aria-invalid' | 'aria-describedby'>
}

export function useFormErrors() {
    const formId = useId()
    const focusInvalid = useRef(false)
    const [fields, setFields] = useState<Record<string, string>>({})
    const [message, setMessage] = useState<string | null>(null)

    useEffect(() => {
        if (!focusInvalid.current) return
        const input = document.getElementById(formId)?.querySelector<HTMLElement>('[aria-invalid="true"]')
        // Mutation callbacks can render errors before controls are enabled again.
        if (!input || input.matches(':disabled')) return
        focusInvalid.current = false
        input.focus()
    })

    function setFieldErrors(errors: Record<string, string>) {
        focusInvalid.current = Object.values(errors).some(Boolean)
        setFields(errors)
    }

    function clearField(name: string) {
        setFields((previous) => {
            if (!(name in previous)) return previous
            const remaining = { ...previous }
            delete remaining[name]
            return remaining
        })
    }

    function reset() {
        setFieldErrors({})
        setMessage(null)
    }

    function showError(text: string) {
        setFieldErrors({})
        setMessage(text)
    }

    function field(name: string, descriptionId?: string, error = fields[name]): FormFieldFeedback {
        const errorId = `${formId}-${name}-error`
        return {
            error,
            errorId,
            controlProps: {
                'aria-invalid': error ? true : undefined,
                'aria-describedby': [descriptionId, error ? errorId : undefined].filter(Boolean).join(' ') || undefined,
            },
        }
    }

    function showApiError(error: unknown, fallback: string, fieldNames: readonly string[] = []) {
        const payload = { ...apiErrorPayload(error) }
        const errors: Record<string, string> = {}
        for (const name of fieldNames) {
            const value = payload[name]
            const messages = Array.isArray(value) ? value : [value]
            const text = messages.filter((entry): entry is string => typeof entry === 'string').join(' ')
            if (!text) continue
            errors[name] = text
            delete payload[name]
        }
        if (Object.keys(errors).length === 0) {
            showError(formatApiError(error, fallback))
            return
        }
        setFieldErrors(errors)
        setMessage(Object.keys(payload).length ? formatApiErrorRest(payload, fallback) : null)
    }

    return { formId, fields, field, message, setFieldErrors, clearField, reset, showError, showApiError }
}
