import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faChevronLeft, faChevronRight, faMagnifyingGlassMinus, faMagnifyingGlassPlus } from '@fortawesome/free-solid-svg-icons'
import {
    Bar,
    CartesianGrid,
    ComposedChart,
    DefaultZIndexes,
    Legend,
    Line,
    ResponsiveContainer,
    Tooltip,
    usePlotArea,
    XAxis,
    YAxis,
    ZIndexLayer,
} from 'recharts'
import { IconActionButton } from '../../components/IconActionButton'
import { CHART_AXIS_TICK, CHART_TOOLTIP_STYLE } from '../../lib/chartTheme'
import { AXIS_COLOR, CHART_CONSUMPTION, CHART_GRIDLINE, CHART_LOCAL } from '../../lib/chartTokens'
import { formatMeteringBucketLabel, formatMeteringBucketDetail, outReadingLabelKey } from '../../lib/meteringLabels'
import { formatKwh } from '../../lib/numbers'
import type { AppSettings, ChartDataPoint, MeteringPoint } from '../../types/api'
import { chartWindow, dragWindow, resizeWindow, type ChartWindow } from './chartZoom'
import { ChartRangePicker } from './ChartRangePicker'
import { chartGaps, linePoints, tickIndices, type Resolution } from './chartData'

const axisWidth = 72
const margin = { top: 8, right: 16, left: 0, bottom: 8 }

function CustomTooltip({
    active,
    payload,
    label,
    detail,
}: {
    active?: boolean
    payload?: Array<{ name: string; value: number; color: string }>
    label?: number
    detail: (index: number) => string
}) {
    const plot = usePlotArea()
    if (!active || !payload?.length || label == null || !Number.isInteger(label)) return null
    return (
        <div style={{ ...CHART_TOOLTIP_STYLE, maxWidth: plot?.width }}>
            <p style={{ margin: '0 0 4px', fontWeight: 600 }}>{detail(label)}</p>
            {payload.map((entry) => (
                <p key={entry.name} style={{ margin: '2px 0', color: entry.color }}>
                    {entry.name}: <strong>{formatKwh(entry.value, { maxDecimals: 3 })}&nbsp;kWh</strong>
                </p>
            ))}
        </div>
    )
}

function MeteringSeries({ dense, hasGaps, hasOut, meterType }: {
    dense: boolean
    hasGaps: boolean
    hasOut: boolean
    meterType?: MeteringPoint['meter_type'] | 'zev'
}) {
    const { t } = useTranslation()
    const series = [
        { dataKey: 'in_kwh', name: t('pages.meteringData.series.consumption'), color: CHART_CONSUMPTION },
    ]
    if (hasOut) {
        series.push({
            dataKey: 'out_kwh',
            name: t(outReadingLabelKey(meterType, 'pages.meteringData.series.production', 'pages.meteringData.series.output')),
            color: CHART_LOCAL,
        })
    }

    return series.map(({ dataKey, name, color }) => dense ? (
        <Line key={dataKey} dataKey={dataKey} name={name} stroke={color} strokeWidth={2} isAnimationActive={false}
            dot={hasGaps ? ({ cx, cy, payload }) => payload.isolated
                ? <circle key={payload.index} cx={cx} cy={cy} r={2} fill={color} />
                : null : false} />
    ) : (
        <Bar key={dataKey} dataKey={dataKey} name={name} fill={color} radius={[3, 3, 0, 0]} maxBarSize={48} isAnimationActive={false} />
    ))
}

