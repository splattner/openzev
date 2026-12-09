import type { FormFieldFeedback } from './useFormErrors'

export function FormFieldError({ error, errorId }: Pick<FormFieldFeedback, 'error' | 'errorId'>) {
    return error ? <small className="field-error" id={errorId}>{error}</small> : null
}
