import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { formatChf } from '../../lib/numbers'

/** Accept either decimal key and preserve the entered cents without rounding. */
export function useInvoiceAmount(
    input: string, maximum: string, scope: 'invoiceDetail.payments' | 'invoiceDetail.credits' | 'bankPayments.assign',
) {
    const { t } = useTranslation()
    const [editing, setEditing] = useState(false)
    const focusEvents = { onFocus: () => setEditing(true), onBlur: () => setEditing(false) }
    const raw = input.trim()
    if (editing && /^\d*[.,]$/.test(raw)) return { focusEvents }
    if (!raw || /^-(?:\d+|\d*[.,]\d+)$/.test(raw)) return { focusEvents, error: t('common.amountPositive') }
    if (/^\d*[.,]\d{3,}$/.test(raw)) return { focusEvents, error: t('common.amountPrecision') }
    if (!/^(?:\d+|\d*[.,]\d{1,2})$/.test(raw)) return { focusEvents, error: t('common.amountFormat') }
    const [whole, fraction = ''] = raw.split(/[.,]/)
    const value = `${whole.replace(/^0+/, '') || '0'}.${fraction.padEnd(2, '0')}`
    const cents = centimes(value)
    if (cents === 0) return { focusEvents, error: t('common.amountPositive') }
    if (cents > centimes(maximum)) {
        return { focusEvents, error: t(`pages.${scope}.amountTooHigh`, { amount: formatChf(Number(maximum)) }) }
    }
    return { focusEvents, value }
}

/** API money fields have at most two places, including signed rounding differences. */
export function centimes(value: string): number {
    const [whole, fraction = ''] = value.split('.')
    return Number(whole + fraction.padEnd(2, '0'))
}
