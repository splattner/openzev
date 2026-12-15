import { useQueryClient, type UseQueryResult } from '@tanstack/react-query'
import { queryKeys } from '../../lib/api/queryKeys'
import { useAppSettings } from '../../lib/appSettings'
import { downloadBlob } from '../../lib/downloadBlob'
import type { MeteringPoint, MeteringPointAssignment, Participant } from '../../types/api'
import { meteringPointCsv } from './meteringPointCsv'

export type InventoryExport =
    | { status: 'loading' }
    | { status: 'unavailable'; retry?: () => void }
    | { status: 'ready'; download: () => void }

export function useMeteringPointExport({
    points, currentByPoint, participantNameById, assignmentsQuery, participantsQuery, listError, canDownload, todayIso,
}: {
    points: MeteringPoint[]
    currentByPoint: Map<string, MeteringPointAssignment>
    participantNameById: Map<string, string>
    assignmentsQuery: UseQueryResult<MeteringPointAssignment[]>
    participantsQuery: UseQueryResult<Participant[]>
    listError: boolean
    canDownload: () => boolean
    todayIso: string
}): InventoryExport | undefined {
    const queryClient = useQueryClient()
    const { settings, isLoading, isError } = useAppSettings()
    if (!points.length) return

    // The page already offers a retry for list and assignment errors, even with cached rows.
    if (listError || assignmentsQuery.isError) return { status: 'unavailable' }
    const holders = points.flatMap(point => currentByPoint.get(point.id) ?? [])
    if (assignmentsQuery.isPending || isLoading || (holders.length > 0 && participantsQuery.isPending)) {
        return { status: 'loading' }
    }

    const needsNames = holders.some(holder => participantsQuery.isError || !participantNameById.get(holder.participant))
    if (isError || needsNames) {
        return {
            status: 'unavailable',
            retry() {
                if (isError) void queryClient.refetchQueries({ queryKey: queryKeys.auth.appSettings() })
                if (needsNames) {
                    void participantsQuery.refetch()
                    void assignmentsQuery.refetch()
                }
            },
        }
    }

    return {
        status: 'ready',
        download() {
            if (!canDownload()) return
            const csv = meteringPointCsv(points, currentByPoint, participantNameById, settings)
            downloadBlob(new Blob(['\uFEFF', csv], { type: 'text/csv;charset=utf-8' }), 'metering-points-' + todayIso + '.csv')
        },
    }
}
