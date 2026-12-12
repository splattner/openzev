import { memo, useEffect, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CivilDateInput } from '../../components/CivilDateInput'
import { DataTable, type ColumnDef } from '../../components/DataTable'
import { Disclosure } from '../../components/Disclosure'
import { FormModal } from '../../components/FormModal'
import { StatCard } from '../../components/StatCard'
import { fetchDynamicPriceHistory } from '../../lib/api/tariffs'
import { formatDateTime, formatShortDate, useAppSettings } from '../../lib/appSettings'
import { AXIS_COLOR, CHART_CONSUMPTION, CHART_GRIDLINE, NEGATIVE_COLOR } from '../../lib/chartTokens'
import { CHART_TOOLTIP_STYLE } from '../../lib/chartTheme'
import { businessDayStartMs, daysInPeriod, formatBusinessIsoDate, todayBusinessIso } from '../../lib/dates'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatTariffError } from './errors'
import type { AppSettings, DynamicPriceHistory, DynamicPricePoint, DynamicTariffSource, Tariff } from '../../types/api'
import { dynamicChartData, elapsedPriceGaps, missingPriceDates, missingRangeLabel, windowBounds } from './dynamicPriceGaps'
import { Notice } from '../../components/Notice'
import { formatChf, formatChfAmount } from '../../lib/numbers'
import { kwhPricePrecision } from './rateLines'

/** Interval rows per page in the compact (pane) table: it is for checking a value, the chart is the overview. */
const COMPACT_PAGE_SIZE = 12

/**
 * One interval as "from – to". The end drops its date when it falls on the
 * start's day, so a quarter-hour reads `01.10.2026 00:00 – 00:15`.
 */
export function intervalLabel(validFrom: string, validTo: string, settings: AppSettings): string {
  const from = formatDateTime(validFrom, settings)
  const to = formatDateTime(validTo, settings)
  // Every date-time pattern is "<date> <HH:mm>", the date without spaces.
  const [fromDate] = from.split(' ')
  const [toDate, toTime] = to.split(' ')
  return toTime !== undefined && fromDate === toDate ? `${from} – ${toTime}` : `${from} – ${to}`
}

/** What the history view needs from the tariff it was opened for, if any. */
export type TariffValidityContext = Pick<Tariff, 'valid_from' | 'valid_to' | 'minimum_price_chf_per_kwh' | 'feed_in_pricing_mode'>

function shiftIsoDate(isoDate: string, days: number): string {
  const value = new Date(`${isoDate}T12:00:00Z`)
  value.setUTCDate(value.getUTCDate() + days)
  return value.toISOString().slice(0, 10)
}

/** Up to six Swiss-midnight tick candidates. */
export function compactHistoryTicks(dateFrom: string, dateTo: string): number[] | undefined {
  const days = daysInPeriod(dateFrom, dateTo)
  if (days < 1) return undefined

  const step = Math.ceil(days / 6)
  return Array.from({ length: Math.ceil(days / step) }, (_, index) => (
    businessDayStartMs(shiftIsoDate(dateFrom, index * step))
  ))
}

/**
 * The last civil date a tariff's own prices should be shown for.
 *
 * An open-ended tariff (`valid_to` null) is bounded at "today", since nothing
 * is published beyond it yet — except for a not-yet-started tariff, where
 * "today" would sit *before* `valid_from` and invert the range; there, the
 * bound is `valid_from` itself, an intentionally empty one-day window.
 */
function validityUpperBound(tariff: TariffValidityContext, today: string): string {
  const openEndedBound = tariff.valid_from > today ? tariff.valid_from : today
  return tariff.valid_to && tariff.valid_to < openEndedBound ? tariff.valid_to : openEndedBound
}

/**
 * Clip a range to a tariff's own validity window.
 *
 * A dynamic source is shared globally (ADR 0018) — its stored series can run
 * years before a given tariff ever linked to it, and past any date the
 * tariff was closed on. Opened from the tariff page, "price history" means
 * this tariff's prices, so neither end belongs in view: showing them reads
 * as the tariff having billed at a price it never charged anyone at.
 */
