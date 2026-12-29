import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faDownload } from '@fortawesome/free-solid-svg-icons'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { CivilDateInput } from '../../components/CivilDateInput'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { useBusinessDate } from '../../lib/useBusinessDate'

type OverviewDateDialogProps = {
    isOpen: boolean
    onClose: () => void
    /** The chosen date, as `YYYY-MM-DD`. */
    onSubmit: (asOf: string) => void
}

/** Asks which date the overview PDF of the valid tariffs is for. */
export function OverviewDateDialog({ isOpen, onClose, onSubmit }: OverviewDateDialogProps) {
    const { t } = useTranslation()
    return (
        <FormModal isOpen={isOpen} title={t('pages.tariffs.overviewPdf.dialog.title')} onClose={onClose} size="sm">
            {isOpen ? <OverviewDateForm onClose={onClose} onSubmit={onSubmit} /> : null}
        </FormModal>
    )
}

function OverviewDateForm({ onClose, onSubmit }: Omit<OverviewDateDialogProps, 'isOpen'>) {
    const { t } = useTranslation()
    const today = useBusinessDate()
    const [asOf, setAsOf] = useState(today)

    const submit = (event: FormEvent) => {
        event.preventDefault()
        onSubmit(asOf)
        onClose()
    }

    return (
        <form className="inline-form grid" onSubmit={submit} noValidate>
            <label className="grid-span-full">
                <span>{t('pages.tariffs.overviewPdf.dialog.asOf')}</span>
                <CivilDateInput value={asOf} onChange={(iso) => setAsOf(iso ?? today)} clearable={false} />
            </label>
            <FormModalFooter
                onCancel={onClose}
                isPending={false}
                submitIcon={<FontAwesomeIcon icon={faDownload} fixedWidth />}
                submitLabel={t('pages.tariffs.overviewPdf.dialog.submit')}
            />
        </form>
    )
}
