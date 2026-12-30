import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { formatShortDate, useAppSettings } from '../lib/appSettings'
import { billingPeriodName } from '../lib/billingPeriod'
import { appLocale, daysInPeriod } from '../lib/dates'
import { MAX_GRID_DAYS } from '../lib/gridBalance'
import { Disclosure } from './Disclosure'
import { groupInvoiceAlerts, isOpenStep, primaryPeriodStep, type PeriodCardEntry } from '../features/overview/periodCards'
import { attentionText, stepBreakdown, stepDetailText, type StepBreakdown } from '../features/overview/readinessPresentation'
import type { ReadinessStep } from '../types/api'

function stepSeverityClass(step: ReadinessStep): string {
    const needsAttention = step.status === 'warn' || (
        step.status === 'todo' && (step.key === 'tariffs' || step.key === 'charges')
    )
    if (!needsAttention) return ''
    return ['assignments', 'tariffs', 'generation_conflicts'].includes(step.key)
        ? 'overview-period-issue' : 'overview-period-caution'
}

function BreakdownList({ rows, more }: StepBreakdown) {
    return (
        <>
            {rows.length > 0 && (
                <ul className="overview-step-breakdown" role="list">
                    {rows.map((row, index) => (
                        <li key={index} className={row.days ? 'overview-meter' : undefined}>
                            <span>{row.label}</span>
                            {row.days && <span>{row.days}</span>}
                            {row.dates?.map(date => <span className="muted" key={date}>{date}</span>)}
                        </li>
                    ))}
                </ul>
            )}
            {more && <span className="muted">{more}</span>}
        </>
    )
}

export function GridBalanceLink({ period, rangeId }: { period: { start: string; end: string }; rangeId: string }) {
    const { t } = useTranslation()
    if (daysInPeriod(period.start, period.end) > MAX_GRID_DAYS) return null
    return (
        <p className="overview-period-grid-link">
            <Link className="text-link" aria-describedby={rangeId}
                to={`/dashboard?tab=grid-balance&period_start=${period.start}&period_end=${period.end}`}>
                {t('pages.gridBalance.title')}
            </Link>
        </p>
    )
}

