import { createContext, useContext, useMemo, type ReactNode } from 'react'
import { useQuery, useQueryClient, type UseQueryResult } from '@tanstack/react-query'
import { fetchAppSettings } from './api/auth'
import { queryKeys } from './api/queryKeys'
import { useAuth } from './auth'
import { BUSINESS_TIME_ZONE, compareTimestamps, formatMonthName, zonedParts } from './dates'
import type { AppSettings, DateTimeFormat, LongDateFormat, ShortDateFormat } from '../types/api'

const DEFAULT_APP_SETTINGS: AppSettings = {
    date_format_short: 'dd.MM.yyyy',
    date_format_long: 'd MMMM yyyy',
    date_time_format: 'dd.MM.yyyy HH:mm',
    updated_at: '',
}

export const SHORT_DATE_FORMAT_OPTIONS: Array<{ value: ShortDateFormat; label: string }> = [
    { value: 'dd.MM.yyyy', label: 'DD.MM.YYYY' },
    { value: 'dd/MM/yyyy', label: 'DD/MM/YYYY' },
    { value: 'MM/dd/yyyy', label: 'MM/DD/YYYY' },
    { value: 'yyyy-MM-dd', label: 'YYYY-MM-DD' },
]

export const LONG_DATE_FORMAT_OPTIONS: Array<{ value: LongDateFormat; label: string }> = [
    { value: 'd MMMM yyyy', label: 'D MMMM YYYY' },
    { value: 'd. MMMM yyyy', label: 'D. MMMM YYYY' },
    { value: 'MMMM d, yyyy', label: 'MMMM D, YYYY' },
    { value: 'yyyy-MM-dd', label: 'YYYY-MM-DD' },
]

export const DATE_TIME_FORMAT_OPTIONS: Array<{ value: DateTimeFormat; label: string }> = [
    { value: 'dd.MM.yyyy HH:mm', label: 'DD.MM.YYYY HH:mm' },
    { value: 'dd/MM/yyyy HH:mm', label: 'DD/MM/YYYY HH:mm' },
    { value: 'MM/dd/yyyy HH:mm', label: 'MM/DD/YYYY HH:mm' },
    { value: 'yyyy-MM-dd HH:mm', label: 'YYYY-MM-DD HH:mm' },
]

interface AppSettingsContextValue {
    settings: AppSettings
    /** Defaults are safe for formatting, but must never seed an editable form. */
    hasSettings: boolean
    query: Pick<UseQueryResult<AppSettings>, 'data' | 'isFetching' | 'isFetched' | 'isPaused' | 'refetch'>
    isLoading: boolean
    isError: boolean
    applySettings: (data: AppSettings) => boolean
}

const AppSettingsContext = createContext<AppSettingsContextValue | undefined>(undefined)

function pad(value: number) {
    return String(value).padStart(2, '0')
}

interface ParsedDateValue {
    date: Date
    /** A bare `YYYY-MM-DD`: a civil date, not an instant. */
    dateOnly: boolean
}

function parseDateValue(value: string): ParsedDateValue | null {
    if (!value) return null

    const isoDateMatch = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value)
    if (isoDateMatch) {
        const [, year, month, day] = isoDateMatch
        return { date: new Date(Number(year), Number(month) - 1, Number(day)), dateOnly: true }
    }

    const parsed = new Date(value)
    return Number.isNaN(parsed.getTime()) ? null : { date: parsed, dateOnly: false }
}

/**
 * Calendar and clock fields for display. A civil date is shown as written; an
 * instant is shown in the business timezone, not the viewer's (ADR 0026).
 */
function formatDateParts({ date, dateOnly }: ParsedDateValue) {
    const fields = dateOnly
        ? { year: date.getFullYear(), month: date.getMonth() + 1, day: date.getDate(), hours: 0, minutes: 0 }
        : zonedParts(date)
    return {
        day: fields.day,
        dayPadded: pad(fields.day),
        hoursPadded: pad(fields.hours),
        minutesPadded: pad(fields.minutes),
        monthPadded: pad(fields.month),
        year: fields.year,
    }
}

function monthName({ date, dateOnly }: ParsedDateValue) {
    return formatMonthName(date, { timeZone: dateOnly ? undefined : BUSINESS_TIME_ZONE })
}

export function formatDateByPattern(value: string | null | undefined, pattern: ShortDateFormat | LongDateFormat): string {
    if (!value) return '—'

    const parsed = parseDateValue(value)
    if (!parsed) return value

    const parts = formatDateParts(parsed)

    switch (pattern) {
        case 'dd.MM.yyyy':
            return `${parts.dayPadded}.${parts.monthPadded}.${parts.year}`
        case 'dd/MM/yyyy':
            return `${parts.dayPadded}/${parts.monthPadded}/${parts.year}`
        case 'MM/dd/yyyy':
            return `${parts.monthPadded}/${parts.dayPadded}/${parts.year}`
        case 'yyyy-MM-dd':
            return `${parts.year}-${parts.monthPadded}-${parts.dayPadded}`
        case 'd MMMM yyyy':
            return `${parts.day} ${monthName(parsed)} ${parts.year}`
        case 'd. MMMM yyyy':
            return `${parts.day}. ${monthName(parsed)} ${parts.year}`
        case 'MMMM d, yyyy':
            return `${monthName(parsed)} ${parts.day}, ${parts.year}`
        default:
            return value
    }
}