function clampToValidity(
  range: { dateFrom: string, dateTo: string },
  tariff: TariffValidityContext,
  today: string,
): { dateFrom: string, dateTo: string } {
  const upperBound = validityUpperBound(tariff, today)
  const dateFrom = range.dateFrom < tariff.valid_from ? tariff.valid_from : range.dateFrom
  const dateTo = range.dateTo > upperBound ? upperBound : range.dateTo
  if (dateFrom <= dateTo) return { dateFrom, dateTo }
  // The default can miss the validity entirely: a closed tariff, or one that
  // starts after a BFE source's last published day. Keep the default's length,
  // ending on the tariff's last day: its whole validity can exceed the history cap.
  const start = shiftIsoDate(upperBound, 1 - daysInPeriod(range.dateFrom, range.dateTo))
  return { dateFrom: start < tariff.valid_from ? tariff.valid_from : start, dateTo: upperBound }
}

/**
 * The date range a freshly opened history view should start on.
 *
 * A quarter-hourly VSE source defaults to the last week, which is a
 * reasonable recent slice. Opened for a tariff it defaults to the last 30
 * days instead (within the 31-day request cap): a week is too short to
 * surface a hole that opened earlier in the month. A BFE reference-price source publishes one point
 * per quarter (or month), so the same default almost always lands on an
 * unpublished period and looks like nothing was ever fetched — default to
 * the source's own covered range instead. BFE market prices are published
 * quarterly too, so their window ends on the last covered day, not today.
 * Opened for a tariff, the range is then clipped to its validity.
 */
export function defaultHistoryDateRange(
  source: DynamicTariffSource,
  today: string,
  tariff?: TariffValidityContext | null,
): { dateFrom: string, dateTo: string } {
  // A BFE source's covers_to is an exclusive Zurich midnight, in any viewer's timezone.
  const lastCovered = source.covers_to ? shiftIsoDate(formatBusinessIsoDate(new Date(source.covers_to)), -1) : null
  const end = source.api_version === 'bfe_market_price' && lastCovered && lastCovered < today ? lastCovered : today
  const base = source.api_version === 'bfe_rmp' && source.covers_from && lastCovered
    ? { dateFrom: formatBusinessIsoDate(new Date(source.covers_from)), dateTo: lastCovered }
    : { dateFrom: shiftIsoDate(end, tariff ? -29 : -6), dateTo: end }
  return tariff ? clampToValidity(base, tariff, today) : base
}

/**
 * Floor each point at the tariff's minimum, the same way
 * `TariffResolver.price_at` bills it (`backend/invoices/engine.py`) — a
 * fetched price below the floor is displayed at the floor, not at what the
 * series actually published.
 */
export function applyMinimumPrice(
  points: DynamicPricePoint[],
  minimumPriceChfPerKwh: string | null | undefined,
): DynamicPricePoint[] {
  if (!minimumPriceChfPerKwh) return points
  const floor = Number(minimumPriceChfPerKwh)
  return points.map((point) => (
    Number(point.price_chf_per_kwh) < floor
      ? { ...point, price_chf_per_kwh: minimumPriceChfPerKwh }
      : point
  ))
}

/**
 * Recompute the price-derived stats from (already floored) points.
 *
 * `gap_count` is about coverage, not price, so it is passed through from the
 * server response rather than recomputed.
 */
export function statsFromPoints(points: DynamicPricePoint[], gapCount: number): DynamicPriceHistory['stats'] {
  const prices = points.map((point) => Number(point.price_chf_per_kwh))
  if (prices.length === 0) {
    return {
      point_count: 0, minimum_chf_per_kwh: null, maximum_chf_per_kwh: null,
      average_chf_per_kwh: null, negative_count: 0, gap_count: gapCount,
    }
  }
  const sum = prices.reduce((total, price) => total + price, 0)
  return {
    point_count: prices.length,
    minimum_chf_per_kwh: Math.min(...prices).toFixed(5),
    maximum_chf_per_kwh: Math.max(...prices).toFixed(5),
    average_chf_per_kwh: (sum / prices.length).toFixed(5),
    negative_count: prices.filter((price) => price < 0).length,
    gap_count: gapCount,
  }
}

