import { Fragment } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { StatCard } from '../components/StatCard'
import { fetchDashboardStats } from '../lib/api/invoices'
import { PageSkeleton } from '../components/PageSkeleton'
import { queryKeys } from '../lib/api/queryKeys'
import { formatChfAmount } from '../lib/numbers'
import { PageHeader } from '../components/PageHeader'
import { Notice } from '../components/Notice'
import { Link } from 'react-router-dom'
import { Toolbar } from '../components/Toolbar'

export function AdminDashboardPage({ embedded = false }: { embedded?: boolean }) {
    const { t } = useTranslation()
    const { data: stats, isLoading, error, isFetching, refetch } = useQuery({
        queryKey: queryKeys.invoices.dashboard(),
        queryFn: fetchDashboardStats,
        refetchInterval: 30000,
    })

    const header = embedded ? null : (
        <PageHeader eyebrow={t('nav.platformScope')} title={t('nav.adminOverview')} />
    )

    if (isLoading) {
        return (
            <div className="page-stack">
                {header}
                <PageSkeleton variant="kpiRow" />
            </div>
        )
    }

    // Full-page error only when there is nothing to show; a failed background
    // poll keeps `data` populated.
    if (error && !stats) {
        return (
            <div className="page-stack">
                {header}
                <Notice tone="error" onRetry={() => void refetch()} isRetrying={isFetching}>{t('common.error')}</Notice>
            </div>
        )
    }

    if (!stats) {
        return (
            <div className="page-stack">
                {header}
                <p className="muted">{t('common.noData')}</p>
            </div>
        )
    }

    const statuses = [
        { key: 'draft', label: t('invoice.status.draft'), value: stats.invoices.draft },
        { key: 'approved', label: t('invoice.status.approved'), value: stats.invoices.approved },
        { key: 'sent', label: t('invoice.status.sent'), value: stats.invoices.sent },
        { key: 'paid', label: t('invoice.status.paid'), value: stats.invoices.paid },
        { key: 'cancelled', label: t('invoice.status.cancelled'), value: stats.invoices.cancelled },
    ]
    const invoiceCount = statuses.reduce((sum, status) => sum + status.value, 0)

    return (
        <div className="page-stack">
            {header}

            {error && <Notice tone="error" onRetry={() => void refetch()} isRetrying={isFetching}>{t('common.error')}</Notice>}

            <div className="grid admin-totals">
                <StatCard label={t('entity.zevs')} value={stats.zevs.total} />
                <StatCard label={t('entity.participants')} value={stats.participants.total} />
                <StatCard label={t('invoice.totalRevenue')} value={formatChfAmount(stats.invoices.total_revenue)} currency="CHF" accent />
            </div>

            <div className="grid admin-breakdowns">
                <section className="card">
                    <Toolbar actions={<Link to="/admin/invoices">{t('nav.adminInvoices')}</Link>}>
                        <h2>{t('invoice.statusBreakdown')}</h2>
                    </Toolbar>
                    <p className="muted mt-05">{t('invoice.statusShareHint')}</p>
                    <dl className="invoice-status-chart">
                        {statuses.map(({ key, label, value }) => (
                            <Fragment key={key}>
                                <dt>{label}</dt>
                                <dd>
                                    <span className="invoice-status-track" aria-hidden="true">
                                        <span style={{ width: invoiceCount ? `${100 * value / invoiceCount}%` : '0%' }} />
                                    </span>
                                    {value}
                                </dd>
                            </Fragment>
                        ))}
                    </dl>
                </section>

                <section className="card">
                    <Toolbar actions={<Link to="/admin/health">{t('pages.adminOverview.tabs.health')}</Link>}>
                        <h2>{t('email.statistics')}</h2>
                    </Toolbar>
                    <div className="grid admin-email-counts">
                        <StatCard label={t('email.totalEmails')} value={stats.emails.total} flat />
                        <StatCard label={t('email.sent')} value={stats.emails.sent} flat tone={stats.emails.sent > 0 ? 'success' : undefined} />
                        <StatCard label={t('email.pending')} value={stats.emails.pending} flat tone={stats.emails.pending > 0 ? 'warning' : undefined} />
                        <StatCard label={t('email.failed')} value={stats.emails.failed} flat tone={stats.emails.failed > 0 ? 'danger' : undefined} />
                        {stats.emails.unknown > 0 && (
                            <StatCard label={t('pages.invoices.emailLogs.status.unknown')} value={stats.emails.unknown} flat tone="warning" />
                        )}
                    </div>
                </section>
            </div>
        </div>
    )
}
