import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { consumeReportedError, type useConfirmDialog } from '../../components/ConfirmDialog'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatApiError } from '../../lib/api/errors'
import { updateMeteringPointStatus } from '../../lib/api/zev'
import { useToast } from '../../lib/toast'
import type { WriteScopeGuard } from '../../lib/useWriteScope'
import type { MeteringPoint } from '../../types/api'

type Guard = WriteScopeGuard<string | null>
type Change = {
    scope: Guard['scope']
    points: MeteringPoint[]
    active: boolean
}

export type MeteringPointBulk = ReturnType<typeof useMeteringPointBulk>
export type MeteringPointSelection = Pick<MeteringPointBulk, 'selected' | 'toggle' | 'isPending'>

export function useMeteringPointBulk(
    visible: MeteringPoint[],
    { scope, assertWritable, isCurrent }: Guard,
    ownsCurrentSession: (context: { selectedZevId: string | null }) => boolean,
    confirm: ReturnType<typeof useConfirmDialog>['confirm'],
) {
    const { t } = useTranslation()
    const { pushToast } = useToast()
    const queryClient = useQueryClient()
    const [selecting, setSelecting] = useState(false)
    const [selected, setSelected] = useState<Map<string, MeteringPoint>>(() => new Map())
    const [failure, setFailure] = useState<{ total: number; meters: string[] } | null>(null)
    const byId = new Map(visible.map(point => [point.id, point]))
    const targets = [...selected.values()]
    if (targets.some(point => byId.get(point.id) !== point)) {
        setSelected(new Map([...byId].filter(([id]) => selected.has(id))))
    }

    // A delayed confirmation or offline resume must use the last committed selection.
    const latest = useRef(selected)
    useLayoutEffect(() => { latest.current = selected }, [selected])

    const mutation = useMutation({
        retry: false,
        onMutate: ({ scope }: Change) => ({ selectedZevId: scope.selectedZevId }),
        mutationFn: async ({ scope, points, active }: Change) => {
            assertWritable(scope)
            const zevId = scope.selectedZevId
            if (!zevId || points.some(point => {
                const row = latest.current.get(point.id)
                return !row || row.zev !== zevId || row.meter_id !== point.meter_id || row.is_active === active
            })) throw new Error(t('pages.meteringPoints.bulk.changed'))

            const failed: { id: string; message: string }[] = []
            for (const point of points) {
                if (!isCurrent(scope)) break
                try {
                    await updateMeteringPointStatus(point.id, zevId, active)
                } catch (error) {
                    const reason = formatApiError(error, t('common.error'))
                    failed.push({ id: point.id, message: point.meter_id + ' (' + reason + ')' })
                }
            }
            return failed
        },
        onSuccess: async (failed, { scope, points }, context) => {
            if (!ownsCurrentSession(context)) return
            await queryClient.invalidateQueries({ queryKey: queryKeys.metering.points(context.selectedZevId ?? undefined) })
            if (!isCurrent(scope) || !ownsCurrentSession(context)) return
            const failedIds = new Set(failed.map(item => item.id))
            setSelected(previous => new Map([...previous].filter(([id]) => failedIds.has(id))))
            if (failed.length) {
                setFailure({ total: points.length, meters: failed.map(item => item.message) })
            } else {
                setSelecting(false)
                pushToast(t('pages.meteringPoints.bulk.updated', { count: points.length }), 'success')
            }
        },
        onError: (error, { scope }) => {
            if (isCurrent(scope)) pushToast(error.message, 'error')
        },
    })

    function confirmChange(active: boolean) {
        if (mutation.isPending || !scope.canWrite || !isCurrent(scope)) return
        const points = targets.filter(point => point.is_active !== active)
        if (!points.length) return
        confirm({
            title: t(active ? 'pages.meteringPoints.bulk.confirmActivate' : 'pages.meteringPoints.bulk.confirmDeactivate', { count: points.length }),
            message: t('pages.meteringPoints.bulk.inventoryOnly'),
            confirmText: t(active ? 'pages.meteringPoints.bulk.activate' : 'pages.meteringPoints.bulk.deactivate'),
            onConfirm: () => {
                if (!isCurrent(scope)) return
                setFailure(null)
                return consumeReportedError(mutation.mutateAsync({ scope, points, active }))
            },
        })
    }

    function toggle(id: string) {
        const point = byId.get(id)
        if (mutation.isPending || !point) return
        setSelected(previous => {
            const next = new Map(previous)
            if (!next.delete(id)) next.set(id, point)
            return next
        })
    }

    const allSelected = byId.size > 0 && selected.size === byId.size
    return {
        selecting,
        startSelection: () => setSelecting(true),
        cancelSelection: () => {
            if (mutation.isPending) return
            setSelecting(false)
            setSelected(new Map())
            setFailure(null)
        },
        selected,
        toggle,
        allSelected,
        toggleAll: () => {
            if (!mutation.isPending) setSelected(allSelected ? new Map() : byId)
        },
        canActivate: targets.some(point => !point.is_active),
        canDeactivate: targets.some(point => point.is_active),
        confirmChange,
        isPending: mutation.isPending,
        failure,
        dismissFailure: () => setFailure(null),
    }
}
