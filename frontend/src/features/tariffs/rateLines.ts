import type { TariffPeriod, TariffSeries, TariffVersion } from '../../types/api'
import { bandName, bandWindow } from './bands'
import { bandsForDisplay, formatSeason, formatWeekdays, type BandSchedule } from './recurrence'
import { numberDuplicates, qualifyDuplicates } from '../../lib/distinctLabels'
import type { Translate } from '../../lib/translate'
import { CHF_PREFIX, finiteDecimal, formatChf, formatChfAmount, formatPercent, parseChf } from '../../lib/numbers'

export type RateLine = { applies: string, price: string, unit: string, approximate?: boolean }

/** Minimal translate signature used by the pure formatter (subset of i18next). */
export type RateLineTranslate = Translate

export function tariffRateUnit(series: Pick<TariffSeries, 'billing_mode'>, version: Pick<TariffVersion, 'dynamic_source' | 'periods'>): 'kWh' | 'month' | 'year' | undefined {
    if (series.billing_mode === 'demand') return undefined
    if (version.dynamic_source || series.billing_mode === 'fixed_share') return 'kWh'
    if (series.billing_mode === 'energy' || series.billing_mode === 'percentage_of_energy') {
        return version.periods.length ? 'kWh' : undefined
    }
    return series.billing_mode.endsWith('yearly_fee') ? 'year' : 'month'
}

// At least three decimals, so 0.18 lines up with 0.085; the API's five would
// read 0.29500.
export const kwhPricePrecision = { minDecimals: 3, maxDecimals: 5 }

export function isZeroShare(percentage: TariffPeriod['percentage']): boolean {
    return !!percentage?.trim() && Number(percentage) === 0
}

export function percentagePrice(percentage: TariffPeriod['percentage'], base: number | string | null | undefined): number | null {
    if (!percentage?.trim()) return null
    if (isZeroShare(percentage)) return 0
    if (base == null || (typeof base === 'string' && !base.trim())) return null
    const price = Number(base) * Number(percentage) / 100
    return Number.isFinite(price) ? price : null
}

/** A dynamic average, which the API sends at five decimals, at three — and never as `-0.000`. */
export function averagePrice(value: string | null | undefined): string {
    return formatChfAmount(value, { minDecimals: 3 })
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
    const price = formatChf(summary?.average_chf_per_kwh, { minDecimals: 3 })
    const partial = summary?.status === 'partial'
    const average = price === '—'
        ? t('pages.tariffs.dynamicPriceUnavailable')
        : premium && summary?.quarter
            ? t(partial ? 'pages.tariffs.premiumAveragePartial' : 'pages.tariffs.premiumAverage', {
                quarter: formatQuarter(summary.quarter, t), price,
            })
            : t(partial ? 'pages.tariffs.dynamicAveragePartial' : 'pages.tariffs.dynamicAverage', { price })
    const minimum = formatChf(version.minimum_price_chf_per_kwh, kwhPricePrecision)
    if (minimum === '—') return average
    return `${average} · ${premium
        ? t('pages.tariffs.premiumFormula', { minimum })
        : t('pages.tariffs.dynamicMinimum', { price: minimum })}`
}

/** A stored price as `CHF 0.295/kWh`, or a dash when the band has none. */
export function kwhPriceLabel(price: string | number | null | undefined, t: RateLineTranslate, precision = kwhPricePrecision): string {
    const figure = formatChf(price, precision)
    return figure === '—' ? figure : t('pages.tariffs.pricePerKwh', { price: figure })
}

type PricedBand = BandSchedule & Pick<TariffPeriod, 'price_chf_per_kwh'>

export function bandPriceFigures(periods: readonly PricedBand[]): string[] {
    return bandsForDisplay(periods).map(period => formatChfAmount(period.price_chf_per_kwh, kwhPricePrecision))
}

