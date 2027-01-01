import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import {
    CartesianGrid,
    Legend,
    Line,
    LineChart,
    ReferenceArea,
    ResponsiveContainer,
    Tooltip,
    XAxis,
    YAxis,
} from 'recharts'
import { formatShortDate } from '../../lib/appSettings'
import { formatUtcIsoDate, todayBusinessIso } from '../../lib/dates'
import type { AppSettings, TariffSeries } from '../../types/api'
import { buildPriceHistory, type BandKey, type PriceUnit } from './priceHistory'
import { AXIS_COLOR, CHART_CONSUMPTION, CHART_GRID, CHART_GRIDLINE, CHART_LOCAL, CONS_COLORS, NEGATIVE_COLOR } from '../../lib/chartTokens'
import { CHART_AXIS_TICK, CHART_TOOLTIP_STYLE } from '../../lib/chartTheme'
import { finiteDecimal, formatChf, formatChfAmount, formatNumber, formatPercent, parseChf } from '../../lib/numbers'
import { bandWindow } from './bands'
import { DAY_MS, domainEnd } from './chartSteps'
import { formatWeekdays, WEEKDAY_KEYS } from './recurrence'
import { kwhPriceLabel, kwhPricePrecision } from './rateLines'

// Flat never shares a version with HT/NT in practice, so it reuses the
// consumption green.
const NAMED_BAND_COLOR: Partial<Record<BandKey, string>> = {
    flat: CHART_CONSUMPTION,
    high: CHART_LOCAL,
    low: CHART_GRID,
    amount: CHART_CONSUMPTION,
    effective: CHART_CONSUMPTION,
}

/** Unnamed bands cycle the consumer ramp, which is ordered for adjacency. */
function bandColor(band: BandKey, index: number): string {
    return NAMED_BAND_COLOR[band] ?? CONS_COLORS[index % CONS_COLORS.length]
}
const GAP_FILL = NEGATIVE_COLOR

type Props = {
    series: TariffSeries
    allSeries: TariffSeries[]
    settings: AppSettings
    /** Off when a disclosure's summary already names the chart. */
    titled?: boolean
}

function decimalsFor(unit: PriceUnit): number {
    return unit === 'chf_per_kwh' || unit === 'chf_per_kw_month' ? 5 : 2
}

