import type { QueryClient } from '@tanstack/react-query'
import { queryKeys } from '../../lib/api/queryKeys'

/** A version change can close its predecessor or change gaps in the series.
 * VSE imports can also create a global price source (ADR 0018).
 * Await the refetch before selecting a newly saved version.
 */
export function invalidateTariffQueries(queryClient: QueryClient, selectedZevId?: string): Promise<void> {
    const zevId = selectedZevId || undefined
    return Promise.all([
        queryClient.invalidateQueries({ queryKey: queryKeys.tariffs.series(zevId) }),
        queryClient.invalidateQueries({ queryKey: queryKeys.tariffs.dynamicSources() }),
        // The combined progression sums these tariffs, so any change reshapes it.
        queryClient.invalidateQueries({ queryKey: ['tariffs', 'progression'] }),
    ]).then(() => undefined)
}
