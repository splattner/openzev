import type { QueryClient } from '@tanstack/react-query'
import { queryKeys } from '../../lib/api/queryKeys'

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
