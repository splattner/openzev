import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faHandHoldingDollar } from '@fortawesome/free-solid-svg-icons'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { CivilDateInput } from '../../components/CivilDateInput'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { todayBusinessIso } from '../../lib/dates'
import { formatChf, parseChf } from '../../lib/numbers'
import type { Credit, RefundCreditRequest } from '../../types/api'

type RefundCreditModalProps = {
    credit: Credit
    isPending: boolean
    warning: string
    onClose: () => void
    onSubmit: (values: RefundCreditRequest) => void
}

/** Books what remains of a credit note as paid out to the participant (#388). */
export function RefundCreditModal({ credit, isPending, warning, onClose, onSubmit }: RefundCreditModalProps) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const today = todayBusinessIso()
    const [refundedOn, setRefundedOn] = useState<string | null>(today)
    const [note, setNote] = useState('')

    const handleSubmit = (event: FormEvent) => {
        event.preventDefault()
        if (isPending || !refundedOn) return
        onSubmit({
            expected_remaining_chf: credit.remaining_chf, expected_refunded_chf: credit.refunded_chf,
            refunded_on: refundedOn, note: note.trim(),
        })
    }

    return (
        <FormModal isOpen title={t('pages.invoiceDetail.credits.refundTitle')} onClose={onClose} size="xs" saving={isPending}>
            <form className="inline-form grid" onSubmit={handleSubmit} noValidate>
                {warning && <p className="text-error m-0 grid-span-full" role="alert">{warning}</p>}
                <p className="m-0 grid-span-full">
                    <strong>{t('pages.invoiceDetail.credits.refundRemainder', {
                        number: credit.credit_number, amount: formatChf(credit.remaining_chf),
                    })}</strong>
                </p>
                {(parseChf(credit.refunded_chf) ?? 0) > 0 && (
                    <p className="m-0 grid-span-full">
                        {t('pages.invoiceDetail.credits.previousRefunds', {
                            amount: formatChf(credit.refunded_chf), date: formatShortDate(credit.refunded_on, settings),
                        })}
                    </p>
                )}
                <p className="muted m-0 grid-span-full">
                    {t('pages.invoiceDetail.credits.refundHint')}
                </p>
                <label className="grid-span-full">
                    <span>{t('pages.invoiceDetail.credits.refundDate')}</span>
                    <CivilDateInput disabled={isPending} value={refundedOn} onChange={setRefundedOn} maxDate={today} clearable={false} />
                </label>
                <label className="grid-span-full">
                    <span>{t('pages.invoiceDetail.credits.refundNote')}</span>
                    <input
                        type="text"
                        maxLength={500}
                        disabled={isPending}
                        value={note}
                        placeholder={t('pages.invoiceDetail.credits.refundNotePlaceholder')}
                        onChange={(event) => setNote(event.target.value)}
                    />
                </label>
                <FormModalFooter
                    onCancel={onClose}
                    isPending={isPending}
                    disabled={!refundedOn}
                    submitIcon={<FontAwesomeIcon icon={faHandHoldingDollar} fixedWidth />}
                    submitLabel={t('pages.invoiceDetail.credits.refundSubmit')}
                />
            </form>
        </FormModal>
    )
}
