import type { Invoice } from '../../types/api'
import { centimes } from './invoiceAmounts'

/** Cash less exact credits, before the 5-Rappen rounding of each note. */
export function creditableChf(invoice: Pick<Invoice, 'paid_chf' | 'credits'>): number {
    const credited = (invoice.credits ?? []).reduce(
        (sum, credit) => sum + centimes(credit.amount_chf) - centimes(credit.rounding_chf),
        0,
    )
    return Math.max(0, (centimes(invoice.paid_chf ?? '0') - credited) / 100)
}

/** Credit notes set against the invoice that were not released again (CHF). */
export function appliedCreditChf(invoice: Pick<Invoice, 'credit_applications'>): number {
    const applied = (invoice.credit_applications ?? [])
        .filter((application) => application.released_at === null)
        .reduce((sum, application) => sum + centimes(application.amount_chf), 0)
    return applied / 100
}

/** Money still to pay on an invoice after credit; the total when no amount due is known. */
export function amountDueChf(invoice: Pick<Invoice, 'total_chf' | 'amount_due_chf'>): number {
    return Number(invoice.amount_due_chf ?? invoice.total_chf)
}

/** A small applied credit can round back up to the original invoice total. */
export function hasCreditApplied(invoice: Pick<Invoice, 'status' | 'credit_applied_chf'>): boolean {
    return invoice.status !== 'cancelled' && Number(invoice.credit_applied_chf) > 0
}

/** Compact totals only need a second figure when it differs. */
export function showAmountDue(
    invoice: Pick<Invoice, 'status' | 'total_chf' | 'credit_applied_chf' | 'amount_due_chf'>,
): boolean {
    return hasCreditApplied(invoice) && amountDueChf(invoice) !== Number(invoice.total_chf)
}