// Cover only the plot, leaving the axes and legend alone. Keep the preview
// local so dragging doesn't redraw a year's worth of hourly data.
function ZoomSelection({ range, onZoom, rangeLabel }: {
    range: ChartWindow
    onZoom: (range: ChartWindow) => void
    rangeLabel: (range: ChartWindow) => string
}) {
    const plot = usePlotArea()
    const [drag, setDrag] = useState<{ id: number, x: number, preview: ChartWindow | null } | null>(null)
    const pointerId = drag?.id
    const preview = drag?.preview

    useEffect(() => {
        if (pointerId == null) return
        function escape(event: KeyboardEvent) {
            if (event.key === 'Escape') setDrag(null)
        }
        window.addEventListener('keydown', escape)
        return () => window.removeEventListener('keydown', escape)
    }, [pointerId])

    if (!plot) return null
    const { x, y, width, height } = plot
    const step = width / (range.end - range.start)
    const left = preview ? x + (preview.start - range.start) * step : x
    const right = preview ? x + (preview.end - range.start) * step : x + width

    function select(event: PointerEvent<SVGRectElement>, finish: boolean) {
        if (!drag || event.pointerId !== drag.id || !event.currentTarget.hasPointerCapture(drag.id)) return
        const bounds = event.currentTarget.getBoundingClientRect()
        const next = dragWindow(range, bounds.width, drag.x - bounds.left, event.clientX - bounds.left)
        if (!finish) {
            // Losing capture and moving can arrive together. Never revive a cancelled drag.
            setDrag(current => {
                if (!current || current.id !== drag.id) return current
                if (current.preview?.start === next?.start && current.preview?.end === next?.end) return current
                return { ...current, preview: next }
            })
            return
        }
        setDrag(null)
        if (next) onZoom(next)
    }

    return (
        <ZIndexLayer zIndex={DefaultZIndexes.activeDot + 1}>
            <rect
                aria-hidden="true"
                className="metering-zoom-target"
                x={x} y={y} width={width} height={height}
                fill="transparent"
                onPointerDown={event => {
                    if (drag || !event.isPrimary || event.button !== 0) return
                    event.currentTarget.setPointerCapture(event.pointerId)
                    setDrag({ id: event.pointerId, x: event.clientX, preview: null })
                }}
                onPointerMove={event => select(event, false)}
                onPointerUp={event => select(event, true)}
                onPointerCancel={event => { if (event.pointerId === pointerId) setDrag(null) }}
                onLostPointerCapture={event => { if (event.pointerId === pointerId) setDrag(null) }}
            />
            {preview && (
                <g className="metering-zoom-preview" pointerEvents="none" aria-hidden="true">
                    <rect x={x} y={y} width={left - x} height={height} />
                    <rect x={right} y={y} width={Math.max(0, x + width - right)} height={height} />
                    <rect x={left} y={y} width={right - left} height={height} fill="none" stroke={CHART_CONSUMPTION} strokeWidth={2} />
                    <foreignObject x={x} y={y + 4} width={width} height={height}>
                        <div className="metering-zoom-label">{rangeLabel(preview)}</div>
                    </foreignObject>
                </g>
            )}
        </ZIndexLayer>
    )
}

