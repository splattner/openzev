import type { TFunction } from 'i18next'
import { apiErrorPayload, formatApiError } from '../../lib/api/errors'
import { demandIssues, type InvoiceApprovalError } from '../../types/api'

export function groupedReference(reference: string): string {
    if (reference.startsWith('RF')) return reference.replace(/(.{4})(?=.)/g, '$1 ')
    return reference.replace(/(\d)(?=(\d{5})+$)/g, '$1 ')
}

export function paymentErrorText(t: TFunction, error?: Partial<InvoiceApprovalError> | null): string | undefined {
    const key = 'pages.invoices.paymentError'
    const demand = demandIssues.find(issue => issue === error?.code)
    if (demand && error) {
        return ['tariff_name' in error && error.tariff_name, 'month' in error && error.month,
            t(`pages.tariffs.apiErrors.${demand}`)].filter(Boolean).join(' · ')
    }
    switch (error?.code) {
        case 'bfe_market_billing_unavailable': return t('pages.invoices.messages.bfeMarketBillingUnavailable')
        case 'payment_address': {
            if (!error.role || !error.field) return t(`${key}.invalid`)
            const role = t(`${key}.${error.role}`)
            const field = t(`${key}.${error.field}`)
            return error.limit
                ? t(`${key}.tooLong`, { role, field, limit: error.limit })
                : t(`${key}.missing`, { role, field })
        }
        case 'regenerate_invoice': return t(`${key}.regenerate`)
        case 'invalid_payment_reference': return t(`${key}.reference`)
        case 'invalid_payment_data': return t(`${key}.invalid`)
    }
}

export function invoiceErrorText(t: TFunction, error: unknown, fallback: string): string {
    const payload = apiErrorPayload(error)
    return paymentErrorText(t, payload) ?? formatApiError(error, fallback)
}
