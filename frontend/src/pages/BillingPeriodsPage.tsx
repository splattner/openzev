import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Disclosure } from '../components/Disclosure'
import { BillingPeriodCard } from '../components/BillingPeriodCard'
import { PageSkeleton } from '../components/PageSkeleton'
import { groupPeriodCards, periodKey } from '../features/overview/periodCards'
import { attentionText } from '../features/overview/readinessPresentation'
import { formatShortDate, useAppSettings } from '../lib/appSettings'
import { fetchReadinessList } from '../lib/api/readiness'
import { queryKeys } from '../lib/api/queryKeys'
import { useCommunityAccess } from '../lib/communityAccess'
import { useManagedZev } from '../lib/managedZev'
import type { AttentionItem } from '../types/api'
import { Notice } from '../components/Notice'

type AttentionQuery = { data?: AttentionItem[]; isLoading: boolean; isError: boolean; isFetching?: boolean; refetch: () => unknown }

/** A single home for each period's work, including cross-period exceptions. */
export function BillingPeriodsPage({ attentionQuery }: { attentionQuery?: AttentionQuery } = {}) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { canWriteSelectedCommunity } = useCommunityAccess()
    const { selectedZevId, selectedZev } = useManagedZev()
    const periodsQuery = useQuery({
        queryKey: queryKeys.invoices.readinessList(selectedZevId || undefined),
        queryFn: () => fetchReadinessList(selectedZevId!),
        enabled: !!selectedZevId,
    })

    const { open, current, completed, community } = groupPeriodCards(
        periodsQuery.data ?? [], attentionQuery?.data ?? [],
    )
    const format = (value: string) => formatShortDate(value, settings)
    // Unknown alert state must not present a period as fully processed.
    const alertsKnown = !attentionQuery || (!attentionQuery.isLoading && !attentionQuery.isError)
    const loaded = !periodsQuery.isLoading && !periodsQuery.isError && alertsKnown

    return (
        <section className="billing-periods page-stack" id="billing-periods">
            {periodsQuery.isLoading && <PageSkeleton variant="cardList" />}
            {periodsQuery.isError && <Notice tone="error" onRetry={() => void periodsQuery.refetch()} isRetrying={periodsQuery.isFetching}>{t('pages.billingPeriods.failed')}</Notice>}
            {attentionQuery?.isLoading && <PageSkeleton variant="card" />}
            {attentionQuery?.isError && <Notice tone="error" onRetry={() => void attentionQuery.refetch()} isRetrying={attentionQuery.isFetching}>{t('pages.dashboard.attention.failed')}</Notice>}
            {community.length > 0 && (
                <section className="card overview-community-notices">
                    <h2>{t('pages.overview.cards.communityNotices')}</h2>
                    <ul>{community.map((item) => (
                        <li key={item.id} className={item.type === 'email_failed' ? 'overview-period-issue' : 'overview-period-caution'}>
                            <Link to={item.link}>{attentionText(item, t, format)}</Link>
                        </li>
                    ))}</ul>
                </section>
            )}
            {open.length > 0 ? (
                <section aria-labelledby="overview-period-work-title">
                    <h2 className="eyebrow overview-period-section-title" id="overview-period-work-title">{t('pages.overview.cards.workTitle')}</h2>
                    <div className="overview-period-grid">
                        {open.map((entry) => <BillingPeriodCard key={`${selectedZevId}/${periodKey(entry.period)}`}
                            entry={entry} readOnly={!canWriteSelectedCommunity} showGridBalance={selectedZev?.zev_type === 'zev'} />)}
                    </div>
                </section>
            ) : loaded && completed.length > 0 && community.length === 0 ? (
                <div className="card overview-caught-up">
                    <h2>{t('pages.overview.cards.noWork')}</h2>
                </div>
            ) : null}
            {current.map(({ period }) => (
                <div className="card billing-current-period" key={periodKey(period)}>
                    <div>
                        <h2 className="eyebrow">{t('pages.billingPeriods.currentTitle')}</h2>
                        <strong className="billing-current-period-range">{format(period.start)} – {format(period.end)}</strong>
                    </div>
                    <p>{t('pages.billingPeriods.collectingDescription')}</p>
                </div>
            ))}
            {completed.length > 0 && alertsKnown && (
                <Disclosure className="overview-period-details overview-period-history" summary={t('pages.billingPeriods.completedSummary')}>
                    <ul>{[...completed].reverse().map(({ period }) => (
                        <li key={periodKey(period)}>
                            <span className="overview-history-range" id={`history-${period.start}-${period.end}`}>
                                {format(period.start)} – {format(period.end)}
                            </span>
                            <Link
                                className="button button-secondary button-compact"
                                aria-describedby={`history-${period.start}-${period.end}`}
                                to={`/billing/invoices?period_start=${period.start}&period_end=${period.end}`}
                            >
                                {t('pages.billingPeriods.openInvoices')}
                            </Link>
                        </li>
                    ))}</ul>
                </Disclosure>
            )}
        </section>
    )
}
