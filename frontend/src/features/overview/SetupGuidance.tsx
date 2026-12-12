import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faCircle, faCircleCheck } from '@fortawesome/free-solid-svg-icons'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import type { ReadinessResponse, ReadinessSetupBlock } from '../../types/api'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'

/** Assignment, billing-settings and issuer warnings, rendered beside period work. */
function SetupWarnings({ setup }: { setup: ReadinessSetupBlock | null | undefined }) {
    const { t } = useTranslation()
    if (!setup) return null
    const [meterMessage, meterAction] = setup.metering_points
        ? ['pages.dashboard.cockpit.setupIncomplete', 'pages.dashboard.cockpit.setupAssignLink']
        : ['common.noMeteringPoints', 'pages.dashboard.cockpit.setupMeteringPoints']
    const meterLink = setup.complete ? null : setup.assignment_link
    const ibanLink = setup.billing_settings_complete ? null : setup.billing_settings_link
    const issuerLink = setup.issuer_complete ? null : setup.issuer_link
    if (!meterLink && !ibanLink && !issuerLink) return null
    return (
        <div className="setup-guidance-warnings" role="status">
            {meterLink ? (
                <p className="warning-banner">
                    {t(meterMessage)}{' '}
                    <Link to={meterLink}>{t(meterAction)}</Link>
                </p>
            ) : null}
            {ibanLink ? (
                <p className="warning-banner">
                    {t('pages.dashboard.cockpit.setupIban')}{' '}
                    <Link to={ibanLink}>
                        {t('pages.dashboard.cockpit.setupIbanLink')}
                    </Link>
                </p>
            ) : null}
            {issuerLink ? (
                <p className="warning-banner">
                    {t(setup.issuer_missing === 'address'
                        ? 'pages.dashboard.cockpit.setupIssuerAddress'
                        : 'pages.dashboard.cockpit.setupIssuer')}{' '}
                    <Link to={issuerLink}>
                        {t('pages.dashboard.cockpit.setupIssuerLink')}
                    </Link>
                </p>
            ) : null}
        </div>
    )
}

function SetupChecklist({ setup }: { setup: NonNullable<ReadinessResponse['setup']> }) {
    return (
        <ul className="setup-guidance-list">
            <SetupStep complete={setup.participants > 0} to="/participants" labelKey="pages.dashboard.cockpit.setupParticipants" />
            <SetupStep complete={setup.metering_points > 0} to="/metering/points" labelKey="pages.dashboard.cockpit.setupMeteringPoints" />
            <SetupStep complete={setup.tariffs > 0} to="/tariffs" labelKey="pages.dashboard.cockpit.setupTariffs" />
            <SetupStep complete={setup.settings_complete} to="/zev-settings/billing" labelKey="pages.dashboard.cockpit.setupSettings" />
        </ul>
    )
}

function SetupStep({ complete, to, labelKey }: { complete: boolean; to: string; labelKey: string }) {
    const { t } = useTranslation()
    return (
        <li data-complete={complete}>
            <Link to={to}>
                <FontAwesomeIcon icon={complete ? faCircleCheck : faCircle} fixedWidth className="setup-guidance-icon" />
                <span>
                    <span className="visually-hidden">{t(complete ? 'pages.dashboard.cockpit.setupDone' : 'pages.dashboard.cockpit.setupTodo')} </span>
                    {t(labelKey)}
                </span>
            </Link>
        </li>
    )
}

/** First-run guidance and setup warnings for the manager Overview. */
export function SetupGuidance({
    readinessQuery,
}: {
    readinessQuery: { isLoading: boolean; isError: boolean; data?: ReadinessResponse; isFetching?: boolean; refetch: () => unknown }
}) {
    const { t } = useTranslation()
    const readiness = readinessQuery.data

    if (readinessQuery.isLoading) return <PageSkeleton variant="card" />
    if (readinessQuery.isError || !readiness) {
        return <Notice tone="error" onRetry={() => void readinessQuery.refetch()} isRetrying={readinessQuery.isFetching}>{t('pages.dashboard.cockpit.failed')}</Notice>
    }

    if (readiness.period) return <SetupWarnings setup={readiness.setup} />

    if (readiness.awaiting_first_period || !readiness.setup) {
        return (
            <section className="card">
                <h2>{t('pages.dashboard.cockpit.title')}</h2>
                <p className="muted">{t('pages.dashboard.cockpit.awaitingFirstPeriod')}</p>
                <SetupWarnings setup={readiness.setup} />
            </section>
        )
    }

    return (
        <section className="card">
            <h2>{t('pages.dashboard.cockpit.firstRunTitle')}</h2>
            <SetupChecklist setup={readiness.setup} />
        </section>
    )
}
