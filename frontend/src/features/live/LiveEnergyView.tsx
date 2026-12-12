import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { EmptyState } from '../../components/EmptyState'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { useCommunityAccess } from '../../lib/communityAccess'
import { liveCardState, useLiveEnabled, useLiveEnergy } from '../../lib/live'
import { useEnergyDataEligibility } from '../../lib/supplementary'
import { LiveEnergyCard } from './LiveEnergyCard'
import { LivePointsTable } from './LivePointsTable'

/**
 * Poll the snapshot every 15 seconds while mounted. A disabled feature returns 404 on the first
 * request. Participant history remains available independently.
 */
export function LiveEnergyView({ zevId, points = true }: {
    zevId: string | undefined
    /** Whether the per-point table follows the card; My energy system puts it after the views (`LivePointsView`). */
    points?: boolean
}) {
    const { t } = useTranslation()
    const { isZevScope, canManage } = useCommunityAccess()
    const enabledQuery = useLiveEnabled()
    const energyData = useEnergyDataEligibility()
    const snapshotQuery = useLiveEnergy(zevId)
    const snapshot = snapshotQuery.data
    const state = liveCardState(snapshot)

    if (enabledQuery.isError || snapshotQuery.isError) {
        const failed = enabledQuery.isError ? enabledQuery : snapshotQuery
        return (
            <Notice tone="error" onRetry={() => void failed.refetch()} isRetrying={failed.isFetching}>
                {t('pages.live.loadFailed')}
            </Notice>
        )
    }
    if (enabledQuery.data === false) return <p className="muted">{t('pages.live.disabled')}</p>
    if (enabledQuery.isPending || !zevId || snapshot === undefined) return <PageSkeleton variant="kpiRow" />
    if (snapshot === null) return <Notice tone="warning">{t('pages.live.unavailable')}</Notice>
    if (!state) {
        // Managers connect community sources and participants connect their own. Viewers get
        // guidance only.
        const role = canManage ? 'manager' : isZevScope ? 'viewer' : 'participant'
        return (
            <EmptyState
                titleKey="pages.live.empty.title"
                descriptionKey={`pages.live.empty.${role}`}
                actions={role === 'viewer' ? undefined : [{
                    labelKey: `pages.live.empty.${role}Action`,
                    to: role === 'manager' ? '/zev-settings/energy' : '/me/metering-points',
                }]}
            />
        )
    }
    // A participant whose own meter reports nothing sees only the community's totals; say why and where to change that.
    const canConnectLive = !isZevScope && snapshot.own === null
        && energyData.liveEligible.some((point) => point.zev === zevId && !point.sources?.live)
    return (
        <>
            <LiveEnergyCard snapshot={snapshot} />
            {canConnectLive && (
                <p className="muted">
                    {t('myEnergy.noLiveSource')}{' '}
                    <Link className="text-link" to="/me/metering-points">{t('myEnergy.connectLive')}</Link>
                </p>
            )}
            {points && snapshot.points && snapshot.points.length > 0 && <LivePointsTable points={snapshot.points} />}
        </>
    )
}

/**
 * The per-point table on its own, for a page that shows it after its main views: always open, it would otherwise push
 * the chart far down on a phone. It shares the snapshot query with the card, so it costs no second request.
 */
export function LivePointsView({ zevId }: { zevId: string | undefined }) {
    const snapshot = useLiveEnergy(zevId).data
    if (!snapshot || !liveCardState(snapshot) || !snapshot.points || snapshot.points.length === 0) return null
    return <LivePointsTable points={snapshot.points} />
}
