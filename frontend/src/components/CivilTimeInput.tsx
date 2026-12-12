import { TimePicker } from '@mantine/dates'
import { useTranslation } from 'react-i18next'

interface CivilTimeInputProps {
    /** Time of day as `HH:mm` or `HH:mm:ss` (the API sends seconds); empty or null clears the field. */
    value: string | null
    /** `HH:mm`, or `''` when cleared. */
    onChange: (time: string) => void
    clearable?: boolean
    disabled?: boolean
}

/**
 * Keep the display and API value in 24-hour HH:mm format. A native time input can switch to a
 * 12-hour clock with the browser locale.
 */
export function CivilTimeInput({ value, onChange, clearable = true, disabled = false }: CivilTimeInputProps) {
    const { t } = useTranslation()
    return (
        <TimePicker
            format="24h"
            value={value ? value.slice(0, 5) : ''}
            onChange={(next) => onChange(next ? next.slice(0, 5) : '')}
            clearable={clearable}
            disabled={disabled}
            hoursInputLabel={t('common.timeHours')}
            minutesInputLabel={t('common.timeMinutes')}
        />
    )
}
