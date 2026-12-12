import type { Ref } from 'react'
import { DatePickerInput } from '@mantine/dates'
import { toDayJsDateFormat, useAppSettings } from '../lib/appSettings'

interface CivilDateInputProps {
    /** Plain civil date as `YYYY-MM-DD`; empty string or null clears the field. */
    value: string | null
    onChange: (iso: string | null) => void
    /** Earliest/latest selectable civil date, as `YYYY-MM-DD`. Omit for no bound. */
    minDate?: string
    maxDate?: string
    /** Show the clear button. Turn off for a required field that must always hold a date. */
    clearable?: boolean
    /** Ref to the focusable trigger, e.g. to focus the field from a deep link. */
    inputRef?: Ref<HTMLButtonElement>
    disabled?: boolean
    /** Validation message and stable id for the focusable date trigger. */
    error?: string
    errorId?: string
    /** A form that focuses the invalid date can silence the inline live alert. */
    announceError?: boolean
    /** Names the field for assistive technology when no visible label is bound to it. */
    ariaLabel?: string
    /** Shown while empty, so an optional bound reads as open rather than missing. */
    placeholder?: string
}

/**
 * Keep civil dates as YYYY-MM-DD strings from API to picker. Converting to Date could shift the
 * day across time zones. Only the displayed label uses the user's date format.
 */
export function CivilDateInput({ value, onChange, minDate, maxDate, clearable = true, inputRef, disabled = false, error, errorId, announceError = true, ariaLabel, placeholder }: CivilDateInputProps) {
    const { settings } = useAppSettings()
    return (
        <DatePickerInput
            valueFormat={toDayJsDateFormat(settings.date_format_short)}
            value={value || null}
            onChange={onChange}
            minDate={minDate}
            maxDate={maxDate}
            clearable={clearable}
            disabled={disabled}
            ref={inputRef}
            aria-label={ariaLabel}
            placeholder={placeholder}
            error={error}
            errorProps={errorId ? { id: errorId, className: 'field-error', role: announceError ? 'alert' : undefined } : undefined}
        />
    )
}
