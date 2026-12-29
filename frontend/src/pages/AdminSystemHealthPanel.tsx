import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { formatDateTime } from '../lib/appSettings'
import { formatBytes } from '../lib/numbers'
import { queryKeys } from '../lib/api/queryKeys'
import { fetchSystemHealth } from '../lib/api/auth'
import { PageSkeleton } from '../components/PageSkeleton'
import type { SystemHealth, SystemHealthStatus } from '../types/api'
import { Notice } from '../components/Notice'

type ProbeProps = {
    status: SystemHealthStatus
    title: string
    children: React.ReactNode
}

function ProbeCard({ status, title, children }: ProbeProps) {
    const { t } = useTranslation()
    return (
        <div className="card system-health-probe">
            <h3 className="mt-0">{title}</h3>
            <p className={status === 'degraded' ? 'muted warning-text' : 'muted'}>
                <span className={`dot dot-${status}`} aria-hidden="true" />
                {t(`pages.adminOverview.health.status.${status}`)}
            </p>
            {children}
        </div>
    )
}

function ForecastHealth({ probe }: { probe: SystemHealth['supplementary'] }) {
    const { t } = useTranslation()
    const { forecast_sources: total, forecast_stale: stale } = probe
    if (!total || stale == null || probe.live_flag_enabled === false) return null
    const majorityStale = stale * 2 > total
    return (
        <>
            <p className={majorityStale ? 'text-error' : 'muted m-0'}>
                {t('pages.adminOverview.health.supplementary.forecasts', { stale, total })}
            </p>
            {majorityStale && (
                <p className="muted">{t('pages.adminOverview.health.supplementary.forecastHelp')}</p>
            )}
        </>
    )
}

export function AdminSystemHealthPanel() {
    const { t } = useTranslation()
    const { data: health, isLoading, isError, isFetching, refetch } = useQuery({
        queryKey: queryKeys.auth.systemHealth(),
        queryFn: fetchSystemHealth,
        // Health is a point-in-time snapshot, not a live monitor: refetch when
        // the admin revisits the tab rather than on a timer.
        staleTime: 60_000,
    })

    if (isLoading) {
        return <PageSkeleton variant="table" />
    }

    if (isError || !health) {
        return <Notice tone="error" onRetry={() => void refetch()} isRetrying={isFetching}>{t('common.error')}</Notice>
    }

    return (
        <div className="page-stack">
            <div className="grid grid-3">
                <ProbeCard status={health.database.status} title={t('pages.adminOverview.health.database.title')}>
                    <p className="muted m-0">
                        {health.database.engine}
                        {health.database.size_bytes != null && (
                            <> · {formatBytes(health.database.size_bytes)}</>
                        )}
                    </p>
                </ProbeCard>
                <ProbeCard status={health.celery.status} title={t('pages.adminOverview.health.celery.title')}>
                    <p className="muted m-0">
                        {health.celery.workers_responding == null
                            ? t('pages.adminOverview.health.celery.noWorkers')
                            : t('pages.adminOverview.health.celery.workers', { count: health.celery.workers_responding })}
                        {health.celery.queue_depth != null && (
                            <> · {t('pages.adminOverview.health.celery.queueDepth', { count: health.celery.queue_depth })}</>
                        )}
                    </p>
                    {health.celery.detail && <p className="muted text-error">{health.celery.detail}</p>}
                </ProbeCard>
                <ProbeCard status={health.mfa.status} title={t('pages.adminOverview.health.mfa.title')}>
                    {health.mfa.encryption_key_problem ? (
                        <p className="muted text-error m-0">{t('pages.adminOverview.health.mfa.malformed')}</p>
                    ) : (
                        <p className="muted m-0">
                            {t(health.mfa.encryption_key_configured
                                ? 'pages.adminOverview.health.mfa.configured'
                                : 'pages.adminOverview.health.mfa.notConfigured')}
                        </p>
                    )}
                </ProbeCard>
                <ProbeCard status={health.backups.status} title={t('pages.adminOverview.health.backups.title')}>
                    <p className="muted m-0">
                        {health.backups.status === 'unknown'
                            ? t('pages.adminOverview.health.backups.notSetUp')
                            : health.backups.last_successful_at
                              ? t('pages.adminOverview.health.backups.last', {
                                    time: formatDateTime(health.backups.last_successful_at),
                                })
                              : t('pages.adminOverview.health.backups.never')}
                    </p>
                    {health.backups.stale && (
                        <p className="muted text-error">{t('pages.adminOverview.health.backups.stale')}</p>
                    )}
                    {health.backups.status !== 'unknown' && health.backups.encrypted === false && (
                        <p className="muted text-error">
                            {health.backups.encryption_required || health.backups.encryption_key_problem
                                ? t('pages.adminOverview.health.backups.blocked')
                                : t('pages.adminOverview.health.backups.unencrypted')}
                        </p>
                    )}
                    <p className="muted m-0">
                        <Link to="/admin/system-settings?tab=backup">{t('pages.adminOverview.health.backups.manage')}</Link>
                    </p>
                </ProbeCard>
                <ProbeCard status={health.supplementary.status} title={t('pages.adminOverview.health.supplementary.title')}>
                    <p className="muted m-0">
                        {health.supplementary.feature_enabled === false
                            ? t('pages.adminOverview.health.supplementary.off')
                            : health.supplementary.feature_enabled
                              ? t('pages.adminOverview.health.supplementary.sources', {
                                    count: Object.values(health.supplementary.sources_by_status ?? {}).reduce((sum, n) => sum + n, 0),
                                })
                              : t('pages.adminOverview.health.supplementary.unavailable')}
                    </p>
                    {health.supplementary.feature_enabled && !health.supplementary.encryption_key_configured && (
                        <p className="muted text-error">{t('pages.adminOverview.health.supplementary.noKey')}</p>
                    )}
                    {!!health.supplementary.stale_sources && (
                        <p className="muted text-error">
                            {t('pages.adminOverview.health.supplementary.stale', { count: health.supplementary.stale_sources })}
                        </p>
                    )}
                    {health.supplementary.oldest_last_success_at && (
                        <p className="muted m-0">
                            {t('pages.adminOverview.health.supplementary.oldest', {
                                time: formatDateTime(health.supplementary.oldest_last_success_at),
                            })}
                        </p>
                    )}
                    <ForecastHealth probe={health.supplementary} />
                    <p className="muted m-0">
                        <Link to="/admin/system-settings?tab=features">{t('pages.adminOverview.health.supplementary.manage')}</Link>
                    </p>
                </ProbeCard>
                <ProbeCard status={health.email.status} title={t('pages.adminOverview.health.email.title')}>
                    <p className="muted m-0">
                        {t(`pages.adminOverview.health.email.mode.${health.email.mode}`)}
                    </p>
                </ProbeCard>
                {health.credentials && (
                    <ProbeCard status={health.credentials.status} title={t('pages.adminOverview.health.credentials.title')}>
                        <p className={health.credentials.status === 'degraded' ? 'muted text-error m-0' : 'muted m-0'}>
                            {t(health.credentials.status === 'degraded'
                                ? 'pages.adminOverview.health.credentials.invalid'
                                : health.credentials.encryption_key_configured
                                    ? 'pages.adminOverview.health.credentials.configured'
                                    : 'pages.adminOverview.health.credentials.missing')}
                        </p>
                    </ProbeCard>
                )}
            </div>

            <p className="muted">
                {t('pages.adminOverview.health.checkedAt', { time: formatDateTime(health.checked_at) })}
            </p>
        </div>
    )
}