type PanelProps = {
  source: DynamicTariffSource
  /** The tariff this history was opened for, if any — see `TariffValidityContext`. */
  tariff?: TariffValidityContext | null
  /**
   * Inline in the tariff pane: the chart is the content, and the statistics and
   * the long interval table wait behind a disclosure. The pane's source summary
   * already says which dates are missing, so the gap list is not repeated.
   */
  compact?: boolean
}

export const DynamicPriceHistoryPanel = memo(function DynamicPriceHistoryPanel({ source, tariff, compact = false }: PanelProps) {
  const { t } = useTranslation()
  const { settings } = useAppSettings()
  const today = todayBusinessIso()
  const [dateFrom, setDateFrom] = useState(() => defaultHistoryDateRange(source, today, tariff).dateFrom)
  const [dateTo, setDateTo] = useState(() => defaultHistoryDateRange(source, today, tariff).dateTo)

  useEffect(() => {
    const range = defaultHistoryDateRange(source, today, tariff)
    setDateFrom(range.dateFrom)
    setDateTo(range.dateTo)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [source.id, tariff?.valid_from, tariff?.valid_to])

  const historyQuery = useQuery({
    queryKey: queryKeys.tariffs.dynamicPrices(source.id, dateFrom, dateTo),
    queryFn: () => fetchDynamicPriceHistory(source.id, dateFrom, dateTo),
    enabled: Boolean(dateFrom && dateTo),
  })

  // A statutory minimum is no floor: premium tariffs show the market prices as
  // published, and the note below says how billing adds the premium.
  const premium = tariff?.feed_in_pricing_mode === 'statutory_premium'
  const floor = premium ? null : tariff?.minimum_price_chf_per_kwh
  const points = useMemo(
    () => applyMinimumPrice(historyQuery.data?.points ?? [], floor),
    [historyQuery.data, floor],
  )

  // Only elapsed holes are shaded: a stretch that is not published yet is not
  // a defect, and shading it would read like one.
  const gaps = useMemo(
    () => elapsedPriceGaps(historyQuery.data?.gaps ?? [], historyQuery.dataUpdatedAt),
    [historyQuery.data, historyQuery.dataUpdatedAt],
  )
  const { start: rangeStart, end: rangeEnd } = windowBounds(dateFrom, dateTo)
  const axisTicks = useMemo(() => compact ? compactHistoryTicks(dateFrom, dateTo) : undefined, [compact, dateFrom, dateTo])
  const chartData = useMemo(
    () => dynamicChartData(points, gaps, rangeStart, rangeEnd),
    [points, gaps, rangeStart, rangeEnd],
  )

  const columns = useMemo<ColumnDef<DynamicPricePoint, unknown>[]>(() => [
    {
      // Sorts by its start; the end is part of the same cell.
      id: 'validity',
      accessorKey: 'valid_from',
      header: t('pages.dynamicSources.history.validity'),
      cell: ({ row }) => intervalLabel(row.original.valid_from, row.original.valid_to, settings),
    },
    {
      id: 'price_chf_per_kwh',
      accessorFn: point => Number(point.price_chf_per_kwh),
      header: t('pages.dynamicSources.history.price'),
      cell: ({ row }) => formatChfAmount(Number(row.original.price_chf_per_kwh), { minDecimals: 5 }),
      meta: { numeric: true },
    },
  ], [settings, t])

  const hasFloor = Boolean(floor)
  const stats = hasFloor && historyQuery.data
    ? statsFromPoints(points, historyQuery.data.stats.gap_count)
    : historyQuery.data?.stats
  const validityMin = tariff?.valid_from
  const validityMax = tariff ? validityUpperBound(tariff, today) : undefined

  const statCards = stats && (
    <div className="kpi-row kpi-row--fit">
      <StatCard label={t('pages.dynamicSources.history.points')} value={stats.point_count} flat />
      <StatCard
        label={t('pages.dynamicSources.history.average')}
        value={stats.average_chf_per_kwh == null ? '—' : formatChfAmount(Number(stats.average_chf_per_kwh), { minDecimals: 5 })}
        flat
      />
      <StatCard label={t('pages.dynamicSources.history.negative')} value={stats.negative_count} flat />
      <StatCard
        label={t('pages.dynamicSources.history.gaps')}
        value={stats.gap_count}
        tone={stats.gap_count > 0 ? 'warning' : 'success'}
        flat
      />
    </div>
  )
  // Without loaded prices (a failed load, or no range yet) an empty table would claim there are none.
  const records = (historyQuery.data || historyQuery.isLoading) && (
    <DataTable
      data={points}
      columns={columns}
      getRowId={(point) => point.valid_from}
      loading={historyQuery.isLoading}
      emptyMessage={t('pages.dynamicSources.history.empty')}
      pageSize={compact ? COMPACT_PAGE_SIZE : undefined}
    />
  )
  // The chart is a picture; this is its text equivalent, gaps included.
  const from = formatShortDate(dateFrom, settings)
  const to = formatShortDate(dateTo, settings)
  const minimum = stats?.minimum_chf_per_kwh
  const maximum = stats?.maximum_chf_per_kwh
  const chartLabel = minimum != null && maximum != null
    ? t('pages.dynamicSources.history.chartLabel', {
      from,
      to,
      minimum: formatChf(Number(minimum), { minDecimals: 5 }),
      maximum: formatChf(Number(maximum), { minDecimals: 5 }),
    })
    : `${t('pages.dynamicSources.history.sectionTitle')} ${from} – ${to}`
  const chartSummary = [
    chartLabel,
    ...missingPriceDates(gaps).map((range) => missingRangeLabel(range, settings, t)),
  ].join('. ')

  return (
    <div className="page-stack">
      <div className="form-grid">
        <label>
          <span>{t('pages.dynamicSources.history.dateFrom')}</span>
          <CivilDateInput
            value={dateFrom}
            onChange={(value) => setDateFrom(value ?? '')}
            minDate={validityMin}
            maxDate={validityMax}
          />
        </label>
        <label>
          <span>{t('pages.dynamicSources.history.dateTo')}</span>
          <CivilDateInput
            value={dateTo}
            onChange={(value) => setDateTo(value ?? '')}
            minDate={validityMin}
            maxDate={validityMax}
          />
        </label>
      </div>

      {tariff && (
        <p className="muted m-0">
          {t('pages.dynamicSources.history.validityScope', {
            from: formatShortDate(tariff.valid_from, settings),
            to: tariff.valid_to ? formatShortDate(tariff.valid_to, settings) : t('pages.tariffs.openEnded'),
          })}
          {Boolean(tariff.minimum_price_chf_per_kwh) && ` ${t(
            premium ? 'pages.dynamicSources.history.premiumNotApplied' : 'pages.dynamicSources.history.minimumApplied',
            { price: formatChf(Number(tariff.minimum_price_chf_per_kwh), kwhPricePrecision) },
          )}`}
        </p>
      )}

      {historyQuery.isError && historyQuery.data && (
        <Notice tone="warning" onRetry={() => void historyQuery.refetch()} isRetrying={historyQuery.isFetching}>
          {t('common.refreshError')}
        </Notice>
      )}
      {historyQuery.isError && !historyQuery.data && (
        <Notice tone="error" onRetry={() => void historyQuery.refetch()} isRetrying={historyQuery.isFetching}>
          {formatTariffError(historyQuery.error, t('pages.dynamicSources.history.loadError'), t, settings)}
        </Notice>
      )}

      {!compact && statCards}

      {points.length > 0 && (
        <section
          className={compact ? undefined : 'card'}
          role="img"
          aria-label={chartSummary}
        >
          <ResponsiveContainer width="100%" height={compact ? 220 : 280}>
            <LineChart data={chartData} margin={{ top: 8, right: 18, left: 8, bottom: 8 }}>
              {/* Give the grid its ticks before the X axis registers. */}
              <CartesianGrid strokeDasharray="3 3" stroke={CHART_GRIDLINE} verticalValues={axisTicks} />
              {gaps.map((gap) => (
                <ReferenceArea
                  key={gap.from}
                  x1={Date.parse(gap.from)}
                  x2={Date.parse(gap.to)}
                  fill={NEGATIVE_COLOR}
                  fillOpacity={0.12}
                  stroke="none"
                />
              ))}
              <XAxis
                dataKey="timestamp"
                type="number"
                scale="time"
                domain={[rangeStart, rangeEnd]}
                ticks={axisTicks}
                allowDataOverflow
                tickFormatter={(value: number) => (
                  compact
                    ? formatShortDate(formatBusinessIsoDate(new Date(value)), settings)
                    : formatDateTime(new Date(value).toISOString(), settings)
                )}
                stroke={AXIS_COLOR}
                fontSize={11}
                minTickGap={48}
              />
              <YAxis stroke={AXIS_COLOR} fontSize={11} width={64} tickFormatter={(value) => formatChfAmount(Number(value), { minDecimals: 3 })} />
              <Tooltip
                contentStyle={CHART_TOOLTIP_STYLE}
                labelFormatter={(value) => formatDateTime(new Date(Number(value)).toISOString(), settings)}
                formatter={(value) => [
                  t('pages.tariffs.pricePerKwh', { price: formatChf(Number(value), { minDecimals: 5 }) }),
                  t('pages.dynamicSources.history.price'),
                ]}
              />
              <Line
                dataKey="price"
                type="stepAfter"
                stroke={CHART_CONSUMPTION}
                dot={false}
                connectNulls={false}
                activeDot={{ r: 4 }}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </section>
      )}

      {compact && historyQuery.isSuccess && points.length === 0 && (
        <p className="muted m-0">{t('pages.dynamicSources.history.empty')}</p>
      )}

      {!compact && historyQuery.data && historyQuery.data.gaps.length > 0 && (
        <section className="warning-banner">
          <strong>{t('pages.dynamicSources.history.gapTitle')}</strong>
          <ul>
            {historyQuery.data.gaps.map((gap) => (
              <li key={gap.from}>{formatDateTime(gap.from, settings)} – {formatDateTime(gap.to, settings)}</li>
            ))}
          </ul>
        </section>
      )}

      {compact ? (
        <Disclosure lazy summary={t('pages.dynamicSources.history.sectionTitle')}>
          <div className="page-stack">
            {statCards}
            {records}
          </div>
        </Disclosure>
      ) : records}
    </div>
  )
})

type ModalProps = {
  source: DynamicTariffSource | null
  onClose: () => void
  /** The tariff this history was opened for, if any — see `TariffValidityContext`. */
  tariff?: TariffValidityContext | null
}

/** The admin dynamic-sources table opens this out of context, from a row
 * action rather than an already-open detail view — so unlike the tariff
 * drawer, it still gets a modal around the same panel. */
export function DynamicPriceHistoryModal({ source, onClose, tariff }: ModalProps) {
  const { t } = useTranslation()
  return (
    <FormModal
      isOpen={Boolean(source)}
      title={t('pages.dynamicSources.history.title', { label: source?.label ?? '' })}
      onClose={onClose}
      dirty={false}
      size="xl"
    >
      {source && <DynamicPriceHistoryPanel source={source} tariff={tariff} />}
    </FormModal>
  )
}