export function formatBandPrices(periods: readonly PricedBand[], t: RateLineTranslate): string {
    if (!periods.length) return t('pages.tariffs.noPeriods')
    const prices = bandPriceFigures(periods)
    const firstPricedBand = prices.findIndex(price => price !== '—')
    if (firstPricedBand === -1) return prices.join(' / ')
    prices[firstPricedBand] = CHF_PREFIX + prices[firstPricedBand]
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
    return [
        t(floor ? 'pages.tariffs.shareFloored' : 'pages.tariffs.share', { share: formatPercent(share, { maxDecimals: 2 }) }),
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
    if (series.billing_mode === 'demand') {
        return [{
            applies: t('pages.tariffs.billingModes.demand'),
            price: formatChfAmount(Number(version.price_chf_per_kw), { maxDecimals: 5 }),
            unit: '/kW/M',
        }]
    }
    if (series.billing_mode === 'fixed_share') {
        const summary = version.fixed_share_summary
        const price = parseChf(summary?.price_chf_per_kwh)
        const share = fixedShareText(
            t, version.producer_share_percent,
            version.local_zero_floor, version.include_feed_in_add_ons,
            Number(version.grid_price_cap_percent),
        )
        const day = price != null && summary
            ? t('pages.tariffs.shareMean', { date: formatDate(summary.reference_date) })
            : t('pages.tariffs.shareUnavailable')
        return [{
            applies: `${share} · ${day}`, approximate: price != null,
            price: formatChfAmount(price, kwhPricePrecision), unit: perKwh,
        }]
    }
    if (version.dynamic_source) {
        const summary = version.dynamic_price_summary
        const price = averagePrice(summary?.average_chf_per_kwh)
        if (!summary || price === '—') return [{ applies: t('pages.tariffs.dynamicPriced'), price, unit: perKwh }]
        if (isStatutoryPremium(version) && summary.quarter && parseChf(summary.premium_chf_per_kwh) !== null) {
            return [{
                applies: t(summary.status === 'partial' ? 'pages.tariffs.rateCard.premiumPartial' : 'pages.tariffs.rateCard.premiumAverage', {
                    premium: formatChf(summary.premium_chf_per_kwh, kwhPricePrecision),
                    quarter: formatQuarter(summary.quarter, t),
                    from: summary.reference_from ? formatDate(summary.reference_from) : '',
                    to: summary.reference_to ? formatDate(summary.reference_to) : '',
                }),
                price,
                unit: perKwh,
            }]
        }
        // The average covers a window ending today, not the version's validity.
        return [{
            applies: t(summary.status === 'partial' ? 'pages.tariffs.rateCard.dynamicPartial' : 'pages.tariffs.rateCard.dynamicAverage', {
                from: summary.reference_from ? formatDate(summary.reference_from) : '',
                to: summary.reference_to ? formatDate(summary.reference_to) : '',
            }),
            price,
            unit: perKwh,
        }]
    }
    if (series.billing_mode === 'energy' || series.billing_mode === 'percentage_of_energy') {
        if (!version.periods.length) return [{ applies: t('pages.tariffs.noPeriods'), price: '', unit: '' }]
        const base = parseChf(version.percentage_base_summary?.price_chf_per_kwh)
        return bandsForDisplay(version.periods).map((period) => {
            const applies = formatBandApplies(period, t, dayNames, monthNames)
            if (series.billing_mode === 'energy') {
                return {
                    applies,
                    price: formatChfAmount(period.price_chf_per_kwh, kwhPricePrecision),
                    unit: perKwh,
                }
            }
            const percentage = finiteDecimal(period.percentage)
            if (percentage == null) return { applies: `${applies} · —`, price: '—', approximate: false, unit: perKwh }
            if (isZeroShare(period.percentage)) {
                return {
                    applies: `${applies} · ${t('pages.tariffs.zeroShare')}`,
                    price: formatChfAmount(0, kwhPricePrecision), unit: perKwh,
                }
            }
            const price = percentagePrice(period.percentage, base)
            const share = base != null
                ? t('pages.tariffs.rateCard.percentOfBase', { percentage, base: formatChf(base, { minDecimals: 3 }) })
                : t('pages.tariffs.rateCard.percentOf', { percentage })
            return {
                applies: [applies, share, version.percentage_base_summary?.dynamic_status === 'partial'
                    && t('pages.tariffs.rateCard.incompleteBaseAverage')].filter(Boolean).join(' · '),
                price: price != null ? formatChfAmount(price, { minDecimals: 3 }) : '—',
                approximate: price != null,
                unit: perKwh,
            }
        })
    }
    const basis = series.billing_mode.startsWith('per_metering_point')
        ? 'perMeteringPoint'
        : series.billing_mode.startsWith('shared') ? 'shared' : 'perParticipant'
    return [{
        applies: t(`pages.tariffs.rateCard.${basis}`),
        price: formatChfAmount(version.fixed_price_chf),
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
        return `${line.approximate && hasPrice(line) ? '≈ ' : ''}${index === firstPricedBand ? CHF_PREFIX : ''}${price}`
    })
    return { kind: 'prices', prices: prices.join(' / '), unit: planned[0].unit }
}

type RatePeriod = Pick<TariffPeriod, 'price_chf_per_kwh'> & Partial<Pick<TariffPeriod, 'percentage'>>
type TariffRateInput = Pick<TariffVersion, 'fixed_price_chf'>
    & Partial<Pick<TariffVersion, 'price_chf_per_kw' | 'dynamic_source' | 'dynamic_price_summary' | 'percentage_base_summary' | 'fixed_share_summary'>>
    & { periods: readonly RatePeriod[] }

/** A multi-band row sorts by its lowest CHF rate; unknown prices stay last. */
export function lowestTariffRate(tariff: TariffRateInput): number | null {
    if (tariff.fixed_share_summary) return parseChf(tariff.fixed_share_summary.price_chf_per_kwh)
    if (tariff.dynamic_source) return parseChf(tariff.dynamic_price_summary?.average_chf_per_kwh)
    const base = tariff.percentage_base_summary?.price_chf_per_kwh
    const rates = tariff.periods.map(period => {
        if (period.percentage == null) return parseChf(period.price_chf_per_kwh)
        return percentagePrice(period.percentage, base)
    })
    const values = [parseChf(tariff.price_chf_per_kw), parseChf(tariff.fixed_price_chf), ...rates]
        .filter(value => value !== null)
    return values.length ? Math.min(...values) : null
}
