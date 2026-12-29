import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { StatCard } from '../../components/StatCard'
import { fetchBackupStatus } from '../../lib/api/backups'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatDateTime, useAppSettings } from '../../lib/appSettings'
import { BackupDestinationsSection } from './BackupDestinationsSection'
import { BackupJobsSection } from './BackupJobsSection'
import { BackupScheduleSection } from './BackupScheduleSection'
import { BackupRestoreSection } from './BackupRestoreSection'
import { PageState } from '../../components/PageState'
import { Notice } from '../../components/Notice'
import { Link } from 'react-router-dom'

/** The `backup` tab of System Settings: is it safe, where does it go, what has run. */
export function BackupSettingsSection({ onTrackingRestore }: { onTrackingRestore?: (active: boolean) => void } = {}) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const statusQuery = useQuery({ queryKey: queryKeys.backups.status(), queryFn: fetchBackupStatus })
    const status = statusQuery.data

    return (
        <div className="page-stack">
            <div className="actions-row actions-row-wrap">
                <Link to="/admin/health">{t('pages.adminOverview.tabs.health')}</Link>
                <Link to="/admin/audit?action_category=system">{t('pages.backups.activity')}</Link>
            </div>
            <PageState
                isLoading={statusQuery.isLoading}
                isError={statusQuery.isError && !status}
                error={t('pages.backups.loadError')}
                onRetry={() => void statusQuery.refetch()}
                isRetrying={statusQuery.isFetching}
            >
                {statusQuery.isError && status && (
                    <Notice tone="warning" onRetry={() => void statusQuery.refetch()} isRetrying={statusQuery.isFetching}>
                        {t('pages.backups.refreshError')}
                    </Notice>
                )}
                <section className="card page-stack">
                    <p className="muted m-0">{t('pages.backups.intro')}</p>

                    {status?.stale && (
                        <Notice tone="error" role="status">
                            <strong>{t('pages.backups.status.staleTitle')}</strong>
                            <div>
                                {status.age_hours == null
                                    ? t('pages.backups.status.staleNever')
                                    : t('pages.backups.status.stale', {
                                          hours: Math.round(status.age_hours),
                                          interval: status.schedule_interval_hours ?? 0,
                                      })}
                            </div>
                        </Notice>
                    )}

                    {status?.encryption_key_problem ? (
                        <Notice tone="error" role="status">
                            {t('pages.backups.status.keyProblem', { problem: status.encryption_key_problem })}
                        </Notice>
                    ) : status && !status.encrypted && status.encryption_required ? (
                        <Notice tone="error" role="status">
                            <strong>{t('pages.backups.status.blockedTitle')}</strong>
                            <div>{t('pages.backups.status.blocked')}</div>
                        </Notice>
                    ) : status && !status.encrypted ? (
                        <div className="warning-text" role="status">
                            <p className="m-0"><strong>{t('pages.backups.status.unencryptedTitle')}</strong></p>
                            <p className="m-0">{t('pages.backups.status.unencrypted')}</p>
                        </div>
                    ) : status ? (
                        <div className="info-banner">
                            {t('pages.backups.status.encrypted', { fingerprint: status.encryption_key_fingerprint })}
                        </div>
                    ) : null}
                </section>

                <section className="stat-grid stat-grid--wide">
                    <StatCard
                        label={t('pages.backups.status.lastSuccess')}
                        value={
                            status?.last_successful
                                ? formatDateTime(status.last_successful.completed_at, settings)
                                : t('pages.backups.status.never')
                        }
                        hint={status?.last_successful?.destination_name || undefined}
                        tone={status?.last_successful ? 'success' : 'warning'}
                    />
                    {status?.last_failed && (
                        <StatCard
                            label={t('pages.backups.status.lastFailed')}
                            value={formatDateTime(status.last_failed.completed_at ?? status.last_failed.created_at, settings)}
                            hint={status.last_failed.error_message || undefined}
                            tone="danger"
                        />
                    )}
                    <StatCard label={t('pages.backups.status.enabledDestinations')} value={status?.destinations_enabled ?? 0} />
                </section>
            </PageState>
            <BackupDestinationsSection status={status} />
            <BackupScheduleSection status={status} />
            <BackupJobsSection status={status} />
            <p className="muted m-0">
                {t('pages.backups.restoreNotice', {
                    restoreCommand: 'python manage.py openzev_restore --mode instance --from <archive>',
                    command: 'python manage.py openzev_backup_verify',
                })}
            </p>
            <BackupRestoreSection status={status} onTrackingRestore={onTrackingRestore} />
        </div>
    )
}