export function TariffPriceHistoryChart({ series, allSeries, settings, titled = true }: Props) {
    const { t } = useTranslation()
    const today = todayBusinessIso()

    const history = useMemo(
        () => buildPriceHistory(series, allSeries, today),
        [series, allSeries, today],
    )

    // Recharts wants each band as a top-level key, while the builder keeps them
    // nested so the shape stays easy to assert in tests.
    const data = useMemo(
        () => history.points.map((point) => ({ t: point.t, unpriced: point.unpriced, ...point.values })),
        [history.points],
    )

    const formatDay = (value: number) => formatShortDate(formatUtcIsoDate(new Date(value)), settings)
    const notices = (['dynamic', 'missing'] as const).flatMap(reason => {
        const ranges = history.gaps.filter(gap => gap.reason === reason).map(({ from, to }) =>
            from === to ? formatDay(from) : `${formatDay(from)}–${formatDay(to)}`,
        )
        if (!ranges.length) return []
        return (
            <p key={reason} className="muted tariff-price-history-note">
                {t(reason === 'dynamic' ? 'pages.tariffs.priceHistory.dynamicBase' : 'pages.tariffs.priceHistory.missingBase', {
                    ranges: ranges.join(', '),
                })}
            </p>
        )
    })
    const heading = titled && <h4>{t('pages.tariffs.priceHistory.title')}</h4>
    const hasPrice = history.points.some(point => Object.values(point.values).some(value => value != null))
    if (!hasPrice || data.length < 2) {
        return notices.length ? <div className="tariff-price-history">{heading}{notices}</div> : null
    }

    const last = data[data.length - 1].t
    const end = domainEnd(last, history.gaps.some(gap => gap.to === last))
    const dayNames = WEEKDAY_KEYS.map(key => t(`pages.tariffs.weekdaysShort.${key}`))
    const bandLabel = (key: BandKey) => {
        const period = history.windows?.[key]
        const type = period?.period_type ?? key
        const name = history.bandLabels[key]
            ?? t(`pages.tariffs.priceHistory.bands.${type}` as Parameters<typeof t>[0], { defaultValue: type })
        if (!period) return name
        return [name, formatWeekdays(period.weekdays, dayNames), bandWindow(period)].filter(Boolean).join(' · ')
    }
    const decimals = decimalsFor(history.unit)
    const axisDecimals = decimals === 5 ? 3 : 2
    const formatAxis = history.unit === 'percent' ? formatNumber : formatChfAmount
    const usesKwh = history.unit === 'chf_per_kwh'
    const unitLabel = usesKwh
        ? t('pages.tariffs.chfPerKwh')
        : history.unit === 'chf_per_kw_month'
            ? 'CHF/kW/M'
            : history.unit === 'chf'
                ? 'CHF'
                : t('pages.tariffs.form.producerShare')

    return (
        <div className="tariff-price-history">
            <div className="tariff-price-history-header">
                {heading}
                <span className="muted">{unitLabel}</span>
            </div>

            {history.derived && (
                <p className="muted tariff-price-history-note">
                    {t('pages.tariffs.priceHistory.derivedNote')}
                </p>
            )}
            {notices}

            <ResponsiveContainer width="100%" height={220}>
                <LineChart data={data} margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRIDLINE} />
                    {history.gaps.map((gap) => (
                        <ReferenceArea
                            key={gap.from}
                            x1={gap.from}
                            x2={gap.to + DAY_MS}
                            ifOverflow="hidden"
                            fill={GAP_FILL}
                            fillOpacity={0.1}
                            stroke="none"
                        />
                    ))}
                    <XAxis
                        dataKey="t"
                        type="number"
                        scale="time"
                        domain={[data[0].t, end]}
                        allowDataOverflow
                        tickFormatter={(value: number) => value > last ? '' : formatDay(value)}
                        stroke={AXIS_COLOR}
                        tick={CHART_AXIS_TICK}
                        minTickGap={40}
                    />
                    <YAxis
                        stroke={AXIS_COLOR}
                        tick={CHART_AXIS_TICK}
                        tickFormatter={(value: number) => formatAxis(value, { minDecimals: axisDecimals, maxDecimals: axisDecimals })}
                        width={56}
                    />
                    <Tooltip
                        filterNull={!history.derived}
                        labelFormatter={value => formatDay(Number(value))}
                        formatter={(value, name, entry) => {
                            if (value == null && !entry.payload?.unpriced?.includes(entry.dataKey)) return null
                            const band = String(name)
                            if (value == null) return [t('pages.tariffs.priceHistory.noPrice'), band]

                            if (usesKwh) {
                                const precision = history.derived ? { minDecimals: decimals, maxDecimals: decimals } : kwhPricePrecision
                                return [kwhPriceLabel(parseChf(value), t, precision), band]
                            }
                            if (history.unit === 'chf') return [formatChf(parseChf(value)), band]
                            return [formatPercent(finiteDecimal(value), { minDecimals: decimals, maxDecimals: decimals }), band]
                        }}
                        contentStyle={{ ...CHART_TOOLTIP_STYLE, whiteSpace: 'normal', maxWidth: 'min(22rem, 60vw)', overflowWrap: 'anywhere' }}
                    />
                    {history.bands.length > 1 && (
                        <Legend wrapperStyle={{ fontSize: '0.72rem' }} />
                    )}
                    {history.bands.map((band, index) => (
                        <Line
                            key={band}
                            // Stepped, not interpolated: a price holds for its whole
                            // validity window and then jumps. A smooth line would
                            // claim it drifted between two Januaries.
                            type="stepAfter"
                            dataKey={band}
                            name={bandLabel(band)}
                            stroke={bandColor(band, index)}
                            strokeWidth={2}
                            dot={{ r: 3 }}
                            activeDot={{ r: 5 }}
                            connectNulls={false}
                            isAnimationActive={false}
                        />
                    ))}
                </LineChart>
            </ResponsiveContainer>
        </div>
    )
}
