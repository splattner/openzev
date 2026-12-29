import { useMutation, useQuery } from '@tanstack/react-query'
import { useLayoutEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { fetchFeasibilityPrefill } from '../../lib/api/feasibility'
import { formatApiError } from '../../lib/api/errors'
import { fetchZevs } from '../../lib/api/zev'
import { formatNumber } from '../../lib/numbers'
import { queryKeys } from '../../lib/api/queryKeys'
import { Notice, QueryErrorNotice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { useToast } from '../../lib/toast'
import type { FeasibilityPrefill } from '../../types/api'

type Props = {
    onPrefillLoaded: (prefill: FeasibilityPrefill) => void
}

export function PrefillFromZevCard({ onPrefillLoaded }: Props) {
    const { t } = useTranslation()
    const { pushToast } = useToast()
    const [selectedZevId, setSelectedZevId] = useState('')

    const zevsQuery = useQuery({ queryKey: queryKeys.zev.list(), queryFn: fetchZevs })
    const zevs = zevsQuery.data ?? []

    const selected = zevs.length === 1 ? zevs[0] : zevs.find(zev => zev.id === selectedZevId)
    const { mutate, reset, variables, isPending, isError, error } = useMutation({ mutationFn: fetchFeasibilityPrefill })

    // A list refresh can change the selection even with the selector disabled.
    // Detach the per-call callback and error before showing the next community.
    useLayoutEffect(() => {
        if (variables && variables !== selected?.id) reset()
    }, [variables, selected?.id, reset])

    function applyPrefill(data: FeasibilityPrefill) {
        onPrefillLoaded(data)
        const missingData = data.participants.filter((p) => !p.has_metering_data).length
        pushToast(
            missingData > 0
                ? t('pages.feasibility.prefill.successWithEstimates', { count: data.participants.length, missing: missingData })
                : t('pages.feasibility.prefill.success', { count: data.participants.length }),
            'success',
        )
        // The self-consumption rate is the single biggest driver, so call it
        // out explicitly when it came from real data rather than a guess.
        if (data.self_consumption_rate !== null) {
            const pct = formatNumber(Number(data.self_consumption_rate) * 100, { maxDecimals: 1 })
            pushToast(t('pages.feasibility.prefill.selfConsumptionMeasured', { rate: pct }), 'info')
        }
    }

    if (zevsQuery.isLoading) return <PageSkeleton variant="card" />
    if (!zevs.length && !zevsQuery.isError) return null
    return (
        <section className="card">
            <h3>{t('pages.feasibility.prefill.title')}</h3>
            {zevsQuery.isError && (
                <QueryErrorNotice query={zevsQuery} messageKey="common.scopeGuard.loadFailed" hasContent={zevs.length > 0} />
            )}
            {zevs.length > 0 && <p className="muted">{t('pages.feasibility.prefill.description')}</p>}
            <div className="actions-row actions-row-wrap">
                {zevs.length === 1 && <span className="feasibility-zev-name">{selected?.name}</span>}
                {zevs.length > 1 && (
                    <select
                        className="flex-1"
                        aria-label={t('pages.feasibility.prefill.selectZev')}
                        value={selected?.id ?? ''}
                        disabled={isPending}
                        onChange={(event) => setSelectedZevId(event.target.value)}
                    >
                        <option value="">{t('pages.feasibility.prefill.selectZev')}</option>
                        {zevs.map((zev) => (
                            <option key={zev.id} value={zev.id}>{zev.name}</option>
                        ))}
                    </select>
                )}
                {selected && (
                    <button
                        type="button"
                        className="button button-secondary"
                        disabled={isPending}
                        onClick={() => mutate(selected.id, { onSuccess: applyPrefill })}
                    >
                        {isPending ? t('common.loading') : t('pages.feasibility.prefill.load')}
                    </button>
                )}
            </div>
            {isError && (
                <Notice tone="error">{formatApiError(error, t('pages.feasibility.prefill.error'))}</Notice>
            )}
        </section>
    )
}