export function BillingPeriodCard({ entry, readOnly = false, showGridBalance }: { entry: PeriodCardEntry; readOnly?: boolean; showGridBalance?: boolean }) {
    const { t } = useTranslation()
    const headingId = useId()
    const rangeId = useId()
    const { settings } = useAppSettings()
    const { period, readiness, alerts } = entry
    const format = (date: string) => formatShortDate(date, settings)
    const primary = primaryPeriodStep(entry)
    const overdue = alerts.filter((item) => item.type === 'invoice_overdue').length
    const sentStep = period.ended === false ? undefined : readiness?.steps.find((step) => step.key === 'sent')
    const failed = Math.max(alerts.filter((item) => item.type === 'email_failed').length, sentStep?.failed ?? 0)
    const unconfirmed = Math.max(alerts.filter((item) => item.type === 'email_unconfirmed').length, sentStep?.unconfirmed ?? 0)
    const warnings = period.ended === false ? [] : (readiness?.steps ?? []).filter(
        (step) => step.status === 'warn' && step !== primary,
    )
    const emphasizeAction = Boolean(primary?.link) && !overdue && !failed && !unconfirmed
        && warnings.length === 0 && primary?.status !== 'warn'
    const invoicesUrl = `/billing/invoices?period_start=${period.start}&period_end=${period.end}`
    const destination = primary?.link || alerts[0]?.link || invoicesUrl
    function actionLabel() {
        if (primary?.link && readiness) {
            if (primary.key === 'approved' || primary.key === 'charges') return t('pages.overview.cards.reviewInvoices')
            if (primary.key === 'sent' && primary.count === 0 && unconfirmed) return t('pages.overview.cards.reviewDelivery')
            const issues = primary.detail_data?.price_issues
            if (issues?.includes('premium_reading_resolution')) return t(readOnly ? 'nav.meteringImportsTab' : 'pages.invoices.messages.importReadings')
            if (readOnly) {
                if (primary.key === 'metering' || primary.key === 'assignments') return t('nav.meteringDataQuality')
                if (primary.key === 'tariffs') return t('nav.tariffs')
                return t('pages.billingPeriods.openInvoices')
            }
            if (issues?.length) return t('pages.invoices.emptyState.tariffsAction')
            return t(`pages.dashboard.cockpit.nextActionLabels.${readiness.next_action}`)
        }
        if (overdue) return t('pages.overview.cards.viewPayments')
        if (alerts.length) return t('pages.overview.cards.reviewDelivery')
        return t('pages.billingPeriods.openInvoices')
    }
    const detail = primary ? stepDetailText(primary, t, format) : null
    const steps = period.ended === false ? [] : (readiness?.steps ?? [])
    const pendingSteps = steps.filter(isOpenStep).flatMap(step => {
        const breakdown = stepBreakdown(step, t, format)
        // Steps in the summary keep their action there.
        const inSummary = step === primary || warnings.includes(step)
        if (inSummary && !breakdown) return []
        return [{
            step,
            title: inSummary ? breakdown?.title : t(`pages.dashboard.cockpit.stepLabels.${step.key}`),
            link: inSummary ? null : step.link,
            description: inSummary ? null : stepDetailText(step, t, format) || t(`pages.dashboard.cockpit.statusLabels.${step.status}`),
            breakdown,
        }]
    })
    // Hide completed charges when this period has none.
    const completedSteps = steps.filter(
        (step) => !isOpenStep(step) && !(step.key === 'charges' && step.count === 0),
    )

    return (
        <article className="card overview-period-card" aria-labelledby={headingId}>
            <header>
                <h3 id={headingId}>{billingPeriodName(period.start, period.end, appLocale())}</h3>
                <p className="overview-period-range muted" id={rangeId}>{format(period.start)} – {format(period.end)}</p>
            </header>
            <div className="overview-period-work">
                {detail && primary && !(primary.key === 'paid' && overdue) ? <p className={`overview-period-lead ${stepSeverityClass(primary)}`}>{detail}</p> : null}
                {overdue > 0 && <p className="overview-period-lead overview-period-caution">{t('pages.overview.cards.overdue', { count: overdue })}</p>}
                {failed > 0 && <p className="overview-period-lead overview-period-issue">{t('pages.overview.cards.failed', { count: failed })}</p>}
                {unconfirmed > 0 && <p className="overview-period-lead overview-period-caution">{t('pages.overview.cards.unconfirmed', { count: unconfirmed })}</p>}
                {warnings.map((step) => (
                    <p key={step.key} className={`overview-period-warning ${stepSeverityClass(step)}`}>
                        {step.link ? <Link to={step.link}>{stepDetailText(step, t, format) || t(`pages.dashboard.cockpit.stepLabels.${step.key}`)}</Link>
                            : stepDetailText(step, t, format) || t(`pages.dashboard.cockpit.stepLabels.${step.key}`)}
                    </p>
                ))}
            </div>
            <Link className={`button button-${emphasizeAction ? 'primary' : 'secondary'}`} to={destination} aria-describedby={rangeId}>
                {actionLabel()}
            </Link>
            <footer>
                {showGridBalance && period.ended !== false && (
                    <GridBalanceLink period={period} rangeId={rangeId} />
                )}
                {(pendingSteps.length > 0 || alerts.length > 0 || (primary?.key === 'paid' && overdue > 0)) && (
                    <Disclosure className="overview-period-details" summary={t('pages.overview.cards.details')}>
                        <ul className="overview-period-pending" role="list">
                            {primary?.key === 'paid' && overdue > 0 && detail && <li>{detail}</li>}
                            {pendingSteps.map(({ step, title, link, description, breakdown }) => (
                                <li key={step.key}>
                                    {link ? (
                                        <Link className="overview-step-link" to={link} aria-describedby={rangeId}>{title}</Link>
                                    ) : <strong className={description ? undefined : stepSeverityClass(step)}>{title}</strong>}
                                    {description && <span className={stepSeverityClass(step) || 'muted'}>{description}</span>}
                                    {breakdown && <BreakdownList {...breakdown} />}
                                </li>
                            ))}
                            {groupInvoiceAlerts(alerts).map((group) => (
                                <li key={group[0].invoice_id || group[0].id}>
                                    <Link to={group[0].link}>{group[0].invoice_number || t('pages.billingPeriods.openInvoices')}</Link>
                                    {group.map((item) => <span key={item.id} className="muted">{attentionText(item, t, format)}</span>)}
                                </li>
                            ))}
                        </ul>
                    </Disclosure>
                )}
                {completedSteps.length > 0 && (
                    <Disclosure className="overview-period-details overview-period-verified" summary={t('pages.overview.cards.verified')}>
                        <ul role="list">
                            {completedSteps.map((step) => (
                                <li key={step.key}>
                                    <span aria-hidden="true" className="overview-step-check">✓</span>
                                    <span>{t(`pages.dashboard.cockpit.stepLabels.${step.key}`)}</span>
                                </li>
                            ))}
                        </ul>
                    </Disclosure>
                )}
            </footer>
        </article>
    )
}
