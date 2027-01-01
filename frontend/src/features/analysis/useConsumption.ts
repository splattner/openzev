import { useQuery } from '@tanstack/react-query'
import { apiErrorPayload, isAccessLost, readingErrorKey } from '../../lib/api/errors'
import { daysInPeriod, shiftIsoDate } from '../../lib/dates'
import { fetchAnalysisSeries } from '../../lib/api/metering'
import { queryKeys } from '../../lib/api/queryKeys'
import type { BillingRange } from '../../lib/billingPeriod'
import type { AnalysisRow, AnalysisScope } from '../../types/api'
import { consumptionHours, monthlyTotals } from './consumption'

export type ConsumptionAccess = {
    userId: number
    zevId: string
    scope: AnalysisScope
    communityAccess: boolean
    participants: string[]
}

class ScopeError extends Error {}

export function exceedsBudget(error: unknown) {
    const code = apiErrorPayload(error)?.code
    return code === 'range_too_large' || code === 'too_many_rows'
}

function useSeries<T>(
    { userId, zevId, scope, participants, communityAccess }: ConsumptionAccess,
    period: BillingRange,
    granularity: 'hour' | 'day',
    aggregate: (range: BillingRange, rows: AnalysisRow[]) => T,
    enabled = true,
) {
    const query = useQuery({
        queryKey: queryKeys.metering.analysis(zevId, { userId, scope, participants, communityAccess, granularity, ...period }),
        queryFn: async ({ signal }) => {
            const own = new Set(participants)
            async function read(range: BillingRange, splits = 4): Promise<AnalysisRow[]> {
                try {
                    const { meta, results } = await fetchAnalysisSeries(
                        zevId, scope, range, granularity, signal, participants.length === 1 ? participants[0] : undefined,
                    )
                    if (meta.zev !== zevId || meta.group_by !== scope || (communityAccess && meta.scope !== 'zev')) {
                        throw new ScopeError()
                    }
                    return scope === 'zev' ? results : results.filter(row => row.participant_id && own.has(row.participant_id))
                } catch (error) {
                    // The budget counts raw readings before aggregation. Subdivide only
                    // capped ranges and fetch sequentially. Never publish a partial series.
                    if (!splits || signal.aborted || range.from === range.to || !exceedsBudget(error)) throw error
                    const mid = shiftIsoDate(range.from, Math.floor(daysInPeriod(range.from, range.to) / 2))
                    const left = await read({ from: range.from, to: shiftIsoDate(mid, -1) }, splits - 1)
                    return left.concat(await read({ from: mid, to: range.to }, splits - 1))
                }
            }
            return aggregate(period, await read(period))
        },
        enabled,
        retry: false,
    })
    const denied = query.error instanceof ScopeError || isAccessLost(query.error)
    const { isPending, isError, isFetching, error, refetch } = query
    // Never give peak advice from stale data, including after a failed retry.
    return {
        isPending, isError, isFetching, error, refetch, denied,
        readingError: granularity === 'hour' && apiErrorPayload(error)?.code === 'insufficient_resolution'
            ? 'pages.analysis.dailyReadings' : readingErrorKey(error),
        data: isError ? undefined : query.data,
    }
}

export function useConsumption(access: ConsumptionAccess, period: BillingRange, enabled = true) {
    return useSeries(access, period, 'hour', consumptionHours, enabled)
}

export function useMonthlyTrend(access: ConsumptionAccess, period: BillingRange) {
    return useSeries(access, period, 'day', monthlyTotals)
}
