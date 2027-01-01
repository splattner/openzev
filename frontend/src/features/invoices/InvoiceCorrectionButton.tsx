import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faReceipt } from '@fortawesome/free-solid-svg-icons'
import { correctInvoice } from '../../lib/api/invoices'
import type { CorrectInvoiceRequest, Invoice } from '../../types/api'
import { CorrectInvoiceModal } from './CorrectInvoiceModal'
import { appliedCreditChf, creditableChf } from './invoiceCredits'
import { isAllowed } from './invoiceStatus'
import { useCreditWrite } from './useCreditWrite'

export function InvoiceCorrectionButton({ invoice }: { invoice: Invoice }) {
    const { t } = useTranslation()
    const [open, setOpen] = useState(false)
    const correction = useCreditWrite(
        invoice,
        (values: CorrectInvoiceRequest) => correctInvoice(invoice.id, values),
        () => setOpen(false),
        {
            success: ({ credit }) => t(credit ? 'pages.invoiceDetail.credits.corrected' : 'pages.invoiceDetail.credits.reversedWithoutNote'),
            failure: t('pages.invoiceDetail.credits.correctFailed'),
            unconfirmed: t('pages.invoiceDetail.credits.correctionUnconfirmed'),
            conflict: 'invoice_credits_changed',
        },
    )

    if (!isAllowed(invoice, 'correct')) return null
    return (
        <>
            <button type="button" className={invoice.needs_data_review ? 'button button-primary' : 'button button-secondary'} onClick={() => setOpen(true)}>
                <FontAwesomeIcon icon={faReceipt} fixedWidth aria-hidden="true" />
                {t('pages.invoiceDetail.credits.correct')}
            </button>
            <CorrectInvoiceModal
                isOpen={open}
                isPending={correction.isPending}
                warning={correction.warning}
                creditableChf={creditableChf(invoice).toFixed(2)}
                creditAppliedChf={appliedCreditChf(invoice).toFixed(2)}
                creditCount={invoice.credits?.length ?? 0}
                canAdjust={isAllowed(invoice, 'adjust')}
                onClose={correction.dismiss}
                onSubmit={correction.submit}
            />
        </>
    )
}
