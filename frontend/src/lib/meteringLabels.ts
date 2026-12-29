import type { AppSettings, MeteringPoint } from '../types/api'
import { BUSINESS_TIME_ZONE, formatMonthName, zonedParts } from './dates'
import type { Translate } from './translate'

/**
 * Format each bucket's instant in the business timezone (ADR 0026). Day and month buckets start
 * at Swiss midnight, hour buckets on UTC hours. A viewer abroad should see the invoice date.
 */

function pad(value: number): string {
    return String(value).padStart(2, '0')
}

function bucketParts(date: Date) {
    const p = zonedParts(date)
    return {
        dayPadded: pad(p.day),
        monthPadded: pad(p.month),
        monthShort: formatMonthName(date, { month: 'short', timeZone: BUSINESS_TIME_ZONE }),
        year: p.year,
        hoursPadded: pad(p.hours),
        minutesPadded: pad(p.minutes),
    }
}

function formatBucketShortDate(bucket: string, settings: AppSettings): string {
    const date = new Date(bucket)
    if (isNaN(date.getTime())) return bucket
    const p = bucketParts(date)
    switch (settings.date_format_short) {
        case 'dd.MM.yyyy':
            return `${p.dayPadded}.${p.monthPadded}.${p.year}`
        case 'dd/MM/yyyy':
            return `${p.dayPadded}/${p.monthPadded}/${p.year}`
        case 'MM/dd/yyyy':
            return `${p.monthPadded}/${p.dayPadded}/${p.year}`
        case 'yyyy-MM-dd':
            return `${p.year}-${p.monthPadded}-${p.dayPadded}`
        default:
            return bucket
    }
}

function formatBucketDateTime(bucket: string, settings: AppSettings): string {
    const date = new Date(bucket)
    if (isNaN(date.getTime())) return bucket
    const p = bucketParts(date)
    switch (settings.date_time_format) {
        case 'dd.MM.yyyy HH:mm':
            return `${p.dayPadded}.${p.monthPadded}.${p.year} ${p.hoursPadded}:${p.minutesPadded}`
        case 'dd/MM/yyyy HH:mm':
            return `${p.dayPadded}/${p.monthPadded}/${p.year} ${p.hoursPadded}:${p.minutesPadded}`
        case 'MM/dd/yyyy HH:mm':
            return `${p.monthPadded}/${p.dayPadded}/${p.year} ${p.hoursPadded}:${p.minutesPadded}`
        case 'yyyy-MM-dd HH:mm':
            return `${p.year}-${p.monthPadded}-${p.dayPadded} ${p.hoursPadded}:${p.minutesPadded}`
        default:
            return bucket
    }
}

function formatBucketMonthYear(bucket: string): string {
    const date = new Date(bucket)
    if (isNaN(date.getTime())) return bucket
    const p = bucketParts(date)
    return `${p.monthShort} ${p.year}`
}

/**
 * Format a metering bucket value (day / hour / month) for chart axes and
 * tooltips. Falls back to the raw bucket string if the value cannot be parsed.
 */
export function formatMeteringBucketLabel(
    bucket: string,
    resolution: 'day' | 'hour' | 'month',
    settings: AppSettings,
): string {
    try {
        if (resolution === 'hour') {
            return formatBucketDateTime(bucket, settings)
        }
        if (resolution === 'month') {
            return formatBucketMonthYear(bucket)
        }
        return formatBucketShortDate(bucket, settings)
    } catch {
        return bucket
    }
}

const offsetFormatter = new Intl.DateTimeFormat('en', {
    timeZone: BUSINESS_TIME_ZONE,
    timeZoneName: 'longOffset',
})

export function formatMeteringOffset(date: Date): string {
    return offsetFormatter.formatToParts(date).find((part) => part.type === 'timeZoneName')?.value ?? ''
}

/** Include the Swiss UTC offset so the repeated autumn hour stays distinct. */
export function formatMeteringTimestamp(value: string, settings: AppSettings): string {
    const date = new Date(value)
    if (isNaN(date.getTime())) return value
    return `${formatBucketDateTime(value, settings)} ${formatMeteringOffset(date)}`
}

/** Keep axes compact and disambiguate the repeated autumn hour in details. */
export function formatMeteringBucketDetail(bucket: string, resolution: 'day' | 'hour' | 'month', settings: AppSettings): string {
    return resolution === 'hour' ? formatMeteringTimestamp(bucket, settings) : formatMeteringBucketLabel(bucket, resolution, settings)
}

/** Translate stored quality codes; preserve unknown codes. */
export function conditionLabel(
    condition: string,
    translate: Translate,
): string {
    if (!condition) return translate('pages.meteringData.rawTable.conditionValid')
    if (condition === '56') return `${translate('pages.meteringData.rawTable.conditionEstimated')} (56)`
    if (condition === '21') return `${translate('pages.meteringData.rawTable.conditionTemporary')} (21)`
    return translate('pages.meteringData.rawTable.conditionOther', { code: condition })
}

/**
 * The community sums eligible OUT as production. A bidirectional meter can
 * measure only surplus. Either can supply neighbours before any grid export.
 */
export function outReadingLabelKey(
    meterType: MeteringPoint['meter_type'] | 'zev' | undefined,
    whenProduction: string,
    otherwise: string,
): string {
    return meterType === 'production' || meterType === 'zev' ? whenProduction : otherwise
}

/** Include type, active state and community to distinguish similar meter IDs (#643). */
export function meteringPointOptionLabel(
    mp: Pick<MeteringPoint, 'meter_id' | 'meter_type' | 'is_active'>,
    zevName: string | undefined,
    translate: (key: string) => string,
): string {
    const parts = [mp.meter_id, translate(`pages.meteringPoints.meterTypes.${mp.meter_type}`)]
    if (!mp.is_active) {
        parts.push(translate('pages.meteringPoints.inactive'))
    }
    if (zevName) {
        parts.push(zevName)
    }
    return parts.join(' · ')
}

export function meteringGapDays(t: Translate, missing = 0, partial = 0): string {
    return [
        missing > 0 && t('meteringDataQuality.missingDays', { count: missing }),
        partial > 0 && t('meteringDataQuality.partialDays', { count: partial }),
    ].filter(Boolean).join(', ')
}
