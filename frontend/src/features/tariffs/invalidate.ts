import type { QueryClient } from '@tanstack/react-query'
import { queryKeys } from '../../lib/api/queryKeys'
import { markListForRefresh } from '../../lib/useManagementList'

/** A version change can close its predecessor or change gaps in the series.
 * VSE imports can also create a global price source (ADR 0018).
 * Await the refetch before selecting a newly saved version.
 */
export function invalidateTariffQueries(queryClient: QueryClient, selectedZevId?: string): Promise<void> {
    const zevId = selectedZevId || undefined
    markListForRefresh(queryClient, queryKeys.tariffs.series(zevId))
    if (zevId) {
        // Let even an already resolving first read settle before invalidating.
        // Neither step holds the save form open for the optional comparison.
        const queryKey = queryKeys.tariffs.advisory(zevId)
        void queryClient.cancelQueries({ queryKey }).then(() => queryClient.invalidateQueries({ queryKey }))
    }
    return Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.tariffs.series(zevId) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.tariffs.dynamicSources() }),
        // The combined progression sums these tariffs, so any change reshapes it.
        queryClient.invalidateQueries({ queryKey: ['tariffs', 'progression'] }),
    ]).then(() => undefined)
}
