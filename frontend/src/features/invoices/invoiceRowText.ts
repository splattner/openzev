import type { TFunction } from 'i18next'
import { formatChf, parseChf } from '../../lib/numbers'
import type { Invoice, InvoicePeriodParticipantRow } from '../../types/api'
import { getLatestEmailLog } from './emailLogs'
import { paymentErrorText } from './paymentReference'
import type { InvoiceStepReason } from './invoiceRowState'

export function recalculatedTotalText(t: TFunction, previous: Pick<Invoice, 'invoice_number' | 'total_chf'>, total: string): string {
    const from = parseChf(previous.total_chf)
    const to = parseChf(total)
    const unchanged = from !== null && from === to
    return t(`pages.invoices.dataReview.${unchanged ? 'recalculatedUnchanged' : 'recalculatedChanged'}`, {
        number: previous.invoice_number, from: formatChf(from), to: formatChf(to),
    })
}

export function invoiceStepReasonText(t: TFunction, reason: InvoiceStepReason, row: InvoicePeriodParticipantRow): string {
    switch (reason) {
        case 'correction':
            return t('pages.invoices.dataReview.badge')
        case 'metering':
            return t('pages.invoices.issues.metering', {
                missing: row.metering_points_total - row.metering_points_with_data,
                total: row.metering_points_total,
            })
        case 'conflict':
            return t('pages.invoices.issues.conflict', { number: row.generation_eligibility?.invoice_number ?? '' })
        case 'delivery':
            return paymentErrorText(t, getLatestEmailLog(row.invoice)?.payment_error) ?? t('pages.invoices.issues.delivery')
        case 'deliveryUnknown':
        case 'outsideMembership':
        case 'pdf':
        case 'noEmail':
            return t(`pages.invoices.issues.${reason}`)
        default:
            return t(`pages.invoices.progress.reasons.${reason}`)
    }
}
