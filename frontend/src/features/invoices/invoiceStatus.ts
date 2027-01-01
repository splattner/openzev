/**
 * Single source for the "open invoice" concept: an invoice that has been
 * approved or sent but is not yet settled (paid/cancelled/draft).
 */
import { todayBusinessIso } from '../../lib/dates'
import { parseChf } from '../../lib/numbers'
import type { Invoice } from '../../types/api'

const OPEN_INVOICE_STATUSES: readonly string[] = ['approved', 'sent']

function isOpenInvoiceStatus(status: string): boolean {
  return OPEN_INVOICE_STATUSES.includes(status)
}

/**
 * A sent invoice with some, but not all, of its amount received (#388).
 * Not a status of its own: derived from the recorded payments.
 */
export function isPartlyPaid(invoice: { status: string; paid_chf?: string } | null | undefined): boolean {
  return !!invoice && invoice.status === 'sent' && (parseChf(invoice.paid_chf) ?? 0) !== 0
}

/**
 * What the recipient needs to know about an invoice: whether to pay, and by
 * when. The workflow status (approved, sent) is a staff matter; a participant
 * sees only this (audience-specific labels). `null` where there is nothing to
 * pay or say: a draft, a cancelled invoice, a payout or a zero amount.
 */
export type PaymentState = 'due' | 'overdue' | 'paid'

export function paymentState(
  invoice: {
    status: string
    due_date?: string | null
    paid_chf?: string
    outstanding_chf?: string
    total_chf?: string
    amount_due_chf?: string
  },
  today: string = todayBusinessIso(),
): PaymentState | null {
  if (invoice.status === 'paid') return 'paid'
  if (!isOpenInvoiceStatus(invoice.status)) return null
  const amountDue = parseChf(invoice.amount_due_chf ?? invoice.total_chf)
  if (amountDue === null || amountDue <= 0) return null
  const outstanding = parseChf(invoice.outstanding_chf)
  if (outstanding !== null && outstanding <= 0) return 'paid'
  return invoice.due_date && invoice.due_date < today ? 'overdue' : 'due'
}

export function isAllowed<A extends string>(item: { allowed_actions?: readonly A[] }, action: NoInfer<A>): boolean {
  // Missing while an older backend serves this frontend (separate Helm images): offer nothing.
  return (item.allowed_actions ?? []).includes(action)
}

/** The step that moves the invoice on, among those the server allows. */
export function nextInvoiceWorkflowAction(invoice: Pick<Invoice, 'allowed_actions'>): 'approve' | 'send-email' | 'mark-paid' | null {
  if (isAllowed(invoice, 'approve')) return 'approve'
  // A sent invoice may also be emailed again; settling it comes first.
  if (isAllowed(invoice, 'mark_paid')) return 'mark-paid'
  if (isAllowed(invoice, 'send_email')) return 'send-email'
  return null
}

