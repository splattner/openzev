import { SortableHeader, useTableSorting } from '../../components/tableSorting'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faFilePdf, faHandHoldingDollar } from '@fortawesome/free-solid-svg-icons'
import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { formatApiError } from '../../lib/api/errors'
import { generateCreditPdf, openCreditPdf, refundCredit } from '../../lib/api/invoices'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { formatChf, formatChfAmount } from '../../lib/numbers'
import { useToast } from '../../lib/toast'
import type { Credit, Invoice } from '../../types/api'
import { InvoiceCorrectionButton } from './InvoiceCorrectionButton'
import { Badge } from '../../components/Badge'
import { isAllowed } from './invoiceStatus'
import { RefundCreditModal, type RefundCreditValues } from './RefundCreditModal'

/**
 * The credit notes issued for an invoice (#388) and, for managers, the
 * "Correct invoice" action that issues one. Hidden when there is nothing to
 * show and nothing to do.
 */
export function InvoiceCreditsCard({
    invoice,
    onChanged,
    onCreditChanged,
}: {
    invoice: Invoice
    /** Called with the invoice the server returned after a correction. */
    onChanged: (invoice: Invoice) => void
    /** Called after a credit note was refunded or its PDF queued, so the caller can reload what shows it. */
    onCreditChanged?: () => void
}) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { pushToast } = useToast()
    const [refunding, setRefunding] = useState<Credit | null>(null)

    const credits = invoice.credits ?? []
    const sorting = useTableSorting(credits, {
        number: row => row.credit_number,
        date: row => row.created_at,
        type: row => row.kind,
        amount: row => Number(row.amount_chf),
        remaining: row => Number(row.remaining_chf),
        statusCol: row => row.status,
        reasonCol: row => row.reason,
    })
    // While corrections await review, the review notice offers the correction instead.
    const canCorrect = isAllowed(invoice, 'correct') && !invoice.needs_data_review

    const refundMutation = useMutation({
        mutationFn: (values: RefundCreditValues) => refundCredit((refunding as Credit).id, values),
        onSuccess: () => {
            setRefunding(null)
            pushToast(t('pages.invoiceDetail.credits.refunded'), 'success')
            onCreditChanged?.()
        },
        onError: (error) => pushToast(formatApiError(error, t('pages.invoiceDetail.credits.refundFailed')), 'error'),
    })
    const pdfMutation = useMutation({
        mutationFn: (creditId: string) => openCreditPdf(creditId),
        onError: (error) => pushToast(formatApiError(error, t('pages.invoiceDetail.credits.pdfFailedToast')), 'error'),
    })

    const generateMutation = useMutation({
        mutationFn: (creditId: string) => generateCreditPdf(creditId),
        onSuccess: () => onCreditChanged?.(),
        onError: (error) => pushToast(formatApiError(error, t('pages.invoiceDetail.credits.pdfFailedToast')), 'error'),
    })

    if (credits.length === 0 && !canCorrect) return null

    return (
        <section className="card" aria-labelledby="invoice-credits-title">
            <div className="card-header">
                <h3 id="invoice-credits-title">{t('pages.invoiceDetail.credits.title')}</h3>
                {canCorrect ? (
                    <div className="actions-row actions-row-wrap">
                        <InvoiceCorrectionButton invoice={invoice} onChanged={onChanged} />
                    </div>
                ) : null}
            </div>

            {credits.length === 0 ? (
                <p className="muted m-0">{t('pages.invoiceDetail.credits.empty')}</p>
            ) : (
                <div className="table-scroll">
                    <table className="data-table">
                        <thead>
                            <tr>
                                <SortableHeader {...sorting.header('number')}>{t('pages.invoiceDetail.credits.number')}</SortableHeader>
                                <SortableHeader {...sorting.header('date')}>{t('pages.invoiceDetail.credits.date')}</SortableHeader>
                                <SortableHeader {...sorting.header('type')}>{t('pages.invoiceDetail.credits.type')}</SortableHeader>
                                <SortableHeader {...sorting.header('amount')} className="numeric">{t('pages.invoiceDetail.credits.amount')}</SortableHeader>
                                <SortableHeader {...sorting.header('remaining')} className="numeric">{t('pages.invoiceDetail.credits.remaining')}</SortableHeader>
                                <SortableHeader {...sorting.header('statusCol')}>{t('pages.invoiceDetail.credits.statusCol')}</SortableHeader>
                                <SortableHeader {...sorting.header('reasonCol')}>{t('pages.invoiceDetail.credits.reasonCol')}</SortableHeader>
                                <th><span className="visually-hidden">{t('common.actions')}</span></th>
                            </tr>
                        </thead>
                        <tbody>
                            {sorting.rows.map((credit) => (
                                <tr key={credit.id}>
                                    <td>{credit.credit_number}</td>
                                    <td>{formatShortDate(credit.created_at.slice(0, 10), settings)}</td>
                                    <td>{t(`pages.invoiceDetail.credits.kind.${credit.kind}`)}</td>
                                    <td className="numeric">{formatChfAmount(Number(credit.amount_chf))}</td>
                                    <td className="numeric">{formatChfAmount(Number(credit.remaining_chf))}</td>
                                    <td>
                                        <Badge status={credit.status} domain="credit">
                                            {t(`pages.invoiceDetail.credits.status.${credit.status}`)}
                                        </Badge>
                                        {(credit.applications ?? []).filter((a) => a.released_at === null).map((application) => (
                                            <small key={application.id} className="muted" style={{ display: 'block' }}>
                                                {t('pages.invoiceDetail.credits.appliedTo', {
                                                    invoice: application.invoice_number,
                                                    amount: formatChf(Number(application.amount_chf)),
                                                })}
                                            </small>
                                        ))}
                                    </td>
                                    <td>{credit.reason}</td>
                                    <td className="actions-cell">
                                        <div className="actions-cell-content">
                                            {credit.pdf_url ? (
                                                <button
                                                    type="button"
                                                    className="button button-secondary button-compact button-icon"
                                                    aria-label={t('pages.invoiceDetail.credits.openPdf', { number: credit.credit_number })}
                                                    title={t('pages.invoiceDetail.credits.openPdf', { number: credit.credit_number })}
                                                    disabled={pdfMutation.isPending}
                                                    onClick={() => pdfMutation.mutate(credit.id)}
                                                >
                                                    <FontAwesomeIcon icon={faFilePdf} fixedWidth />
                                                </button>
                                            ) : (
                                                <span className="muted">
                                                    {credit.pdf_status === 'failed' ? t('pages.invoiceDetail.credits.pdfFailed')
                                                        : credit.pdf_status === 'pending' ? t('pages.invoiceDetail.credits.pdfPending')
                                                            : t('pages.invoices.pdfMissing')}
                                                </span>
                                            )}
                                            {isAllowed(credit, 'generate_pdf') ? (
                                                <button
                                                    type="button"
                                                    className="button button-secondary button-compact"
                                                    disabled={generateMutation.isPending}
                                                    onClick={() => generateMutation.mutate(credit.id)}
                                                >
                                                    {t('pages.invoiceDetail.credits.generatePdf')}
                                                </button>
                                            ) : null}
                                            {isAllowed(credit, 'refund') ? (
                                                <button
                                                    type="button"
                                                    className="button button-secondary button-compact button-icon"
                                                    aria-label={t('pages.invoiceDetail.credits.refund', { number: credit.credit_number })}
                                                    title={t('pages.invoiceDetail.credits.refund', { number: credit.credit_number })}
                                                    onClick={() => setRefunding(credit)}
                                                >
                                                    <FontAwesomeIcon icon={faHandHoldingDollar} fixedWidth />
                                                </button>
                                            ) : null}
                                        </div>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}

            <RefundCreditModal
                isOpen={refunding !== null}
                isPending={refundMutation.isPending}
                creditNumber={refunding?.credit_number ?? ''}
                remainingChf={refunding?.remaining_chf ?? '0.00'}
                onClose={() => setRefunding(null)}
                onSubmit={(values) => refundMutation.mutate(values)}
            />
        </section>
    )
}
