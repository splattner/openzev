import type { QueryClient } from '@tanstack/react-query'
import { queryKeys } from '../../lib/api/queryKeys'
import type { Invoice } from '../../types/api'

function isOlderInvoiceTime(incoming: string, cached: string) {
    const millisecondsApart = Date.parse(incoming) - Date.parse(cached)
    if (millisecondsApart !== 0) return millisecondsApart < 0
    // Date.parse handles UTC offsets but discards the server's sub-millisecond digits.
    const fraction = (timestamp: string) => (timestamp.match(/\.(\d+)/)?.[1] ?? '').padEnd(6, '0')
    return fraction(incoming) < fraction(cached)
}

export async function cacheUpdatedInvoice(queryClient: QueryClient, invoice: Invoice, isCurrentSession: () => boolean) {
    if (!isCurrentSession()) return
    const queryKey = queryKeys.invoices.detail(invoice.id)
    await queryClient.cancelQueries({ queryKey, exact: true })
    if (!isCurrentSession()) return
    const current = queryClient.getQueryData<Invoice>(queryKey)
    if (current?.updated_at && invoice.updated_at && isOlderInvoiceTime(invoice.updated_at, current.updated_at)) return
    queryClient.setQueryData(queryKey, invoice)
}

// Broad prefixes on purpose: a change can touch any community's period overview and cockpit cards.
export function refreshInvoiceViews(queryClient: QueryClient) {
    const keys = queryKeys.invoices
    for (const queryKey of [
        keys.lists(), keys.periodOverviewRoot, keys.mine(), keys.credits(),
        keys.readinessRoot, keys.readinessListRoot, keys.attentionRoot,
    ]) {
        void queryClient.invalidateQueries({ queryKey })
    }
}

export function refreshAfterInvoiceDelete(queryClient: QueryClient, invoiceId: string) {
    queryClient.removeQueries({ queryKey: queryKeys.invoices.detail(invoiceId) })
    refreshInvoiceViews(queryClient)
}
