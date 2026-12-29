import { todayBusinessIso } from '../../lib/dates'
import { formatChfAmount, parseChf } from '../../lib/numbers'
import type { BankImportResult, BankTransaction, Invoice } from '../../types/api'

/** A bank row can carry a foreign currency, and reversals have their own sign. */
export function formatBankAmount(value: string, currency: string, reversal = false): string {
  const amount = parseChf(value)
  if (amount === null) return '—'
  return `${currency} ${formatChfAmount(reversal ? -amount : amount)}`
}

/** The server refuses everything else: a reversal, a foreign currency, a closed payment. */
export function canAssign(payment: BankTransaction): boolean {
  return payment.status === 'open' && !payment.is_reversal && payment.currency === 'CHF'
    && payment.reason !== 'batch_without_details'
    && Number(payment.remaining) > 0 && payment.booked_on <= todayBusinessIso()
}

export type BankInvoiceChoice = Pick<Invoice, 'id' | 'invoice_number' | 'participant_name' | 'status' | 'outstanding_chf' | 'due_date'>

// Participant display names can include a PartyTitle that the bank omits.
const words = (name: string) => name.replace(/^(?:Mr|Mrs|Ms|Dr|Prof)\.\s+/i, '').toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []

function mentions(text: string, number: string) {
  if (!number || !text.includes(number)) return false
  const literal = number.replace(/[.*+?^$()|[\]{}\\]/g, '\\$&')
  return new RegExp('(?<![\\p{L}\\p{N}])' + literal + '(?![\\p{L}\\p{N}])', 'u').test(text)
}

/** Rank only the sent invoices fetched for the open assignment dialog. */
export function assignmentChoices(payment: BankTransaction, invoices: readonly BankInvoiceChoice[]) {
  const unpaid = invoices.filter(row => row.status === 'sent' && Number(row.outstanding_chf) > 0)
  const named = unpaid.find(row => row.invoice_number === payment.invoice_number)
  const payer = new Set(words(payment.debtor_name))
  const text = payment.remittance.toUpperCase()
  const ranked = unpaid.flatMap(row => {
    if (row === named) return []
    const byNumber = mentions(text, row.invoice_number.toUpperCase())
    if (!byNumber && Number(row.outstanding_chf) !== Number(payment.remaining)) return []
    const name = words(row.participant_name)
    const byName = name.length > 0 && name.every(word => payer.has(word))
    return [{ row, byNumber, byName }]
  })
  ranked.sort((a, b) =>
    Number(b.byNumber) - Number(a.byNumber) || Number(b.byName) - Number(a.byName)
    || (a.row.due_date ?? '').localeCompare(b.row.due_date ?? '')
    || a.row.invoice_number.localeCompare(b.row.invoice_number))
  const matching = ranked.slice(0, 3).map(item => item.row)
  if (named) matching.unshift(named)
  return { matching, other: unpaid.filter(row => !matching.includes(row)) }
}

export function defaultAmount(payment: BankTransaction, choice: BankInvoiceChoice | undefined): string {
  if (!choice) return payment.remaining
  return Math.min(Number(payment.remaining), Number(choice.outstanding_chf)).toFixed(2)
}

export function hasRemainder(payment: BankTransaction) {
  return !payment.is_reversal && Number(payment.remaining) > 0 && Number(payment.remaining) < Number(payment.amount)
}

const COUNTS = ['booked_count', 'reversed_count', 'duplicate_count', 'skipped_count'] as const

export type ImportSummary = Record<(typeof COUNTS)[number], number> & { otherZevs: { id: string; name: string; count: number }[] }

/** One result for all files of an import: a bank delivers a file per day. */
export function summarizeImports(results: readonly BankImportResult[]): ImportSummary {
  const summary: ImportSummary = {
    booked_count: 0, reversed_count: 0, duplicate_count: 0, skipped_count: 0, otherZevs: [],
  }
  const others = new Map<string, { id: string; name: string; count: number }>()
  for (const result of results) {
    for (const key of COUNTS) summary[key] += result[key]
    for (const zev of result.other_zevs) {
      others.set(zev.id, { ...zev, count: zev.count + (others.get(zev.id)?.count ?? 0) })
    }
  }
  summary.otherZevs = [...others.values()]
  return summary
}
