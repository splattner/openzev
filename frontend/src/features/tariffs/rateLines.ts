import { isDerivedLocalMode } from './localPricing'
import type { TariffPeriod, TariffSeries, TariffVersion } from '../../types/api'
import { bandName, bandWindow } from './bands'
import { bandsForDisplay, formatSeason, formatWeekdays, type BandSchedule } from './recurrence'
import { numberDuplicates, qualifyDuplicates } from '../../lib/distinctLabels'
import type { Translate } from '../../lib/translate'
import { finiteDecimal, formatChf, formatChfAmount, formatPercent } from '../../lib/numbers'

export type RateLine = { applies: string, price: string, unit: string, approximate?: boolean }

/** Minimal translate signature used by the pure formatter (subset of i18next). */
export type RateLineTranslate = Translate

export function tariffRateUnit(series: Pick<TariffSeries, 'billing_mode'>, version: Pick<TariffVersion, 'dynamic_source' | 'periods'>): 'kWh' | 'month' | 'year' | undefined {
    if (version.dynamic_source || isDerivedLocalMode(series.billing_mode)) return 'kWh'
    if (series.billing_mode === 'energy' || series.billing_mode === 'percentage_of_energy') {
        return version.periods.length ? 'kWh' : undefined
    }
    return series.billing_mode.endsWith('yearly_fee') ? 'year' : 'month'
}

// At least three decimals, so 0.18 lines up with 0.085; the API's five would
// read 0.29500.
export const kwhPricePrecision = { minDecimals: 3, maxDecimals: 5 }

/** A dynamic average, which the API sends at five decimals, at three — and never as `-0.000`. */
export function averagePrice(value: string): string {
    return formatChfAmount(Number(value), { minDecimals: 3 })
}

export function isStatutoryPremium(version: Pick<TariffVersion, 'dynamic_source' | 'feed_in_pricing_mode'>): boolean {
    return Boolean(version.dynamic_source) && version.feed_in_pricing_mode === 'statutory_premium'
}

/** A Zurich quarter as the API sends it (`2027-Q1`), as the UI names it (`Q1 2027`). */
export function formatQuarter(quarter: string, t: RateLineTranslate): string {
    const [year, number] = quarter.split('-Q')
    return t('pages.tariffs.quarter', { number, year })
}

/** The pane's one-line dynamic rate: its average, and its minimum as a floor or in the premium formula. */
export function dynamicPriceLabel(
    version: Pick<TariffVersion, 'dynamic_source' | 'feed_in_pricing_mode' | 'dynamic_price_summary' | 'minimum_price_chf_per_kwh'>,
    t: RateLineTranslate,
): string {
    const premium = isStatutoryPremium(version)
    const summary = version.dynamic_price_summary
    const price = summary?.average_chf_per_kwh ? formatChf(averagePrice(summary.average_chf_per_kwh)) : null
    const partial = summary?.status === 'partial'
    const average = price == null
        ? t('pages.tariffs.dynamicPriceUnavailable')
        : premium && summary?.quarter
            ? t(partial ? 'pages.tariffs.premiumAveragePartial' : 'pages.tariffs.premiumAverage', {
                quarter: formatQuarter(summary.quarter, t), price,
            })
            : t(partial ? 'pages.tariffs.dynamicAveragePartial' : 'pages.tariffs.dynamicAverage', { price })
    if (!version.minimum_price_chf_per_kwh) return average
    const minimum = formatChf(Number(version.minimum_price_chf_per_kwh), kwhPricePrecision)
    return `${average} · ${premium
        ? t('pages.tariffs.premiumFormula', { minimum })
        : t('pages.tariffs.dynamicMinimum', { price: minimum })}`
}

/** A stored price as `CHF 0.295/kWh`, or a dash when the band has none. */
export function kwhPriceLabel(price: string | null | undefined, t: RateLineTranslate): string {
    return price ? t('pages.tariffs.pricePerKwh', { price: formatChf(Number(price), kwhPricePrecision) }) : '—'
}

type PricedBand = BandSchedule & Pick<TariffPeriod, 'price_chf_per_kwh'>

