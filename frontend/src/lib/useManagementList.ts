import { useQuery, type QueryClient, type QueryFunctionContext } from '@tanstack/react-query'
import { isAccessLost } from './api/errors'
import { queryKeys } from './api/queryKeys'
import { useAuth } from './auth'
import { useCommunityAccess } from './communityAccess'

type ManagementList<T> = { rows: T[]; needsRefresh?: boolean } | null

/** Remember confirmed writes across navigation so a failed reload can lock
 * stale rows. Each cached scope clears its marker on its own successful read. */
export function markListForRefresh<T>(client: QueryClient, prefix: readonly string[], keep?: (row: T) => boolean) {
    client.setQueriesData<ManagementList<T>>({ queryKey: queryKeys.managementList(prefix) }, list =>
        list ? { rows: keep ? list.rows.filter(keep) : list.rows, needsRefresh: true } : undefined,
    )
}

/** A transient error leaves the last list usable. An access failure must
 * replace it, even if a subsequent retry fails with a network error. */
export function useManagementList<T>({ queryKey, queryFn, enabled }: {
    queryKey: readonly string[]
    queryFn: (context: QueryFunctionContext) => Promise<T[]>
    enabled: boolean
}) {
    const { user } = useAuth()
    const { isZevScope, canWriteSelectedCommunity, shellRole } = useCommunityAccess()
    const query = useQuery<ManagementList<T>>({
        queryKey: queryKeys.managementList(queryKey, { accountId: user?.id, canWrite: canWriteSelectedCommunity, role: shellRole }),
        enabled: enabled && isZevScope,
        queryFn: async (context) => {
            try {
                return { rows: await queryFn(context) }
            } catch (error) {
                if (isAccessLost(error)) return null
                throw error
            }
        },
    })
    const accessDenied = query.data === null
    const needsRefresh = !!query.data?.needsRefresh
    return {
        data: query.data?.rows,
        needsRefresh,
        isPostWriteError: needsRefresh && query.isRefetchError,
        accessDenied,
        isLoading: query.isLoading,
        isSuccess: query.isSuccess && !accessDenied,
        isLoadingError: query.isLoadingError || accessDenied,
        isRefetchError: query.isRefetchError && !accessDenied,
        refetch: query.refetch,
        isFetching: query.isFetching,
    }
}
