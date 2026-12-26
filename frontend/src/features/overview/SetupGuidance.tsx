import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import type { ReadinessResponse, ReadinessSetupBlock } from '../../types/api'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'

/** Assignment, billing-settings and issuer warnings, rendered beside period work. */
function SetupWarnings({ setup, readOnly }: { setup: ReadinessSetupBlock | null | undefined; readOnly: boolean }) {
    const { t } = useTranslation()
    if (!setup) return null
    const [meterMessage, meterAction] = setup.metering_points
        ? ['pages.dashboard.cockpit.setupIncomplete', 'pages.dashboard.cockpit.setupAssignLink']
        : ['common.noMeteringPoints', 'pages.dashboard.cockpit.setupMeteringPoints']
    const issuerMessage = setup.issuer_missing === 'address'
        ? 'pages.dashboard.cockpit.setupIssuerAddress'
        : 'pages.dashboard.cockpit.setupIssuer'
    const meterLink = setup.complete ? null : setup.assignment_link
    const ibanLink = setup.billing_settings_complete ? null : setup.billing_settings_link
    const issuerLink = setup.issuer_complete ? null : setup.issuer_link
    if (!meterLink && !ibanLink && !issuerLink) return null
    return (
        <div className="setup-guidance-warnings" role="status">
            {meterLink ? (
                <p className="warning-banner">
                    {t(meterMessage)}{' '}
                    <Link to={meterLink}>{t(readOnly ? 'nav.meteringPoints' : meterAction)}</Link>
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
                    {t(issuerMessage)}{' '}
                    <Link to={issuerLink}>
                        {t('pages.dashboard.cockpit.setupIssuerLink')}
                    </Link>
                </p>
            ) : null}
        </div>
    )
}

function SetupChecklist({ setup, readOnly }: { setup: NonNullable<ReadinessResponse['setup']>; readOnly: boolean }) {
    const { t } = useTranslation()
    function step(complete: boolean, to: string, label: string, action: string) {
        return (
            <li>
                <Link to={to}>
                    <span className="muted">{t(complete ? 'pages.dashboard.cockpit.setupDone' : 'pages.dashboard.cockpit.setupTodo')} </span>
                    <span>{t(complete || readOnly ? label : action)}</span>
                </Link>
            </li>
        )
    }
    return (
        <ul className="setup-guidance-list">
            {step(setup.participants > 0, '/participants', 'nav.participants', 'pages.dashboard.cockpit.setupParticipants')}
            {step(setup.metering_points > 0, '/metering/points', 'nav.meteringPoints', 'pages.dashboard.cockpit.setupMeteringPoints')}
            {step(setup.tariffs > 0, '/tariffs', 'nav.tariffs', 'pages.dashboard.cockpit.setupTariffs')}
            {step(setup.settings_complete, '/zev-settings/billing', 'pages.dashboard.cockpit.setupIbanLink', 'pages.dashboard.cockpit.setupSettings')}
        </ul>
    )
}

/** First-run guidance and setup warnings for the manager Overview. */
export function SetupGuidance({
    readinessQuery,
    readOnly = false,
}: {
    readOnly?: boolean
    readinessQuery: { isLoading: boolean; isError: boolean; data?: ReadinessResponse; isFetching?: boolean; refetch: () => unknown }
}) {
    const { t } = useTranslation()
    const readiness = readinessQuery.data

    if (readinessQuery.isLoading) return <PageSkeleton variant="card" />
    if (readinessQuery.isError || !readiness) {
        return <Notice tone="error" onRetry={() => void readinessQuery.refetch()} isRetrying={readinessQuery.isFetching}>{t('pages.dashboard.cockpit.failed')}</Notice>
    }

    if (readiness.period) return <SetupWarnings setup={readiness.setup} readOnly={readOnly} />

    if (readiness.awaiting_first_period || !readiness.setup) {
        return (
            <section className="card">
                <h2>{t('pages.dashboard.cockpit.title')}</h2>
                <p className="muted">{t('pages.dashboard.cockpit.awaitingFirstPeriod')}</p>
                <SetupWarnings setup={readiness.setup} readOnly={readOnly} />
            </section>
        )
    }

    return (
        <section className="card">
            <h2>{t(readOnly ? 'nav.setupGroup' : 'pages.dashboard.cockpit.firstRunTitle')}</h2>
            <SetupChecklist setup={readiness.setup} readOnly={readOnly} />
        </section>
    )
}