export function bandPriceFigures(periods: readonly PricedBand[]): string[] {
    return bandsForDisplay(periods).map(({ price_chf_per_kwh: price }) => price ? formatChfAmount(Number(price), kwhPricePrecision) : '—')
}

export function formatBandPrices(periods: readonly PricedBand[], t: RateLineTranslate): string {
    if (!periods.length) return t('pages.tariffs.noPeriods')
    const prices = bandPriceFigures(periods)
    const firstPricedBand = prices.findIndex(price => price !== '—')
    if (firstPricedBand === -1) return prices.join(' / ')
    prices[firstPricedBand] = formatChf(prices[firstPricedBand])
    return t('pages.tariffs.pricePerKwh', { price: prices.join(' / ') })
}

/** When a band applies, as the tariff overview PDF names it:
 * `High (HT) Mon–Fri, 07:00–21:00`. A non-flat band without a window prices
 * every hour the others leave open, so it reads `Low (NT) all other hours`;
 * an unnamed time band is called "all other hours" outright. */
export function formatBandApplies(
    period: BandSchedule & Pick<TariffPeriod, 'label'>,
    t: RateLineTranslate,
    dayNames: string[],
    monthNames: string[],
): string {
    // Switching to flat can leave a window and weekdays in storage. Only the season applies.
    if (period.period_type === 'flat') {
        const season = formatSeason(period.months, monthNames)
        return season ? `${t('pages.tariffs.periodTypes.flat', { defaultValue: 'flat' })} ${season}` : t('pages.tariffs.rateCard.allHours')
    }
    const window = bandWindow(period)
    const catchAll = !window
    const allOtherHours = t('pages.tariffs.rateCard.allOtherHours')
    const unnamedCatchAll = catchAll && period.period_type === 'band' && !period.label
    const name = unnamedCatchAll
        ? allOtherHours
        : bandName(period, t(`pages.tariffs.periodTypes.${period.period_type}`, { defaultValue: period.period_type }))
    const when = [
        formatWeekdays(period.weekdays, dayNames),
        name === window ? null : window,
        formatSeason(period.months, monthNames),
        catchAll && !unnamedCatchAll && allOtherHours,
    ].filter(Boolean).join(', ')
    return `${name.trim()} ${when}`.trim()
}

/** When a band applies, as the pane and the band editor say it: hours,
 * weekdays, and the months if the band is restricted to some.
 * `07:00–21:00 · Mon–Fri`, `all other hours · every day`. Hours and days
 * use the same helpers as the list, so they read alike and never as raw
 * `07:00:00` / `0,1,2,3,4`. */
export function formatBandSchedule(
    period: BandSchedule,
    t: RateLineTranslate,
    dayNames: string[],
    monthNames: string[],
): string {
    const hours = period.period_type === 'flat'
        ? t('pages.tariffs.allDay')
        : bandWindow(period) ?? t('pages.tariffs.rateCard.allOtherHours')
    return [
        hours,
        formatWeekdays(period.period_type === 'flat' ? null : period.weekdays, dayNames) || t('pages.tariffs.allWeekdays'),
        formatSeason(period.months, monthNames),
    ].filter(Boolean).join(' · ')
}

/** Keep visible band names short. Qualify ambiguous actions by schedule, then rate, then position. */
export function bandDisplayRows<T extends PricedBand & Pick<TariffPeriod, 'label' | 'percentage'>>(
    periods: readonly T[], t: RateLineTranslate, dayNames: string[], monthNames: string[],
) {
    const rows = bandsForDisplay(periods)
    const names = rows.map(period => bandName(period, t(`pages.tariffs.periodTypes.${period.period_type}`, { defaultValue: period.period_type })))
    const scheduled = qualifyDuplicates(names, (_, index) => formatBandApplies(rows[index], t, dayNames, monthNames))
    const priced = qualifyDuplicates(scheduled, (name, index) => {
        const { percentage, price_chf_per_kwh } = rows[index]
        const share = finiteDecimal(percentage)
        const rate = share != null
            ? formatPercent(share, { maxDecimals: 2 })
            : kwhPriceLabel(price_chf_per_kwh, t)
        return `${name} · ${rate}`
    })
    const labels = numberDuplicates(priced)
    return rows.map((period, index) => ({ period, name: names[index], actionLabel: labels[index] }))
}

