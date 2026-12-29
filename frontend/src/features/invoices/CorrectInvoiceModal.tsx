import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faReceipt } from '@fortawesome/free-solid-svg-icons'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { formatChf } from '../../lib/numbers'
import type { CorrectInvoiceRequest, CreditKind } from '../../types/api'
import { useInvoiceAmount } from './invoiceAmounts'

type CorrectInvoiceModalProps = {
    isOpen: boolean
    isPending: boolean
    warning: string
    /** Maximum partial credit in CHF (payments less previous credits). */
    creditableChf: string
    /** Credit applied to the invoice that a reversal releases again (CHF); `0.00` when none. */
    creditAppliedChf: string
    /** A partial credit needs cash to credit; an invoice settled by credit alone can only be reversed. */
    canAdjust: boolean
    creditCount: number
    onClose: () => void
    onSubmit: (values: CorrectInvoiceRequest) => void
}

/** Corrects a paid invoice with a credit note: a full reversal or a partial credit (#388). */
export function CorrectInvoiceModal({ isOpen, ...rest }: CorrectInvoiceModalProps) {
    const { t } = useTranslation()
    return (
        <FormModal isOpen={isOpen} title={t('pages.invoiceDetail.credits.correctTitle')} onClose={rest.onClose} size="xs" saving={rest.isPending}>
            {/* Mounted per opening, so each one starts from the current creditable amount. */}
            {isOpen ? <CorrectInvoiceForm {...rest} /> : null}
        </FormModal>
    )
}

function CorrectInvoiceForm({ isPending, warning, creditableChf, creditAppliedChf, canAdjust, creditCount, onClose, onSubmit }: Omit<CorrectInvoiceModalProps, 'isOpen'>) {
    const { t } = useTranslation()
    const [kind, setKind] = useState<CreditKind>('reversal')
    const [reason, setReason] = useState('')
    const [amount, setAmount] = useState('')

    const cashCreditable = Number(creditableChf) > 0
    const creditApplied = Number(creditAppliedChf) > 0
    // Keep the reviewed count on retry even if a background read finds another note.
    const [expectedCreditCount] = useState(creditCount)
    const { value, focusEvents, error } = useInvoiceAmount(amount, creditableChf, 'invoiceDetail.credits')
    const stale = creditCount !== expectedCreditCount
    const notice = stale ? t('apiErrors.invoiceCreditsChanged') : warning
    const amountError = kind === 'adjustment' && !stale ? error : undefined
    const reasonMissing = reason.trim() === ''
    const disabled = stale || reasonMissing || (kind === 'adjustment' && (!canAdjust || !value))

    const handleSubmit = (event: FormEvent) => {
        event.preventDefault()
        if (isPending || disabled) return
        if (kind === 'adjustment') {
            if (!value) return
            onSubmit({ kind, reason: reason.trim(), amount_chf: value, expected_credit_count: expectedCreditCount })
        } else {
            onSubmit({ kind, reason: reason.trim() })
        }
    }

    return (
        <form className="inline-form grid" onSubmit={handleSubmit} noValidate>
            {notice && <p className="text-error m-0 grid-span-full" role="alert">{notice}</p>}
            <fieldset className="grid-span-full" disabled={isPending}>
                <legend>{t('pages.invoiceDetail.credits.kindLabel')}</legend>
                {(['reversal', 'adjustment'] as const).map((option) => (
                    <label key={option} style={{ display: 'flex', gap: '0.6rem', alignItems: 'flex-start' }}>
                        <input
                            type="radio"
                            name="correction-kind"
                            value={option}
                            checked={kind === option}
                            disabled={option === 'adjustment' && !canAdjust}
                            onChange={() => setKind(option)}
                        />
                        <span>
                            <strong>{t(`pages.invoiceDetail.credits.${option}`)}</strong>
                            <small className="muted" style={{ display: 'block' }}>
                                {option === 'reversal'
                                    ? cashCreditable
                                        ? t('pages.invoiceDetail.credits.reversalHint', { amount: formatChf(creditableChf) })
                                        : t('pages.invoiceDetail.credits.reversalNoCashHint')
                                    : canAdjust
                                        ? t('pages.invoiceDetail.credits.adjustmentHint')
                                        : t('pages.invoiceDetail.credits.adjustmentNoCashHint')}
                            </small>
                        </span>
                    </label>
                ))}
                {creditApplied && kind === 'reversal' ? (
                    <p className="muted m-0">
                        {t('pages.invoiceDetail.credits.releasesCredit', { amount: formatChf(creditAppliedChf) })}
                    </p>
                ) : null}
            </fieldset>
            {kind === 'adjustment' ? (
                <label className="grid-span-full">
                    <span>{t('pages.invoiceDetail.credits.amount')}</span>
                    <input
                        type="text"
                        inputMode="decimal"
                        {...focusEvents}
                        disabled={isPending}
                        value={amount}
                        onChange={(event) => setAmount(event.target.value)}
                        aria-invalid={amountError ? true : undefined}
                        aria-describedby="correct-invoice-amount-hint"
                        required
                    />
                    <small id="correct-invoice-amount-hint" className={amountError && amount !== '' ? 'text-error' : 'muted'}>
                        {amountError && amount !== ''
                            ? amountError
                            : t('pages.invoiceDetail.credits.creditableHint', { amount: formatChf(creditableChf) })}
                    </small>
                </label>
            ) : null}
            <label className="grid-span-full">
                <span>{t('pages.invoiceDetail.credits.reason')}</span>
                <textarea
                    rows={3}
                    maxLength={2000}
                    disabled={isPending}
                    value={reason}
                    placeholder={t('pages.invoiceDetail.credits.reasonPlaceholder')}
                    onChange={(event) => setReason(event.target.value)}
                    aria-invalid={reasonMissing && reason !== '' ? true : undefined}
                    required
                />
            </label>
            <FormModalFooter
                onCancel={onClose}
                isPending={isPending}
                disabled={disabled}
                submitIcon={<FontAwesomeIcon icon={faReceipt} fixedWidth />}
                submitLabel={t(kind === 'reversal' ? 'pages.invoiceDetail.credits.reversal' : 'pages.invoiceDetail.credits.submit')}
            />
        </form>
    )
}
