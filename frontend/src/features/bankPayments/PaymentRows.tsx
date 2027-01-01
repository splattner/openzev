import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faBan } from '@fortawesome/free-solid-svg-icons'
import type { MouseEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { PageSkeleton } from '../../components/PageSkeleton'
import { ResponsiveTableHead, ResponsiveTableSheet, SortableHeader } from '../../components/tableSorting'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import type { PaymentOrder } from '../../lib/api/bankPayments'
import { formatChf, formatChfAmount } from '../../lib/numbers'
import type { BankTransaction } from '../../types/api'
import { canAssign, hasRemainder } from './bankPayments'

const signedAmount = (payment: BankTransaction) => Number(payment.amount) * (payment.is_reversal ? -1 : 1)

function dialogOpener(payment: BankTransaction, open: (payment: BankTransaction) => void) {
    return (event: MouseEvent<HTMLButtonElement>) => {
        // Safari leaves clicked buttons unfocused. Let the dialog remember its opener.
        event.currentTarget.focus()
        open(payment)
    }
}

export function PaymentRows({ payments, canWrite, onAssign, onDismiss, ordering, onOrder, count }: {
    payments: BankTransaction[]
    ordering: PaymentOrder
    onOrder: (order: PaymentOrder) => void
    count: number
    canWrite: boolean
    onAssign: (payment: BankTransaction) => void
    onDismiss: (payment: BankTransaction) => void
}) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const labels = { payer: t('pages.bankPayments.col.payer'), amount: t('pages.bankPayments.col.amount') }
    const canSort = count > 1
    const header = (key: keyof typeof labels) => {
        const desc = `-${key}` as const
        return {
            direction: ordering === key ? 'asc' as const : ordering === desc ? 'desc' as const : false as const,
            onSort: canSort ? () => onOrder(ordering === key ? desc : ordering === desc ? undefined : key) : undefined,
        }
    }
    const canAct = canWrite && payments.some((payment) => payment.status === 'open')
    return (
        <ResponsiveTableSheet className="payment-rows" sort={canSort ? { labels, ordering, onOrder } : undefined}>
            {/* Explicit roles keep table semantics when narrow containers turn the table into cards. */}
            <table role="table" tabIndex={-1}>
                <ResponsiveTableHead role="rowgroup">
                    <tr role="row">
                        <SortableHeader {...header('payer')} role="columnheader" scope="col">{t('pages.bankPayments.col.payment')}</SortableHeader>
                        <th role="columnheader" scope="col">{t('pages.bankPayments.col.outcome')}</th>
                        <SortableHeader {...header('amount')} role="columnheader" scope="col" className="numeric">{labels.amount}</SortableHeader>
                        {canAct && <th role="columnheader" scope="col" className="invoice-actions-cell">{t('common.actions')}</th>}
                    </tr>
                </ResponsiveTableHead>
                <tbody role="rowgroup" aria-busy={!payments.length}>
                    {payments.map((payment) => (
                        <tr key={payment.id} role="row">
                            <td role="cell" className="invoice-row-who">
                                <span className="invoice-row-name">
                                    <strong>{payment.debtor_name || t('pages.bankPayments.unknownPayer')}</strong>
                                    {payment.is_reversal && <span className="muted">{t('pages.bankPayments.reversal')}</span>}
                                </span>
                                <span className="invoice-row-meta">
                                    <span>{formatShortDate(payment.booked_on, settings)}</span>
                                    {payment.remittance && <span>{payment.remittance}</span>}
                                    {payment.reference && <span>{t('pages.bankPayments.reference', { reference: payment.reference })}</span>}
                                </span>
                            </td>
                            <td role="cell" className="invoice-row-progress row-outcome"><PaymentOutcome payment={payment} /></td>
                            <td role="cell" className="numeric invoice-row-total">
                                {payment.currency} {formatChfAmount(signedAmount(payment))}
                                {payment.status === 'open' && !payment.is_reversal && Number(payment.remaining) < Number(payment.amount) && (
                                    <small className="muted">{t('pages.bankPayments.remaining', { amount: payment.currency + ' ' + formatChfAmount(Number(payment.remaining)) })}</small>
                                )}
                            </td>
                            {canAct && (
                                <td role="cell" className="invoice-actions-cell">
                                    <div className="invoice-row-actions">
                                        {canAssign(payment) && (
                                            <button
                                                type="button"
                                                className="button button-outline button-compact"
                                                onClick={dialogOpener(payment, onAssign)}
                                            >
                                                {t('pages.bankPayments.assign.action')}
                                            </button>
                                        )}
                                        <button
                                            type="button"
                                            className="button button-secondary button-destructive button-compact"
                                            onClick={dialogOpener(payment, onDismiss)}
                                        >
                                            <FontAwesomeIcon icon={faBan} fixedWidth />
                                            {hasRemainder(payment) ? t('pages.bankPayments.dismiss.rest') : t('pages.bankPayments.dismiss.action')}
                                        </button>
                                    </div>
                                </td>
                            )}
                        </tr>
                    ))}
                </tbody>
            </table>
            {!payments.length && <PageSkeleton variant="tableRows" />}
        </ResponsiveTableSheet>
    )
}

/** Why a payment waits, where it went, or why it was closed. */
function PaymentOutcome({ payment }: { payment: BankTransaction }) {
    const { t } = useTranslation()
    return (
        <>
            {payment.status === 'open' && payment.reason && (
                <span>{t(`pages.bankPayments.reason.${payment.reason}`, { invoice: payment.invoice_number ?? '' })}</span>
            )}
            {payment.status === 'reversed' && <span>{t('pages.bankPayments.status.reversed')}</span>}
            {payment.status === 'booked' && payment.is_reversal && <span>{t('pages.bankPayments.status.booked')}</span>}
            {payment.status === 'dismissed' && <span>{payment.note || t('pages.bankPayments.dismissed')}</span>}
            {payment.payments.map((booking, index) => (
                <small key={index}>
                    <Link to={`/billing/invoices/${booking.invoice_id}`}>{booking.invoice_number}</Link>
                    {` ${formatChf(Number(booking.amount_chf))}`}
                </small>
            ))}
            {payment.status !== 'open' && payment.resolved_by_name && (
                <small className="muted">{t('pages.bankPayments.by', { name: payment.resolved_by_name })}</small>
            )}
        </>
    )
}
