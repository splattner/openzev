import { memo, useEffect, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CivilDateInput } from '../../components/CivilDateInput'
import { DataTable, type ColumnDef } from '../../components/DataTable'
import { Disclosure } from '../../components/Disclosure'
import { FormModal } from '../../components/FormModal'
import { PageSkeleton } from '../../components/PageSkeleton'
import { StatCard } from '../../components/StatCard'
import { fetchDynamicPriceHistory } from '../../lib/api/tariffs'
import { formatDateTime, formatShortDate, useAppSettings } from '../../lib/appSettings'
import { AXIS_COLOR, CHART_CONSUMPTION, CHART_GRIDLINE, NEGATIVE_COLOR } from '../../lib/chartTokens'
import { CHART_TOOLTIP_STYLE } from '../../lib/chartTheme'
import { businessDayStartMs, daysInPeriod, formatBusinessIsoDate, shiftIsoDate, todayBusinessIso } from '../../lib/dates'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatTariffError } from './errors'
import type { AppSettings, DynamicPriceHistory, DynamicPricePoint, DynamicTariffSource, Tariff } from '../../types/api'
import { dynamicChartData, elapsedPriceGaps, missingPriceDates, missingRangeLabel, windowBounds } from './dynamicPriceGaps'
import { Notice } from '../../components/Notice'
import { formatChf, formatChfAmount, parseChf } from '../../lib/numbers'
import { kwhPriceLabel, kwhPricePrecision } from './rateLines'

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
 * End at the earlier of today and valid_to. A future tariff starts and ends at valid_from to
 * avoid an inverted range.
 */
function validityUpperBound(tariff: TariffValidityContext, today: string): string {
  const openEndedBound = tariff.valid_from > today ? tariff.valid_from : today
  return tariff.valid_to && tariff.valid_to < openEndedBound ? tariff.valid_to : openEndedBound
}

/**
 * Shared sources can outlive individual tariffs (ADR 0018). Show only prices within this
 * tariff's validity.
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
  // If the ranges miss, end on the tariff's last day and preserve the requested length where
  // possible. The entire validity may exceed the request cap.
  const start = shiftIsoDate(upperBound, 1 - daysInPeriod(range.dateFrom, range.dateTo))
  return { dateFrom: start < tariff.valid_from ? tariff.valid_from : start, dateTo: upperBound }
}

/**
 * Start with a week of prices, or 30 days for a tariff to expose recent gaps. BFE reference
 * prices arrive monthly or quarterly, so use the full published range when known. Cap BFE market
 * prices at the last covered day. Clip tariff views to their validity.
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

/** Apply the same price floor as TariffResolver.price_at so displayed and billed prices agree. */
export function applyMinimumPrice(
  points: DynamicPricePoint[],
  minimumPriceChfPerKwh: string | null | undefined,
): DynamicPricePoint[] {
  const floor = parseChf(minimumPriceChfPerKwh)
  if (floor === null || minimumPriceChfPerKwh == null) return points
  return points.map((point) => {
    const price = parseChf(point.price_chf_per_kwh)
    return price !== null && price < floor
      ? { ...point, price_chf_per_kwh: minimumPriceChfPerKwh }
      : point
  })
}

/**
 * Recompute the price-derived stats from (already floored) points.
 *
 * `gap_count` is about coverage, not price, so it is passed through from the
 * server response rather than recomputed.
 */
export function statsFromPoints(points: DynamicPricePoint[], gapCount: number): DynamicPriceHistory['stats'] {
  const prices = points.map((point) => parseChf(point.price_chf_per_kwh)).filter(price => price !== null)
  const negativeCount = prices.filter(price => price < 0).length
  if (prices.length === 0 || prices.length !== points.length) {
    return {
      point_count: points.length, minimum_chf_per_kwh: null, maximum_chf_per_kwh: null,
      average_chf_per_kwh: null, negative_count: negativeCount, gap_count: gapCount,
    }
  }
  const sum = prices.reduce((total, price) => total + price, 0)
  return {
    point_count: prices.length,
    minimum_chf_per_kwh: Math.min(...prices).toFixed(5),
    maximum_chf_per_kwh: Math.max(...prices).toFixed(5),
    average_chf_per_kwh: (sum / prices.length).toFixed(5),
    negative_count: negativeCount,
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
  const [intervalsOpen, setIntervalsOpen] = useState(false)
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
      accessorFn: point => parseChf(point.price_chf_per_kwh) ?? undefined,
      sortUndefined: 'last',
      header: t('pages.dynamicSources.history.price'),
      cell: ({ row }) => formatChfAmount(row.original.price_chf_per_kwh, { minDecimals: 5 }),
      meta: { numeric: true },
    },
  ], [settings, t])

  const hasFloor = parseChf(floor) !== null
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
        value={formatChfAmount(stats.average_chf_per_kwh, { minDecimals: 5 })}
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
  const minimum = parseChf(stats?.minimum_chf_per_kwh)
  const maximum = parseChf(stats?.maximum_chf_per_kwh)
  const chartLabel = minimum != null && maximum != null
    ? t('pages.dynamicSources.history.chartLabel', {
      from,
      to,
      minimum: formatChf(minimum, { minDecimals: 5 }),
      maximum: formatChf(maximum, { minDecimals: 5 }),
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
          {parseChf(tariff.minimum_price_chf_per_kwh) !== null && ` ${t(
            premium ? 'pages.dynamicSources.history.premiumNotApplied' : 'pages.dynamicSources.history.minimumApplied',
            { price: formatChf(tariff.minimum_price_chf_per_kwh, kwhPricePrecision) },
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
              <YAxis stroke={AXIS_COLOR} fontSize={11} width={64} tickFormatter={(value) => formatChfAmount(value, { minDecimals: 3 })} />
              <Tooltip
                contentStyle={CHART_TOOLTIP_STYLE}
                labelFormatter={(value) => formatDateTime(new Date(Number(value)).toISOString(), settings)}
                formatter={(value) => [
                  kwhPriceLabel(parseChf(value), t, { minDecimals: 5, maxDecimals: 5 }),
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

      {compact && historyQuery.isLoading && (
        <div role="status">
          <span className="visually-hidden">{t('common.loading')}</span>
          <PageSkeleton variant="lines" />
        </div>
      )}
      {compact && historyQuery.data && points.length === 0 && (
        <>
          <p className="muted m-0">{t('pages.dynamicSources.history.empty')}</p>
          {statCards}
        </>
      )}

      {!compact && historyQuery.data && historyQuery.data.gaps.length > 0 && (
        <section className="warning-banner">
          <strong>{t('pages.dynamicSources.history.gapTitle')}</strong>
          {historyQuery.data.gaps.length === 1 ? (
            <p className="m-0">{intervalLabel(historyQuery.data.gaps[0].from, historyQuery.data.gaps[0].to, settings)}</p>
          ) : (
            <ul>
              {historyQuery.data.gaps.map((gap) => (
                <li key={gap.from}>{intervalLabel(gap.from, gap.to, settings)}</li>
              ))}
            </ul>
          )}
        </section>
      )}

      {compact && points.length > 0 && (
        <Disclosure lazy open={intervalsOpen} onOpenChange={setIntervalsOpen} summary={t('pages.dynamicSources.history.sectionTitle')}>
          <div className="page-stack">
            {statCards}
            {records}
          </div>
        </Disclosure>
      )}
      {!compact && records}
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