export function MeteringChart({ data, bucket, hasOut, meterType, settings }: {
    data: ChartDataPoint[]
    bucket: Resolution
    hasOut: boolean
    meterType?: MeteringPoint['meter_type'] | 'zev'
    settings: AppSettings
}) {
    const { t } = useTranslation()
    const [range, setRange] = useState({ start: 0, end: data.length })
    const zoomIn = useRef<HTMLButtonElement>(null)
    const [picking, setPicking] = useState(false)
    const [width, setWidth] = useState(0)
    const zoomed = range.end - range.start < data.length
    const visible = useMemo(() => zoomed ? data.slice(range.start, range.end) : data, [data, range, zoomed])
    const gaps = useMemo(() => chartGaps(visible, bucket), [visible, bucket])
    const dense = width < visible.length * (hasOut ? 2 : 1) * 2.5
    const points = useMemo(() => dense
        ? linePoints(visible, gaps, width)
        : visible.map((point, index) => ({ ...point, index })), [dense, visible, gaps, width])
    const ticks = useMemo(() => tickIndices(visible.length, width), [visible.length, width])
    const tickFormatter = useCallback((index: number) =>
        formatMeteringBucketLabel(visible[index].bucket, bucket, settings), [visible, bucket, settings])
    const detail = (index: number) => formatMeteringBucketDetail(data[index].bucket, bucket, settings)
    const rangeLabel = ({ start, end }: ChartWindow) =>
        `${detail(start)} – ${detail(end - 1)}`

    function step(direction: -1 | 1) {
        const next = chartWindow(data.length, range.start + direction * visible.length, visible.length)
        if (next.start !== range.start) changeRange(next)
    }

    function changeRange(next: ChartWindow) {
        setPicking(false)
        setRange(next)
        if (picking || next.end - next.start === data.length) zoomIn.current?.focus({ preventScroll: true })
    }

    return (
        <div className="card metering-chart">
            {data.length > 2 && (
                <div className="metering-zoom">
                    <div className="metering-zoom-range">
                        {zoomed && (
                            <IconActionButton
                                label={t('pages.meteringData.zoom.previous')}
                                aria-disabled={range.start === 0}
                                onClick={() => step(-1)}
                            >
                                <FontAwesomeIcon icon={faChevronLeft} />
                            </IconActionButton>
                        )}
                        <span aria-live="polite" aria-atomic="true">
                            {zoomed ? rangeLabel(range) : t('pages.meteringData.zoom.hint')}
                        </span>
                        {zoomed && (
                            <IconActionButton
                                label={t('pages.meteringData.zoom.next')}
                                aria-disabled={range.end === data.length}
                                onClick={() => step(1)}
                            >
                                <FontAwesomeIcon icon={faChevronRight} />
                            </IconActionButton>
                        )}
                    </div>
                    <div className="metering-zoom-actions">
                        {zoomed && (
                            <>
                                <button
                                    type="button"
                                    className="button button-secondary"
                                    onClick={() => changeRange({ start: 0, end: data.length })}
                                >
                                    {t('pages.meteringData.zoom.all')}
                                </button>
                                <IconActionButton
                                    label={t('pages.meteringData.zoom.out')}
                                    onClick={() => changeRange(resizeWindow(data.length, range, 'out'))}
                                >
                                    <FontAwesomeIcon icon={faMagnifyingGlassMinus} />
                                </IconActionButton>
                            </>
                        )}
                        {visible.length > 2 && (
                            <button type="button" className="button button-secondary" aria-expanded={picking}
                                onClick={() => setPicking(!picking)}>
                                {t('pages.meteringData.zoom.select')}
                            </button>
                        )}
                        <IconActionButton
                            ref={zoomIn}
                            label={t('pages.meteringData.zoom.in')}
                            aria-disabled={visible.length <= 2}
                            onClick={() => visible.length > 2 && changeRange(resizeWindow(data.length, range, 'in'))}
                        >
                            <FontAwesomeIcon icon={faMagnifyingGlassPlus} />
                        </IconActionButton>
                    </div>
                </div>
            )}
            {picking && (
                <ChartRangePicker range={range} label={detail} onApply={changeRange} onCancel={() => changeRange(range)} />
            )}
            {gaps.size > 0 && <p className="muted metering-gap-note">{t('pages.meteringData.zoom.gaps')}</p>}
            <div className="metering-plot">
                <ResponsiveContainer width="100%" height="100%" onResize={w => setWidth(w - axisWidth - margin.right)}>
                    {/* Reset the active tooltip index when the same pointer position maps to a new bucket. */}
                    <ComposedChart
                        key={`${range.start}-${range.end}`}
                        data={points}
                        margin={margin}
                        barCategoryGap="10%"
                        barGap="4%"
                    >
                        <CartesianGrid stroke={CHART_GRIDLINE} strokeDasharray="3 3" vertical={false} />
                        <XAxis
                            dataKey="index"
                            type={dense ? 'number' : 'category'}
                            scale={dense ? 'linear' : 'band'}
                            domain={dense ? [-0.5, visible.length - 0.5] : undefined}
                            ticks={ticks}
                            tickFormatter={tickFormatter}
                            tick={CHART_AXIS_TICK}
                            stroke={AXIS_COLOR}
                            tickLine={false}
                            interval="preserveStartEnd"
                            minTickGap={16}
                        />
                        <YAxis
                            unit=" kWh"
                            tick={CHART_AXIS_TICK}
                            stroke={AXIS_COLOR}
                            tickLine={false}
                            axisLine={false}
                            width={axisWidth}
                            tickFormatter={(v: number) => formatKwh(v)}
                        />
                        <Tooltip
                            content={<CustomTooltip detail={index => detail(range.start + index)} />}
                        />
                        <Legend itemSorter={null} />
                        <MeteringSeries
                            dense={dense}
                            hasGaps={gaps.size > 0}
                            hasOut={hasOut}
                            meterType={meterType}
                        />
                        {!picking && visible.length > 2 && (
                            <ZoomSelection range={range} onZoom={setRange} rangeLabel={rangeLabel} />
                        )}
                    </ComposedChart>
                </ResponsiveContainer>
            </div>
        </div>
    )
}
