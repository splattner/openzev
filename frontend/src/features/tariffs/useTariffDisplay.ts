import { formatDynamicFetchError } from './errors'
import { useTariffSources } from './useTariffSources'
import { useTranslation } from 'react-i18next'
import { formatShortDate } from '../../lib/appSettings'
import { CHF_PREFIX, finiteDecimal, formatChf, formatChfAmount, parseChf, PERCENT_SUFFIX } from '../../lib/numbers'
import type { AppSettings, DynamicTariffSource, Tariff, TariffSeries, TariffVersion } from '../../types/api'
import { validityState } from './validity'
import { MONTH_KEYS, WEEKDAY_KEYS } from './recurrence'
import { buildRateLines, dynamicPriceLabel, formatBandPrices, isStatutoryPremium, type RateLine } from './rateLines'

export type { RateLine }

/** The band percentages of a percentage-of-energy version, as numbers. */
export function percentageValues(version: TariffVersion): number[] {
    return (version.periods ?? [])
        .map((period) => finiteDecimal(period.percentage))
        .filter((value) => value != null)
}

/**
 * `"60 %"` when every band shares one percentage, else `"60–90 %"`. `null`
 * without any bands (§5.7): the series summary and its effective-price
 * tooltip use the same range, computed once here for both.
 */
export function percentageRangeLabel(values: number[]): string | null {
    if (!values.length) return null
    const min = Math.min(...values)
    const max = Math.max(...values)
    const range = min === max ? String(min) : `${min}–${max}`
    return `${range}${PERCENT_SUFFIX}`
}

/**
 * Shared tariff formatting and dynamic-source lookup for the list and drawer.
 * Also owns the dynamic-sources lookup both need — they share its query key,
 * so mounting both costs one request, not two.
 */
export function useTariffDisplay(settings: AppSettings, today: string) {
    const { t } = useTranslation()
    const monthNames = MONTH_KEYS.map((key) => t(`pages.tariffs.monthsShort.${key}` as Parameters<typeof t>[0]))
    const dayNames = WEEKDAY_KEYS.map((key) => t(`pages.tariffs.weekdaysShort.${key}` as Parameters<typeof t>[0]))

    const sourcesQuery = useTariffSources()
    const sourceById = new Map((sourcesQuery.data ?? []).map((source) => [source.id, source]))

    function validityBadge(version: Tariff) {
        const state = validityState(version, today)
        const validFrom = formatShortDate(version.valid_from, settings)
        const validTo = version.valid_to ? formatShortDate(version.valid_to, settings) : null
        const label = state === 'scheduled'
            ? t('pages.tariffs.validity.starts', { date: validFrom })
            : state === 'expired'
                ? t('pages.tariffs.validity.ended', { date: validTo })
                : validTo
                    ? t('pages.tariffs.validity.until', { date: validTo })
                    : t('pages.tariffs.validity.since', { date: validFrom })
        return {
            label,
            tooltip: `${validFrom} - ${validTo ?? t('pages.tariffs.openEnded')}`,
        }
    }

    /**
     * Check dynamic_source first. Dynamic tariffs use energy billing but fetch prices from a
     * series, so the ordinary energy branch would incorrectly report missing bands.
     */
    function priceSummary(series: TariffSeries, version: TariffVersion, { includeSourceLabel = true }: { includeSourceLabel?: boolean } = {}): string {
        if (version.dynamic_source) {
            const source = sourceById.get(version.dynamic_source)
            // Callers that already show the source section leave the label out.
            const sourceLabel = includeSourceLabel && source
                ? t('pages.tariffs.dynamicPricedFrom', { label: source.label })
                : t('pages.tariffs.dynamicPriced')
            return `${sourceLabel} · ${dynamicPriceLabel(version, t)}`
        }
        if (series.billing_mode === 'demand') return `${version.price_chf_per_kw} CHF/kW/M`
        if (series.billing_mode === 'fixed_share') {
            const [line] = rateLines(series, version)
            return line.price === '—' ? line.applies : `${line.applies} ≈ ${CHF_PREFIX + line.price} ${line.unit}`
        }
        if (series.billing_mode === 'energy') return formatBandPrices(version.periods, t)
        if (series.billing_mode === 'percentage_of_energy') {
            return percentageRangeLabel(percentageValues(version)) ?? t('pages.tariffs.noPeriods')
        }
        return formatChf(version.fixed_price_chf)
    }

    /** Display rows for tariff bands, dynamic averages, or fixed fees. */
    function rateLines(series: TariffSeries, version: TariffVersion): RateLine[] {
        return buildRateLines(series, version, t, dayNames, monthNames, (day) => formatShortDate(day, settings))
    }

    function pricingTooltipFor(series: TariffSeries, version: TariffVersion, source?: DynamicTariffSource) {
        if (version.dynamic_source) {
            if (source?.last_fetch_status === 'failed') {
                return t('pages.tariffs.dynamicFetchFailedTooltip', { error: formatDynamicFetchError(source, t) })
            }
            const premium = isStatutoryPremium(version)
            if (version.dynamic_price_summary?.status === 'partial') return t('pages.tariffs.dynamicAveragePartialTooltip')
            if (version.dynamic_price_summary?.status === 'complete') {
                return t(premium ? 'pages.tariffs.premiumAverageTooltip' : 'pages.tariffs.dynamicAverageTooltip')
            }
            return t(premium ? 'pages.tariffs.premiumUnavailableTooltip' : 'pages.tariffs.dynamicPriceUnavailableTooltip')
        }
        if (series.billing_mode === 'fixed_share') return t('pages.tariffs.form.shareHint')
        if (series.billing_mode !== 'percentage_of_energy') return undefined
        const values = percentageValues(version)
        if (!values.length) return undefined
        if (values.every(value => value === 0)) return t('pages.tariffs.zeroShare')
        const base = version.percentage_base_summary
        if (base?.dynamic_status === 'unavailable') return t('pages.tariffs.dynamicBaseUnavailableTooltip')
        if (base && base.price_chf_per_kwh == null) return t('pages.tariffs.gridPriceUnavailable')
        const basePrice = parseChf(base?.price_chf_per_kwh)
        if (base && basePrice !== null) {
            const min = Math.min(...values)
            const max = Math.max(...values)
            const explanation = min === max
                ? t('pages.tariffs.approxPriceTooltip', {
                    percentage: String(min), basePrice: formatChf(basePrice, { minDecimals: 3 }),
                    effectivePrice: formatChf(basePrice * min / 100, { minDecimals: 3 }),
                })
                : t('pages.tariffs.approxPriceTooltipRange', {
                    min: String(min), max: String(max), basePrice: formatChf(basePrice, { minDecimals: 3 }),
                    effectiveMin: formatChf(basePrice * min / 100, { minDecimals: 3 }),
                    effectiveMax: formatChfAmount(basePrice * max / 100, { minDecimals: 3 }),
                })
            if (base.dynamic_status === 'partial') return `${explanation} ${t('pages.tariffs.dynamicAveragePartialTooltip')}`
            if (base.dynamic_status === 'complete') return `${explanation} ${t('pages.tariffs.dynamicAverageTooltip')}`
            return explanation
        }
        return undefined
    }

    return { sourceById, validityBadge, priceSummary, rateLines, pricingTooltipFor }
}

/** Stable identity for a series, independent of any one version — used to key
 * UI state and the `?tariff=` URL parameter. */
export function seriesKeyOf(series: Pick<TariffSeries, 'zev' | 'name'>): string {
    return `${series.zev}:${series.name}`
}
