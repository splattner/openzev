import { useTranslation } from 'react-i18next'
import { OVERVIEW_NOTE_MAX_LENGTH } from './overviewNote'

type OverviewNoteFieldProps = {
    value: string
    onChange: (note: string) => void
    disabled?: boolean
}

export function OverviewNoteField({ value, onChange, disabled }: OverviewNoteFieldProps) {
    const { t } = useTranslation()
    return (
        <label className="overview-note-field grid-span-full">
            <span>{t('pages.tariffs.overviewPdf.note.label')}</span>
            <textarea
                rows={4}
                maxLength={OVERVIEW_NOTE_MAX_LENGTH}
                value={value}
                onChange={(event) => onChange(event.target.value)}
                disabled={disabled}
            />
            <small className="muted">{t('pages.tariffs.overviewPdf.note.hint')}</small>
        </label>
    )
}
