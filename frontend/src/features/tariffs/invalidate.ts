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
    return Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.tariffs.series(zevId) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.tariffs.dynamicSources() }),
        // The combined progression sums these tariffs, so any change reshapes it.
        queryClient.invalidateQueries({ queryKey: ['tariffs', 'progression'] }),
    ]).then(() => undefined)
}
