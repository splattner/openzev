export function getLatestEmailLog<T extends { created_at: string }>(invoice: { email_logs?: T[] } | null) {
  if (!invoice?.email_logs?.length) return null
  return [...invoice.email_logs].sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())[0]
}
