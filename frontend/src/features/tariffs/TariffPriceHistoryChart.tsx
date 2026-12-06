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
import { formatChf, formatChfAmount, formatNumber } from '../../lib/numbers'
import { kwhPricePrecision } from './rateLines'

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
    return unit === 'chf' ? 2 : 5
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
        () => history.points.map((point) => ({ t: point.t, note: point.note, ...point.values })),
        [history.points],
    )

    if (data.length < 2) return null

    const decimals = decimalsFor(history.unit)
    const axisDecimals = decimals === 5 ? 3 : 2
    const formatAxis = history.unit === 'percent' ? formatNumber : formatChfAmount
    const usesKwh = history.unit === 'chf_per_kwh'
    const unitLabel = usesKwh
        ? t('pages.tariffs.chfPerKwh')
        : history.unit === 'chf'
            ? 'CHF'
            : '%'

    return (
        <div className="tariff-price-history">
            <div className="tariff-price-history-header">
                {titled && <h4>{t('pages.tariffs.priceHistory.title')}</h4>}
                <span className="muted">{unitLabel}</span>
            </div>

            {history.derived && (
                <p className="muted tariff-price-history-note">
                    {t('pages.tariffs.priceHistory.derivedNote')}
                </p>
            )}

            <ResponsiveContainer width="100%" height={220}>
                <LineChart data={data} margin={{ top: 8, right: 16, left: 4, bottom: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRIDLINE} />
                    {/* Shade uncovered stretches: nothing was billed there, and the
                        broken line alone does not say why. */}
                    {history.gaps.map((gap) => (
                        <ReferenceArea
                            key={gap.from}
                            x1={gap.from}
                            x2={gap.to}
                            fill={GAP_FILL}
                            fillOpacity={0.1}
                            stroke="none"
                        />
                    ))}
                    <XAxis
                        dataKey="t"
                        type="number"
                        scale="time"
                        domain={['dataMin', 'dataMax']}
                        tickFormatter={(value: number) =>
                            formatShortDate(formatUtcIsoDate(new Date(value)), settings)
                        }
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
                        labelFormatter={(value) =>
                            formatShortDate(formatUtcIsoDate(new Date(Number(value))), settings)
                        }
                        formatter={(value, name) => {
                            const band = history.bandLabels[name as BandKey]
                                ?? t(`pages.tariffs.priceHistory.bands.${name}` as Parameters<typeof t>[0], { defaultValue: String(name) })
                            if (value == null) return [t('pages.tariffs.priceHistory.noPrice'), band]

                            const amount = Number(value)
                            if (usesKwh) {
                                const precision = history.derived ? { minDecimals: decimals } : kwhPricePrecision
                                return [t('pages.tariffs.pricePerKwh', { price: formatChf(amount, precision) }), band]
                            }
                            if (history.unit === 'chf') return [formatChf(amount), band]
                            return [`${formatNumber(amount, { minDecimals: decimals, maxDecimals: decimals })} ${unitLabel}`, band]
                        }}
                        contentStyle={CHART_TOOLTIP_STYLE}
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
                            // An unnamed band is labelled by its window, which is
                            // the only thing that distinguishes it in a legend.
                            name={history.bandLabels[band]
                                ?? t(`pages.tariffs.priceHistory.bands.${band}` as Parameters<typeof t>[0], { defaultValue: band })}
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
