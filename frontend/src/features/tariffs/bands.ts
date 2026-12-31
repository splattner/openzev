import type { TariffPeriodType } from '../../types/api'

/**
 * Use the translated type for flat, high and low. For custom bands prefer the label, then the
 * time window, then the type. Keep the contract PDF in sync via TariffPeriod.display_name.
 */
type BandLike = {
    period_type: TariffPeriodType
    label?: string | null
    time_from?: string | null
    time_to?: string | null
}

/** `07:00` from either `07:00` or `07:00:00`. */
function hhmm(value: string): string {
    return value.slice(0, 5)
}

export function bandWindow(period: BandLike): string | null {
    return period.period_type !== 'flat' && period.time_from && period.time_to
        ? `${hhmm(period.time_from)}–${hhmm(period.time_to)}`
        : null
}

/** `translatedType` is the fallback: the period type's own translated name. */
export function bandName(period: BandLike, translatedType: string): string {
    if (period.period_type !== 'band') return translatedType
    return period.label || bandWindow(period) || translatedType
}
