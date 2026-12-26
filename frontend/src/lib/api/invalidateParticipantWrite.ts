import { matchQuery, type Query, type QueryClient, type QueryKey } from '@tanstack/react-query'
import type { Invoice } from '../../types/api'
import { queryKeys } from './queryKeys'

export function invalidateParticipantWrite(queryClient: QueryClient, zevId: string, { deleted = false, anonymized = false } = {}): void {
    const { charges, inbox, invoices, live, metering, zev } = queryKeys
    const prefixes: QueryKey[] = [
        zev.participants(zevId), zev.participants(), zev.parties(zevId),
        zev.partyRolesForZev(zevId), zev.accessForZev(zevId), zev.list(), zev.buildings(zevId),
        invoices.periodOverviewsForZev(zevId), invoices.readiness(zevId),
        invoices.readinessList(zevId), invoices.attention(zevId), invoices.annualReportsForZev(zevId),
        invoices.listsForZev(zevId), invoices.platformLists(), invoices.dashboard(),
        metering.dashboardSummary({ zevId }), metering.dashboardSummary({ zevId: undefined }),
        metering.analysisForZev(zevId),
        live.ownSeriesForZev(zevId), inbox.list('outbox', { zevId }), charges.preview({ zev: zevId }),
    ]
    if (anonymized) {
        prefixes.push(queryKeys.auth.users(), metering.supplementarySources(), queryKeys.admin.auditEvents())
    }
    if (deleted || anonymized) {
        // Assignment editability and source status can change. The assignment keys of single meters name no community.
        prefixes.push(
            metering.points(zevId), metering.points(), metering.pointAssignmentsRoot,
            charges.listsForZev(zevId), charges.listsForZev('all'), inbox.list('mine'),
        )
    }

    const matches = (query: Query): boolean => {
        if (prefixes.some(queryKey => matchQuery({ queryKey }, query))) return true
        const key = query.queryKey
        const invoiceId = key[2]
        if (typeof invoiceId === 'string' && matchQuery({ queryKey: invoices.detailRoot }, query)) {
            // Detail and calculation previews are keyed by invoice ID. Use a
            // cached detail's community when known, including for its preview.
            const invoice = queryClient.getQueryData<Invoice>(invoices.detail(invoiceId))
            return !invoice || invoice.zev === zevId
        }
        // Both metering keys put the community after the date range.
        return (matchQuery({ queryKey: metering.qualityStatusRoot }, query)
            || matchQuery({ queryKey: metering.hourlyProfileRoot }, query))
            && (key[4] === zevId || key[4] === 'all')
    }

    // A first load with no cached data would reuse the in-flight GET during
    // invalidation. Cancel it first so pre-write data cannot win that race.
    void queryClient.cancelQueries({
        predicate: query => query.state.fetchStatus !== 'idle' && query.state.data === undefined && matches(query),
    })
    void queryClient.invalidateQueries({ predicate: matches })
}
