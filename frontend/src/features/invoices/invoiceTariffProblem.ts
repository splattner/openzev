import type { TFunction } from 'i18next'
import { apiErrorPayload } from '../../lib/api/errors'
import { formatDateTime } from '../../lib/appSettings'
import type { AppSettings } from '../../types/api'

const actions = {
    quality: { to: '/metering/quality', label: 'nav.meteringDataQuality' },
    tariffs: { to: '/tariffs', label: 'pages.invoices.emptyState.tariffsAction' },
    imports: { to: '/metering/imports', label: 'pages.invoices.messages.importReadings' },
} as const

const problems = {
    supply_demand_incomplete: { key: 'fixedShareProblem', issue: 'supply_demand_incomplete', timestamp: 'missing_at', action: 'quality' },
    supply_demand_resolution: { key: 'fixedShareProblem', issue: 'supply_demand_resolution', timestamp: 'missing_at', action: 'imports' },
    supply_demand_alignment: { key: 'fixedShareProblem', issue: 'supply_demand_alignment', timestamp: 'missing_at', action: 'imports' },
    fixed_share_grid_missing: { key: 'fixedShareProblem', issue: 'fixed_share_grid_missing', timestamp: 'missing_at', action: 'tariffs' },
    fixed_share_add_on_missing: { key: 'fixedShareProblem', issue: 'fixed_share_add_on_missing', timestamp: 'missing_at', action: 'tariffs' },
    fixed_share_feed_in_missing: { key: 'fixedShareProblem', issue: 'fixed_share_feed_in_missing', timestamp: 'missing_at', action: 'tariffs' },
    fixed_share_feed_in_overlap: { key: 'fixedShareProblem', issue: 'fixed_share_feed_in_overlap', timestamp: 'missing_at', action: 'tariffs' },
    fixed_share_local_overlap: { key: 'fixedShareProblem', issue: 'fixed_share_local_overlap', timestamp: 'missing_at', action: 'tariffs' },
    dynamic_price_gap: { key: 'dynamicPriceGap', timestamp: 'missing_at', action: 'tariffs' },
    bfe_market_billing_unavailable: { key: 'bfeMarketBillingUnavailable', action: 'tariffs' },
    premium_reading_resolution: { key: 'premiumReadingResolution', action: 'imports' },
    premium_settlement_required: { key: 'premiumSettlementRequired', action: 'tariffs' },
    quarterly_rmp_missing: { key: 'quarterlyRmpMissing', timestamp: 'missing_at', action: 'tariffs' },
    dynamic_price_overlap: { key: 'dynamicPriceOverlap', timestamp: 'overlap_at', action: 'tariffs' },
    missing_percentage_grid_base: { key: 'missingPercentageGridBase', timestamp: 'missing_at', action: 'tariffs' },
    missing_feed_in_grid_base: { key: 'missingFeedInGridBase', timestamp: 'missing_at', action: 'tariffs' },
    premium_base_overlap: { key: 'premiumBaseOverlap', timestamp: 'overlap_from', action: 'tariffs' },
    invalid_dynamic_tariff: { key: 'invalidDynamicTariff', action: 'tariffs' },
    dynamic_reading_price_change: { key: 'dynamicReadingPriceChange', timestamp: 'reading_at', changedAt: 'price_changed_at', action: 'imports' },
    'dynamic_reading_interval_invalid:daily_start': { key: 'dynamicReadingDailyStart', timestamp: 'reading_at', action: 'imports' },
    'dynamic_reading_interval_invalid:unsupported_resolution': { key: 'dynamicReadingUnsupportedResolution', timestamp: 'reading_at', action: 'imports' },
    'dynamic_reading_interval_invalid:outside_billing_window': { key: 'dynamicReadingOutsideWindow', timestamp: 'reading_at' },
} as const

export type InvoiceTariffProblem = {
    key: (typeof problems)[keyof typeof problems]['key']
    /** Shares its wording with the readiness step. */
    issue?: string
    tariff: string
    other?: string
    timestamp?: string
    changedAt?: string
    action?: keyof typeof actions
}

export function invoiceTariffProblem(error: unknown): InvoiceTariffProblem | null {
    const payload = apiErrorPayload(error)
    if (typeof payload?.code !== 'string' || typeof payload.tariff_name !== 'string') return null
    const code = payload.code === 'dynamic_reading_interval_invalid' && typeof payload.reason === 'string'
        ? `${payload.code}:${payload.reason}`
        : payload.code
    if (!Object.hasOwn(problems, code)) return null
    const problem = problems[code as keyof typeof problems]
    const timestamp = 'timestamp' in problem ? payload[problem.timestamp] : undefined
    const changedAt = 'changedAt' in problem ? payload[problem.changedAt] : undefined
    if (code === 'premium_base_overlap' && typeof payload.other_name !== 'string') return null
    if ('timestamp' in problem && typeof timestamp !== 'string') return null
    if ('changedAt' in problem && typeof changedAt !== 'string') return null
    return {
        key: problem.key,
        issue: 'issue' in problem ? problem.issue : undefined,
        tariff: payload.tariff_name,
        other: typeof payload.other_name === 'string' ? payload.other_name : undefined,
        timestamp: typeof timestamp === 'string' ? timestamp : undefined,
        changedAt: typeof changedAt === 'string' ? changedAt : undefined,
        action: 'action' in problem ? problem.action : undefined,
    }
}

export function formatInvoiceTariffProblem(problem: InvoiceTariffProblem, t: TFunction, settings?: AppSettings) {
    return {
        message: t(`pages.invoices.messages.${problem.key}`, {
            tariff: problem.tariff,
            problem: problem.issue ? t(`pages.dashboard.cockpit.stepDetails.priceIssues.${problem.issue}`) : undefined,
            other: problem.other,
            timestamp: problem.timestamp ? formatDateTime(problem.timestamp, settings) : undefined,
            changed: problem.changedAt ? formatDateTime(problem.changedAt, settings) : undefined,
        }),
        action: problem.action ? actions[problem.action] : undefined,
    }
}
