import type { QueryClient } from '@tanstack/react-query'
import { queryKeys } from '../../lib/api/queryKeys'
import { compareTimestamps } from '../../lib/dates'
import type { Invoice } from '../../types/api'

export async function cacheUpdatedInvoice(queryClient: QueryClient, invoice: Invoice, isCurrentSession: () => boolean) {
    if (!isCurrentSession()) return
    const queryKey = queryKeys.invoices.detail(invoice.id)
    await queryClient.cancelQueries({ queryKey, exact: true })
    if (!isCurrentSession()) return
    const current = queryClient.getQueryData<Invoice>(queryKey)
    if (current?.updated_at && invoice.updated_at && compareTimestamps(invoice.updated_at, current.updated_at) < 0) return
    queryClient.setQueryData(queryKey, invoice)
}

export async function refreshAfterInvoiceApproval(queryClient: QueryClient, zevId: string, isCurrentSession: () => boolean) {
    const { invoices, charges } = queryKeys
    const affected = [
        // Approval can block generation and lock charges in overlapping periods.
        invoices.periodOverviewsForZev(zevId), charges.listsForZev(zevId), charges.preview({ zev: zevId }),
        invoices.listsForZev(zevId), invoices.platformLists(), invoices.dashboard(),
        invoices.readiness(zevId), invoices.readinessList(zevId), invoices.annualReportsForZev(zevId),
    ]
    // A first load can otherwise finish after invalidation and restore the draft.
    await Promise.all(affected.map(queryKey => queryClient.cancelQueries({ queryKey })))
    if (!isCurrentSession()) return
    for (const queryKey of affected) void queryClient.invalidateQueries({ queryKey })
}

export function refreshInvoiceViews(queryClient: QueryClient) {
    const keys = queryKeys.invoices
    for (const queryKey of [
        keys.lists(), keys.periodOverviewRoot, keys.mine(), keys.credits(),
        keys.readinessRoot, keys.readinessListRoot, keys.attentionRoot,
    ]) {
        void queryClient.invalidateQueries({ queryKey })
    }
}

export function refreshCreditViews(client: QueryClient, invoice: Invoice) {
    // Adjustments leave updated_at unchanged. Refetch instead of overwriting a newer response.
    void client.invalidateQueries({ queryKey: queryKeys.invoices.detail(invoice.id) })
    void client.invalidateQueries({ queryKey: queryKeys.zev.participants(invoice.zev) })
    void client.invalidateQueries({ queryKey: queryKeys.inbox.all })
    void client.invalidateQueries({ queryKey: queryKeys.invoices.dashboard() })
    refreshInvoiceViews(client)
}

export function refreshAfterInvoiceDelete(queryClient: QueryClient, invoiceId: string) {
    queryClient.removeQueries({ queryKey: queryKeys.invoices.detail(invoiceId) })
    refreshInvoiceViews(queryClient)
}