export function fixedShareText(
    t: RateLineTranslate, share: TariffVersion['producer_share_percent'], floor: boolean, addOns: boolean, cap: number,
): string {
    return derivedRateText(t, { share }, floor, addOns, cap)
}

export function derivedRateText(
    t: RateLineTranslate,
    rule: { share: TariffVersion['producer_share_percent'] | number } | { supply: true },
    floor: boolean, addOns: boolean, cap: number,
): string {
    return [
        'supply' in rule
            ? t('pages.tariffs.billingModes.supply_demand')
            : t(floor ? 'pages.tariffs.shareFloored' : 'pages.tariffs.share', { share: formatPercent(rule.share, { maxDecimals: 2 }) }),
        'supply' in rule && floor && t('pages.tariffs.form.localFloor'),
        'supply' in rule && !cap && t('supply.uncapped'),
        cap > 0 && t('pages.tariffs.shareCapped', { cap }),
        addOns && t('pages.tariffs.shareAddOns'),
    ].filter(Boolean).join(' · ')
}

/** Display rows for tariff bands, dynamic averages, or fixed fees. */
export function buildRateLines(
    series: TariffSeries,
    version: TariffVersion,
    t: RateLineTranslate,
    dayNames: string[],
    monthNames: string[],
    formatDate: (isoDate: string) => string,
): RateLine[] {
    const perKwh = t('pages.tariffs.rateCard.perKwh')
    if (series.billing_mode === 'supply_demand') {
        return [{
            applies: derivedRateText(t, { supply: true }, version.local_zero_floor, version.include_feed_in_add_ons, Number(version.grid_price_cap_percent)),
            price: '—', unit: perKwh,
        }]
    }
    if (series.billing_mode === 'fixed_share') {
        const summary = version.fixed_share_summary
        const price = summary?.price_chf_per_kwh
        const share = derivedRateText(
            t, { share: version.producer_share_percent }, version.local_zero_floor, version.include_feed_in_add_ons,
            Number(version.grid_price_cap_percent),
        )
        const day = price != null && summary
            ? t('pages.tariffs.shareMean', { date: formatDate(summary.reference_date) })
            : t('pages.tariffs.shareUnavailable')
        return [{
            applies: `${share} · ${day}`, approximate: price != null,
            price: price != null ? formatChfAmount(Number(price), kwhPricePrecision) : '—', unit: perKwh,
        }]
    }
    if (version.dynamic_source) {
        const summary = version.dynamic_price_summary
        if (!summary?.average_chf_per_kwh) return [{ applies: t('pages.tariffs.dynamicPriced'), price: '—', unit: perKwh }]
        if (isStatutoryPremium(version) && summary.quarter && summary.premium_chf_per_kwh != null) {
            return [{
                applies: t(summary.status === 'partial' ? 'pages.tariffs.rateCard.premiumPartial' : 'pages.tariffs.rateCard.premiumAverage', {
                    premium: formatChf(Number(summary.premium_chf_per_kwh), kwhPricePrecision),
                    quarter: formatQuarter(summary.quarter, t),
                    from: summary.reference_from ? formatDate(summary.reference_from) : '',
                    to: summary.reference_to ? formatDate(summary.reference_to) : '',
                }),
                price: averagePrice(summary.average_chf_per_kwh),
                unit: perKwh,
            }]
        }
        // The average covers a window ending today, not the version's validity.
        return [{
            applies: t(summary.status === 'partial' ? 'pages.tariffs.rateCard.dynamicPartial' : 'pages.tariffs.rateCard.dynamicAverage', {
                from: summary.reference_from ? formatDate(summary.reference_from) : '',
                to: summary.reference_to ? formatDate(summary.reference_to) : '',
            }),
            price: averagePrice(summary.average_chf_per_kwh),
            unit: perKwh,
        }]
    }
    if (series.billing_mode === 'energy' || series.billing_mode === 'percentage_of_energy') {
        if (!version.periods.length) return [{ applies: t('pages.tariffs.noPeriods'), price: '', unit: '' }]
        const base = version.percentage_base_summary?.price_chf_per_kwh
        return bandsForDisplay(version.periods).map((period) => {
            const applies = formatBandApplies(period, t, dayNames, monthNames)
            if (series.billing_mode === 'energy') {
                return {
                    applies,
                    price: period.price_chf_per_kwh ? formatChfAmount(Number(period.price_chf_per_kwh), kwhPricePrecision) : '—',
                    unit: perKwh,
                }
            }
            const percentage = finiteDecimal(period.percentage)
            if (percentage == null) return { applies: `${applies} · —`, price: '—', approximate: false, unit: perKwh }
            const share = base != null
                ? t('pages.tariffs.rateCard.percentOfBase', { percentage, base: formatChf(Number(base), { minDecimals: 3 }) })
                : t('pages.tariffs.rateCard.percentOf', { percentage })
            return {
                applies: [applies, share, version.percentage_base_summary?.dynamic_status === 'partial'
                    && t('pages.tariffs.rateCard.incompleteBaseAverage')].filter(Boolean).join(' · '),
                price: base != null ? formatChfAmount(Number(base) * percentage / 100, { minDecimals: 3 }) : '—',
                approximate: base != null,
                unit: perKwh,
            }
        })
    }
    const basis = series.billing_mode.startsWith('per_metering_point')
        ? 'perMeteringPoint'
        : series.billing_mode.startsWith('shared') ? 'shared' : 'perParticipant'
    return [{
        applies: t(`pages.tariffs.rateCard.${basis}`),
        price: formatChfAmount(Number(version.fixed_price_chf || 0)),
        unit: t(tariffRateUnit(series, version) === 'year' ? 'pages.tariffs.rateCard.perYear' : 'pages.tariffs.rateCard.perMonth'),
    }]
}

