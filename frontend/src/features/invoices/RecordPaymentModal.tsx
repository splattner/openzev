import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faMoneyBillWave } from '@fortawesome/free-solid-svg-icons'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { CivilDateInput } from '../../components/CivilDateInput'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { todayBusinessIso } from '../../lib/dates'
import { formatChf, parseChf } from '../../lib/numbers'
import type { RecordPaymentRequest } from '../../types/api'
import { useInvoiceAmount } from './invoiceAmounts'

type RecordPaymentModalProps = {
    isOpen: boolean
    isPending: boolean
    /** What is still owed; the amount defaults to it and may not exceed it. */
    outstandingChf?: string
    updatedAt?: string
    /** Invoice label for list context. */
    invoiceNumber?: string
    onClose: () => void
    onSubmit: (values: RecordPaymentRequest) => void
}

/** Books money received against a sent invoice, in full or in part (#388). */
export function RecordPaymentModal({ isOpen, ...rest }: RecordPaymentModalProps) {
    const { t } = useTranslation()
    return (
        <FormModal isOpen={isOpen} title={t('pages.invoiceDetail.payments.recordTitle')} onClose={rest.onClose} size="xs">
            {/* Mounted per opening, so each one starts from the current outstanding amount. */}
            {isOpen ? <RecordPaymentForm {...rest} /> : null}
        </FormModal>
    )
}

function RecordPaymentForm({ isPending, outstandingChf: initialOutstanding, updatedAt, invoiceNumber, onClose, onSubmit }: Omit<RecordPaymentModalProps, 'isOpen'>) {
    const { t } = useTranslation()
    const today = todayBusinessIso()
    const [{ reviewedAt, outstandingChf }] = useState({ reviewedAt: updatedAt, outstandingChf: initialOutstanding })
    const limit = parseChf(outstandingChf)
    const [amount, setAmount] = useState(() => limit?.toFixed(2) ?? '')
    const [paidOn, setPaidOn] = useState<string | null>(today)
    const [note, setNote] = useState('')

    const stale = !reviewedAt || reviewedAt !== updatedAt || outstandingChf !== initialOutstanding
    const { value, focusEvents, error } = useInvoiceAmount(amount, outstandingChf ?? '', 'invoiceDetail.payments')
    const amountError = limit === null
        ? t('pages.invoiceDetail.payments.outstandingUnavailable')
        : stale ? undefined : error
    const disabled = limit === null || stale || !value || !paidOn

    const handleSubmit = (event: FormEvent) => {
        event.preventDefault()
        if (isPending || stale || limit === null || outstandingChf === undefined || !value || !paidOn) return
        onSubmit({
            expected_updated_at: reviewedAt, expected_outstanding_chf: outstandingChf,
            amount_chf: value, paid_on: paidOn, note: note.trim(),
        })
    }

    return (
        <form className="inline-form grid" onSubmit={handleSubmit} noValidate>
            {invoiceNumber ? (
                <p className="muted m-0 grid-span-full">
                    {t('pages.invoiceDetail.payments.invoiceContext', { number: invoiceNumber })}
                </p>
            ) : null}
            {stale ? (
                <p role="alert" className="text-error m-0 grid-span-full">{t('apiErrors.invoiceBalanceChanged')}</p>
            ) : limit !== null ? (
                <p className="muted m-0 grid-span-full">
                    {t('pages.invoiceDetail.payments.outstandingHint', { amount: formatChf(limit) })}
                </p>
            ) : null}
            <label>
                <span>{t('pages.invoiceDetail.payments.amount')}</span>
                <input
                    type="text"
                    inputMode="decimal"
                    {...focusEvents}
                    disabled={isPending}
                    value={amount}
                    onChange={(event) => setAmount(event.target.value)}
                    aria-invalid={amountError ? true : undefined}
                    aria-describedby={amountError ? 'record-payment-amount-error' : undefined}
                    required
                />
                {amountError ? <small id="record-payment-amount-error" className="text-error">{amountError}</small> : null}
            </label>
            <label>
                <span>{t('pages.invoiceDetail.payments.paidOn')}</span>
                <CivilDateInput disabled={isPending} value={paidOn} onChange={setPaidOn} maxDate={today} clearable={false} />
            </label>
            <label className="grid-span-full">
                <span>{t('pages.invoiceDetail.payments.note')}</span>
                <input
                    type="text"
                    maxLength={500}
                    disabled={isPending}
                    value={note}
                    placeholder={t('pages.invoiceDetail.payments.notePlaceholder')}
                    onChange={(event) => setNote(event.target.value)}
                />
            </label>
            <FormModalFooter
                onCancel={onClose}
                isPending={isPending}
                disabled={disabled}
                submitIcon={<FontAwesomeIcon icon={faMoneyBillWave} fixedWidth />}
                submitLabel={t('pages.invoiceDetail.payments.record')}
            />
        </form>
    )
}
