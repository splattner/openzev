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
 * A disabled live feed returns 404 on the first request. Participant history remains available.
 */
export function LiveEnergyView({ zevId }: { zevId: string | undefined }) {
    const { t } = useTranslation()
    const { isZevScope, canWriteSelectedCommunity } = useCommunityAccess()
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
    const meters = isZevScope ? [] : energyData.liveEligible.filter(point => point.zev === zevId)
    const canConnectLive = snapshot.own === null && meters.some(point => !point.sources?.live)
    if (!state) {
        // A paused connection still occupies the meter even when no source is reporting.
        if (!canConnectLive && meters.some(point => point.sources?.live)) {
            return (
                <EmptyState titleKey="live.ownQuiet" actions={[{ labelKey: 'myEnergy.toMeteringPoints', to: '/me/metering-points' }]} />
            )
        }
        const role = canWriteSelectedCommunity ? 'manager' : canConnectLive ? 'participant' : 'viewer'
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
    return (
        <>
            <LiveEnergyCard snapshot={snapshot} />
            {canConnectLive && (
                <p className="muted">
                    {t('myEnergy.noLiveSource')}{' '}
                    <Link className="text-link" to="/me/metering-points">{t('myEnergy.connectLive')}</Link>
                </p>
            )}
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
