import { useTranslation } from 'react-i18next'
import { useAuth } from '../lib/auth'
import { useCommunityAccess, useScopeNote } from '../lib/communityAccess'
import { selectedCommunityName } from '../lib/membership'
import { useManagedZev } from '../lib/managedZev'
import { ScopeGuard } from '../components/ScopeGuard'
import { PageHeader } from '../components/PageHeader'
import { savingsPeriods, type DashboardBodyProps } from '../features/dashboard/dashboardShared'
import { ManagementDashboardBody } from '../features/dashboard/ManagementDashboardBody'
import { ParticipantDashboardBody } from '../features/dashboard/ParticipantDashboardBody'
import { type BillingInterval } from '../lib/billingPeriod'
import { useBillingPeriodParams } from '../lib/useBillingPeriodParams'
import { todayBusinessIso } from '../lib/dates'
import { lastCompleteDays } from '../features/analysis/consumption'
import { usePageNavigation } from '../lib/usePageNavigation'

export function DashboardPage() {
    const { t } = useTranslation()
    const { user } = useAuth()
    const scopeNote = useScopeNote()
    const { entries, selectedZevId, selectedZev } = useManagedZev()
    const { isZevScope: isZevScopedRole, isParticipantScope, canManage } = useCommunityAccess()

    const selectedMembership = user?.memberships?.find((membership) => membership.zev === selectedZevId)
    const interval =
        (selectedZev?.billing_interval as BillingInterval | undefined) ?? selectedMembership?.zev_billing_interval
    const { searchParams } = usePageNavigation()
    const participants = selectedMembership?.participants.filter(row => row.live) ?? []
    const savingsScope = user && selectedZevId && !selectedZev?.disabled_at && !selectedMembership?.zev_disabled
        && (canManage || participants.length)
        ? { userId: user.id, zevId: selectedZevId, participants, canManage } : undefined
    const requested = searchParams.get('tab')
    const tab = requested === 'analysis' || (requested === 'savings' && savingsScope) ? requested : 'balance'
    const { period, setPeriod, isReady: periodReady } = useBillingPeriodParams({
        interval,
        ready: isZevScopedRole ? !!selectedZev : isParticipantScope,
        scopeId: selectedZevId,
        fallback: tab === 'analysis' ? lastCompleteDays(todayBusinessIso(), 28)
            : tab === 'savings' && interval ? savingsPeriods(todayBusinessIso(), interval).previous : 'current',
        scopeChange: 'reset',
    })
    const periodProps: DashboardBodyProps = { interval, period, onPeriodChange: setPeriod, periodReady, tab, savingsScope }

    const scopeName = selectedCommunityName({ selectedZev, entries, selectedZevId })
    let descriptionKey = 'dashboard.description'
    if (tab === 'analysis') descriptionKey = isZevScopedRole ? 'pages.analysis.community' : 'pages.analysis.personal'
    else if (tab === 'savings') descriptionKey = canManage ? 'savings.management' : 'savings.description'
    else if (isZevScopedRole) descriptionKey = 'pages.energyBalancePage.description'
    else if (isParticipantScope) descriptionKey = 'dashboard.participantDescription'

    return (
        <div className="page-stack">
            <PageHeader
                eyebrow={scopeName}
                communitySwitch
                scopeNote={scopeNote}
                title={t(isZevScopedRole ? 'pages.energyBalancePage.title' : 'dashboard.title')}
                description={t(descriptionKey)}
            />

            <ScopeGuard skeleton="kpiRow">
                {isZevScopedRole ? (
                    <ManagementDashboardBody key={user?.id} {...periodProps} />
                ) : isParticipantScope ? (
                    <ParticipantDashboardBody {...periodProps} />
                ) : null}
            </ScopeGuard>
        </div>
    )
}