/** How the next version of a tariff differs from the one in force, as a row says it. */
export type NextChange =
    | { kind: 'prices', prices: string, unit: string }
    | { kind: 'schedule' }
    | { kind: 'version' }

const hasPrice = (line: RateLine) => Boolean(line.price) && line.price !== '—'

/**
 * Same bands (the same hours, in the same order) at new prices: the new
 * prices, to read against the current ones. Different bands: say that the
 * schedule changes rather than line up two lists that do not match. A next
 * version with no prices to show (a dynamic one, or no bands yet) is just a
 * date.
 */
export function nextChange(current: RateLine[], planned: RateLine[]): NextChange {
    const firstPricedBand = planned.findIndex(hasPrice)
    if (firstPricedBand === -1) return { kind: 'version' }
    const comparable = current.length === planned.length
        && current.every((line, index) => line.applies === planned[index].applies && line.unit === planned[index].unit)
    if (!comparable) return { kind: 'schedule' }
    const prices = planned.map((line, index) => {
        const price = line.price || '—'
        return `${line.approximate ? '≈ ' : ''}${index === firstPricedBand ? formatChf(price) : price}`
    })
    return { kind: 'prices', prices: prices.join(' / '), unit: planned[0].unit }
}

type RatePeriod = Pick<TariffPeriod, 'price_chf_per_kwh'> & Partial<Pick<TariffPeriod, 'percentage'>>
type TariffRateInput = Pick<TariffVersion, 'fixed_price_chf'>
    & Partial<Pick<TariffVersion, 'dynamic_source' | 'dynamic_price_summary' | 'percentage_base_summary' | 'fixed_share_summary'>>
    & { periods: readonly RatePeriod[] }

/** A multi-band row sorts by its lowest CHF rate; unknown prices stay last. */
export function lowestTariffRate(tariff: TariffRateInput): number | null {
    if (tariff.fixed_share_summary) {
        const value = tariff.fixed_share_summary.price_chf_per_kwh
        return value == null ? null : Number(value)
    }
    if (tariff.dynamic_source) {
        const average = tariff.dynamic_price_summary?.average_chf_per_kwh
        return average == null ? null : Number(average)
    }
    const base = tariff.percentage_base_summary?.price_chf_per_kwh
    const values = [tariff.fixed_price_chf, ...tariff.periods.map(period => period.percentage != null
        ? base != null ? Number(base) * Number(period.percentage) / 100 : null
        : period.price_chf_per_kwh)]
        .filter(value => value != null).map(Number).filter(Number.isFinite)
    return values.length ? Math.min(...values) : null
}
