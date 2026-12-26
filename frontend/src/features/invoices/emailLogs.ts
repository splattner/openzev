import { compareTimestamps } from '../../lib/dates'

export function getLatestEmailLog<T extends { id: string; created_at: string }>(invoice: {
  last_email_log_id?: string | null
  email_logs?: T[]
} | null) {
  if (!invoice?.email_logs?.length) return null
  if (invoice.last_email_log_id !== undefined) {
    return invoice.email_logs.find(log => log.id === invoice.last_email_log_id) ?? null
  }
  return invoice.email_logs.reduce((latest, log) => {
    const order = compareTimestamps(log.created_at, latest.created_at)
    return order > 0 || (order === 0 && log.id > latest.id) ? log : latest
  })
}
