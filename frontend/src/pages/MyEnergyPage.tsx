import { useTranslation } from 'react-i18next'
import { PageHeader } from '../components/PageHeader'
import { ScopeGuard } from '../components/ScopeGuard'
import { MyEnergyView } from '../features/myEnergy/MyEnergyView'
import { type BillingInterval } from '../lib/billingPeriod'
import { useAuth } from '../lib/auth'
import { useCommunityAccess, useScopeNote } from '../lib/communityAccess'
import { useManagedZev } from '../lib/managedZev'
import { selectedCommunityName } from '../lib/membership'
import { useBillingPeriodParams } from '../lib/useBillingPeriodParams'

/**
 * Show device data at /my-energy (alias /live). Participants see their own history. Managers,
 * viewers and admins see community live data. Billing uses the grid operator's readings
 * separately.
 */
export function MyEnergyPage() {
    const { t } = useTranslation()
    const { user } = useAuth()
    const { selectedZevId, selectedZev, entries } = useManagedZev()
    const { isZevScope, isParticipantScope } = useCommunityAccess()
    const scopeNote = useScopeNote()

    const selectedMembership = user?.memberships?.find((membership) => membership.zev === selectedZevId)
    const interval =
        (selectedZev?.billing_interval as BillingInterval | undefined) ?? selectedMembership?.zev_billing_interval
    const { period, setPeriod, isReady: periodReady } = useBillingPeriodParams({
        interval,
        ready: isZevScope ? !!selectedZev : isParticipantScope,
        scopeId: selectedZevId,
        fallback: 'current',
        scopeChange: 'reset',
        clearOnCommunityChange: 'participant',
    })

    return (
        <div className="page-stack">
            <PageHeader
                eyebrow={selectedCommunityName({ selectedZev, entries, selectedZevId })}
                communitySwitch
                scopeNote={scopeNote}
                title={t(isZevScope ? 'pages.myEnergy.titleCommunity' : 'pages.myEnergy.title')}
                description={t(isZevScope ? 'pages.myEnergy.descriptionCommunity' : 'pages.myEnergy.description')}
            />
            <ScopeGuard skeleton="kpiRow">
                <MyEnergyView interval={interval} period={period} onPeriodChange={setPeriod} periodReady={periodReady} />
            </ScopeGuard>
        </div>
    )
}