export function formatShortDate(value: string | null | undefined, settings: AppSettings = DEFAULT_APP_SETTINGS): string {
    return formatDateByPattern(value, settings.date_format_short)
}

export function formatDateTime(value: string | null | undefined, settings: AppSettings = DEFAULT_APP_SETTINGS): string {
    if (!value) return '—'

    const parsed = parseDateValue(value)
    if (!parsed) return value

    const parts = formatDateParts(parsed)
    if (!value.includes('T') && !value.includes(' ')) {
        return formatDateByPattern(value, settings.date_time_format.split(' ')[0] as ShortDateFormat)
    }

    switch (settings.date_time_format) {
        case 'dd.MM.yyyy HH:mm':
            return `${parts.dayPadded}.${parts.monthPadded}.${parts.year} ${parts.hoursPadded}:${parts.minutesPadded}`
        case 'dd/MM/yyyy HH:mm':
            return `${parts.dayPadded}/${parts.monthPadded}/${parts.year} ${parts.hoursPadded}:${parts.minutesPadded}`
        case 'MM/dd/yyyy HH:mm':
            return `${parts.monthPadded}/${parts.dayPadded}/${parts.year} ${parts.hoursPadded}:${parts.minutesPadded}`
        case 'yyyy-MM-dd HH:mm':
            return `${parts.year}-${parts.monthPadded}-${parts.dayPadded} ${parts.hoursPadded}:${parts.minutesPadded}`
        default:
            return value
    }
}

export function toDayJsDateFormat(pattern: ShortDateFormat): string {
    switch (pattern) {
        case 'dd.MM.yyyy':
            return 'DD.MM.YYYY'
        case 'dd/MM/yyyy':
            return 'DD/MM/YYYY'
        case 'MM/dd/yyyy':
            return 'MM/DD/YYYY'
        case 'yyyy-MM-dd':
            return 'YYYY-MM-DD'
        default:
            return 'DD.MM.YYYY'
    }
}

export function AppSettingsProvider({ children }: { children: ReactNode }) {
    const { isAuthenticated, isCurrentSession, user } = useAuth()
    const enabled = isAuthenticated && !user?.must_change_password && !user?.privileged_mfa
    const queryClient = useQueryClient()
    const settingsQuery = useQuery({
        queryKey: queryKeys.auth.appSettings(),
        queryFn: fetchAppSettings,
        enabled,
    })

    const value = useMemo<AppSettingsContextValue>(
        () => ({
            settings: settingsQuery.data ?? DEFAULT_APP_SETTINGS,
            hasSettings: settingsQuery.data != null,
            query: {
                data: settingsQuery.data,
                isFetching: settingsQuery.isFetching,
                isFetched: settingsQuery.isFetched,
                isPaused: settingsQuery.isPaused,
                refetch: settingsQuery.refetch,
            },
            isLoading: enabled ? settingsQuery.isPending : false,
            isError: enabled ? settingsQuery.isError : false,
            // Every PATCH returns admin-only fields. Ignore late saves after a session change.
            applySettings(data) {
                if (!isCurrentSession()) return false
                const queryKey = queryKeys.auth.appSettings()
                queryClient.setQueryData<AppSettings>(queryKey, current =>
                    current && compareTimestamps(current.updated_at, data.updated_at) > 0 ? undefined : data,
                )
                // An overlapping GET could predate this save or include a newer one.
                // Restart only that read so the latest server state wins.
                void queryClient.refetchQueries({ queryKey, exact: true, fetchStatus: 'fetching' })
                return true
            },
        }),
        [enabled, isCurrentSession, queryClient, settingsQuery.data, settingsQuery.isPending, settingsQuery.isError,
            settingsQuery.isFetching, settingsQuery.isFetched, settingsQuery.isPaused, settingsQuery.refetch],
    )

    return <AppSettingsContext.Provider value={value}>{children}</AppSettingsContext.Provider>
}

/** The settings when a provider is mounted, else null: for components that format a date but may render outside one (the shell in unit tests). */
export function useOptionalAppSettings() {
    return useContext(AppSettingsContext)?.settings ?? null
}

export function useAppSettings() {
    const context = useContext(AppSettingsContext)
    if (!context) {
        throw new Error('useAppSettings must be used within AppSettingsProvider')
    }
    return context
}
