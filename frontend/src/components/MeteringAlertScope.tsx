import { useEffect, type ReactElement } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { billingRangeFromParams } from '../lib/billingPeriod'
import { useManagedZev } from '../lib/managedZev'
import { Notice } from './Notice'
import { PageSkeleton } from './PageSkeleton'

/** Resolve the alert before the current community's guards or data queries run. */
export function MeteringAlertScope({ children }: { children: ReactElement }) {
    const { t } = useTranslation()
    const { pathname, search } = useLocation()
    const { user } = useAuth()
    const { selectedZevId, setSelectedZevId, managedZevs, isLoading, isFetching, isError, refetch } = useManagedZev()
    const params = new URLSearchParams(search)
    const target = pathname === '/metering/quality' ? params.get('zev') : null
    const period = billingRangeFromParams(params.get('period_start'), params.get('period_end'))
    const allowed = !!target && !!period && !isLoading &&
        user?.memberships?.some(m => m.zev === target && m.access === 'manager') &&
        managedZevs.some(zev => zev.id === target && !zev.disabled_at)

    useEffect(() => {
        if (allowed && target && selectedZevId !== target) setSelectedZevId(target, { persist: false })
    }, [allowed, target, selectedZevId, setSelectedZevId])

    if (target === null) return children
    if (isLoading) return <PageSkeleton variant="page" />
    if (!allowed && isError) return (
        <main className="center-screen">
            <Notice tone="error" onRetry={refetch} isRetrying={isFetching}>{t('notifications.communityError')}</Notice>
        </main>
    )
    if (!allowed || !period) return <Navigate to="/" replace />
    if (selectedZevId !== target) return <PageSkeleton variant="page" />
    // Consume the target so the next deliberate switch is free to change scope.
    return <Navigate to={`/metering/quality?period_start=${period.from}&period_end=${period.to}`} replace />
}
