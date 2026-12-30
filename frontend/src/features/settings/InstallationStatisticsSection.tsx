import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Disclosure } from '../../components/Disclosure'
import { Notice } from '../../components/Notice'
import { PageState } from '../../components/PageState'
import { StatCard } from '../../components/StatCard'
import { fetchInstallationStatisticsPreview } from '../../lib/api/auth'
import { queryKeys } from '../../lib/api/queryKeys'
import { InstallationReportingPanel } from './InstallationReportingPanel'

export function InstallationStatisticsSection() {
    const { t } = useTranslation()
    return (
        <section className="card form-section" aria-labelledby="installation-statistics-title">
            <div className="settings-intro">
                <h3 id="installation-statistics-title">{t('adminSystemSettings.installationStatistics.title')}</h3>
                <p className="muted m-0">{t('adminSystemSettings.installationStatistics.description')}</p>
            </div>
            <InstallationReportingPanel />
            <Disclosure summary={t('adminSystemSettings.installationStatistics.preview')} lazy>
                <StatisticsPreview />
            </Disclosure>
        </section>
    )
}

function StatisticsPreview() {
    const { t } = useTranslation()
    const query = useQuery({
        queryKey: queryKeys.auth.installationStatisticsPreview(),
        queryFn: ({ signal }) => fetchInstallationStatisticsPreview(signal),
        staleTime: Infinity,
        gcTime: 0,
        retry: false,
    })
    if (query.isPaused) {
        return <Notice tone="warning">{t('adminSystemSettings.installationStatistics.offline')}</Notice>
    }
    const { data } = query
    return (
        <PageState
            isLoading={query.isLoading}
            skeleton="lines"
            isError={query.isError}
            error={t('adminSystemSettings.installationStatistics.loadError')}
            onRetry={() => void query.refetch()}
        >
            {data && (
                <div className="grid installation-statistics">
                    <div className="form-section">
                        <div className="grid installation-counts">
                            <StatCard flat label={t('adminSystemSettings.installationStatistics.zevsTotal')} value={data.zevs_total} />
                            <StatCard flat label={t('adminSystemSettings.installationStatistics.zevsEnabled')} value={data.zevs_enabled} />
                            <StatCard flat label={t('adminSystemSettings.installationStatistics.participationsTotal')} value={data.participations_total} />
                            <StatCard flat label={t('adminSystemSettings.installationStatistics.participationsCurrent')} value={data.participations_current} />
                        </div>
                        <p className="muted m-0">{t('adminSystemSettings.installationStatistics.counting')}</p>
                    </div>
                    <figure className="m-0">
                        <pre><code>{JSON.stringify(data, null, 2)}</code></pre>
                        <figcaption className="muted mt-05">{t('adminSystemSettings.installationStatistics.exampleIds')}</figcaption>
                    </figure>
                </div>
            )}
        </PageState>
    )
}
