import { useId } from 'react'
import { useFormState, type FieldPathByValue, type UseFormReturn } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { FormFieldError } from '../../components/FormFieldError'
import { numberError, type FeasibilityFormValues } from './useFeasibilityForm'

type Props = {
    form: UseFormReturn<FeasibilityFormValues>
    name: FieldPathByValue<FeasibilityFormValues, string>
    required?: boolean
    'aria-labelledby'?: string
}

export function FeasibilityNumberInput({ form, name, required = true, ...label }: Props) {
    const { t } = useTranslation()
    const errorId = useId()
    const state = useFormState({ control: form.control, name })
    const touched = form.getFieldState(name, state).isTouched
    const problem = required && touched ? numberError(name, form.getValues(name) ?? '') : null
    const years = name === 'horizon_years'
    const percent = name === 'self_consumption_rate_pct' || name === 'discount_rate_pct'
    return (
        <>
            <input
                type="number"
                {...form.register(name)}
                {...label}
                required={required}
                min={required ? (years ? 1 : 0) : undefined}
                max={years ? 50 : percent ? 100 : undefined}
                step={years ? 1 : 'any'}
                aria-invalid={problem ? true : undefined}
                aria-describedby={problem ? errorId : undefined}
            />
            {problem && <FormFieldError errorId={errorId} error={t(`pages.feasibility.form.${problem.key}`, { count: problem.count })} />}
        </>
    )
}
