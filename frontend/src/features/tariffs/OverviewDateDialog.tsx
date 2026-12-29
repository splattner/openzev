import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faDownload } from '@fortawesome/free-solid-svg-icons'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { CivilDateInput } from '../../components/CivilDateInput'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { formatApiError } from '../../lib/api/errors'
import { useBusinessDate } from '../../lib/useBusinessDate'
import { ElcomComparison } from './ElcomComparison'
import { OverviewNoteField } from './OverviewNoteField'
import { saveOverviewNote } from './overviewNote'

type OverviewDateDialogProps = {
    isOpen: boolean
    onClose: () => void
    zevId: string
    savedNote: string
    /** A viewer can download, but cannot change the saved note. */
    readOnly: boolean
    /** The chosen date, as `YYYY-MM-DD`. */
    onSubmit: (asOf: string) => void
}

/** Asks which date the overview PDF of the valid tariffs is for, and what to say beside the prices. */
export function OverviewDateDialog({ isOpen, ...props }: OverviewDateDialogProps) {
    const { t } = useTranslation()
    return (
        <FormModal isOpen={isOpen} title={t('pages.tariffs.overviewPdf.dialog.title')} onClose={props.onClose} size="md">
            {isOpen ? <OverviewDateForm {...props} /> : null}
        </FormModal>
    )
}

function OverviewDateForm({ onClose, zevId, savedNote, readOnly, onSubmit }: Omit<OverviewDateDialogProps, 'isOpen'>) {
    const { t } = useTranslation()
    const queryClient = useQueryClient()
    const today = useBusinessDate()
    const [asOf, setAsOf] = useState(today)
    const [note, setNote] = useState(savedNote)

    const mutation = useMutation({
        mutationFn: () => saveOverviewNote(queryClient, zevId, note, savedNote),
        onSuccess: () => {
            onSubmit(asOf)
            onClose()
        },
    })

    const submit = (event: FormEvent) => {
        event.preventDefault()
        if (!mutation.isPending) mutation.mutate()
    }

    return (
        <form className="inline-form grid" onSubmit={submit} noValidate>
            <label className="grid-span-full">
                <span>{t('pages.tariffs.overviewPdf.dialog.asOf')}</span>
                <CivilDateInput value={asOf} onChange={(iso) => setAsOf(iso ?? today)} clearable={false} disabled={mutation.isPending} />
            </label>
            <ElcomComparison zevId={zevId} previewDate={asOf} />
            {(!readOnly || savedNote) && (
                <OverviewNoteField value={note} onChange={setNote} disabled={readOnly || mutation.isPending} />
            )}
            {mutation.isError && (
                <p role="alert" className="text-error grid-span-full m-0">
                    {formatApiError(mutation.error, t('pages.tariffs.overviewPdf.note.saveError'))}
                </p>
            )}
            <FormModalFooter
                onCancel={onClose}
                isPending={mutation.isPending}
                submitIcon={<FontAwesomeIcon icon={faDownload} fixedWidth />}
                submitLabel={t('pages.tariffs.overviewPdf.dialog.submit')}
            />
        </form>
    )
}
