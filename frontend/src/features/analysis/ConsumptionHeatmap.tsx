import { useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode, type CSSProperties, type KeyboardEvent } from 'react'
import { useMediaQuery } from '@mantine/hooks'
import { useTranslation } from 'react-i18next'
import { ChoiceFilter } from '../../components/ChoiceFilter'
import { Disclosure } from '../../components/Disclosure'
import { CHART_CONSUMPTION, CHART_GRID, CHART_LOCAL, CONS_COLORS } from '../../lib/chartTokens'
import { PairedHours, signedEnergy } from './ChangeSummary'
import { GridContributors } from './GridContributors'
import { HourDetails } from './HourDetails'
import { formatKwh } from '../../lib/numbers'
import { type Comparison, type Consumption, gridChanges, mean } from './consumption'

const metrics = {
    total: { color: CHART_CONSUMPTION, label: 'pages.dashboard.consumption' },
    local: { color: CHART_LOCAL, label: 'pages.dashboard.chart.fromZev' },
    grid: { color: CHART_GRID, label: 'pages.dashboard.chart.fromGrid' },
}
type Metric = keyof typeof metrics

const weekdays = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
const hours = Array.from({ length: 24 }, (_, hour) => String(hour).padStart(2, '0'))

export function ConsumptionHeatmap({ data, earlier, comparison, feedIn }: {
    data: Consumption; earlier?: Consumption; comparison: Comparison | null; feedIn: ReactNode
}) {
    const [view, setView] = useState<'values' | 'difference'>('values')
    const difference = view === 'difference' && comparison !== null
    const cells = difference ? comparison.differences : data.cells
    const contributions = useMemo(() => comparison && !comparison.sparse ? gridChanges(comparison) : null, [comparison])
    const grid = useRef<HTMLDivElement>(null)
    const detail = useRef<HTMLDivElement>(null)
    const gridFocused = useRef(false)
    const { t } = useTranslation()
    const [measure, setMeasure] = useState<Metric | null>(null)
    const metric = measure ?? (difference ? 'grid' : 'total')
    const [picked, setPicked] = useState<number | null>(null)
    const [inspect, setInspect] = useState<{ opener: HTMLElement | null } | null>(null)
    const [hovered, setHovered] = useState<number | null>(null)
    const hintId = useId()
    const days = useMemo(() => weekdays.map(day => t(`pages.tariffs.weekdaysShort.${day}`)), [t])
    const values = useMemo(() => cells.map(cell => {
        const value = mean(cell, metric)
        return value === null ? null : Math.round(value * 1_000_000) / 1_000_000
    }), [cells, metric])
    const details = useMemo(() => values.map((value, index) => {
        const label = `${days[Math.floor(index / 24)]} ${hours[index % 24]}:00`
        return value === null ? `${label} · ${t('pages.analysis.missing')}` : t(difference ? 'pages.analysis.pairedValue' : 'pages.analysis.reading', {
            label, value: cellValue(value, difference) + ' kWh', count: cells[index].count,
        })
    }), [cells, difference, values, days, t])
    const max = Math.max(...values.map(value => Math.abs(value ?? 0)))
    const peak = values.findIndex(value => value !== null && Math.abs(value) === max)
    const selected = picked ?? Math.max(0, peak)
    const active = hovered ?? selected
    const color = difference ? CONS_COLORS[0] : metrics[metric].color
    const labelFor = (index: number) => `${days[Math.floor(index / 24)]} ${hours[index % 24]}:00`
    const metricLabel = t(metrics[metric].label)
    const title = t('pages.analysis.pattern', {
        metric: metricLabel, view: t(difference ? 'pages.analysis.difference' : 'pages.analysis.averages'),
    })
    const narrow = useMediaQuery('(max-width: 1060px)', undefined, { getInitialValueInEffect: false })
    const rows = narrow ? hours : days
    const columns = narrow ? days : hours

    // Transposition replaces the row elements. Keep the same logical cell in focus.
    useLayoutEffect(() => {
        if (gridFocused.current && document.activeElement === document.body) {
            grid.current?.querySelector<HTMLButtonElement>('button[tabindex="0"]')?.focus()
        }
    }, [narrow])

    useLayoutEffect(() => {
        if (!inspect?.opener) return
        const summary = detail.current?.querySelector('summary')
        summary?.focus()
        summary?.scrollIntoView?.({ block: 'start' })
    }, [inspect])

    function showDates(index: number, opener: HTMLElement) {
        setPicked(index)
        setHovered(null)
        setInspect({ opener })
    }

    function returnToHour() {
        const opener = inspect?.opener
        setInspect(null)
        if (opener?.isConnected) opener.focus()
        else grid.current?.querySelector<HTMLButtonElement>('button[tabindex="0"]')?.focus()
    }

    function navigate(event: KeyboardEvent<HTMLButtonElement>, row: number, col: number) {
        switch (event.key) {
            case 'ArrowLeft': col--; break
            case 'ArrowRight': col++; break
            case 'ArrowUp': row--; break
            case 'ArrowDown': row++; break
            case 'Home': col = 0; if (event.ctrlKey) row = 0; break
            case 'End': col = columns.length - 1; if (event.ctrlKey) row = rows.length - 1; break
            default: return
        }
        event.preventDefault()
        if (row < 0 || row >= rows.length || col < 0 || col >= columns.length) return
        grid.current?.querySelectorAll('button')[row * columns.length + col]?.focus()
    }

    return (
        <>
            {(feedIn || !!contributions?.changes.length) && (
                <section className="card analysis-card balance-chart-grid">
                    {!!contributions?.changes.length && (
                        <GridContributors contributions={contributions} labelFor={labelFor} onInspect={(index, opener) => {
                            setMeasure('grid')
                            setView('difference')
                            showDates(index, opener)
                        }} />
                    )}
                    {feedIn}
                </section>
            )}
            <section className="card analysis-card">
                <div className="card-header">
                    <div>
                        <h2 className="section-title">{title}</h2>
                        <p className="muted">{difference
                            ? <>{t('pages.analysis.meanChange')} · <PairedHours comparison={comparison} /></>
                            : t('pages.analysis.mean', { available: data.hours.size, expected: data.expected })}</p>
                    </div>
                    <div className="analysis-map-mode">
                        <ChoiceFilter<Metric>
                            label={t('pages.analysis.measure')} value={metric}
                            options={(Object.keys(metrics) as Metric[]).map(value => ({ value, label: t(metrics[value].label) }))}
                            onChange={value => { setMeasure(value); setPicked(null); setInspect(null) }}
                        />
                        {comparison && <ChoiceFilter<'values' | 'difference'>
                            label={t('pages.analysis.view')} value={view}
                            options={[
                                { value: 'values', label: t('pages.analysis.averages') },
                                { value: 'difference', label: t('pages.analysis.difference') },
                            ]}
                            onChange={value => { setView(value); setPicked(null); setInspect(null) }}
                        />}
                    </div>
                </div>
                {!comparison && <p className="muted">{t('pages.analysis.incomplete')}</p>}
                <p id={hintId} className="muted">{t('pages.analysis.keyboard')}</p>
                <div>
                    <div className="analysis-key">
                        <strong>{max > 0 && Math.abs(values[active] ?? 0) === max && <span>{t(difference ? 'pages.analysis.biggest' : 'pages.analysis.peak')} · </span>}{details[active]}</strong>
                        <div className="analysis-scale">
                            {max > 0 && <>
                                <span>{difference ? t('pages.analysis.lower', { amount: signedEnergy(-max, 3) }) : '0'}</span>
                                <span className="analysis-ramp" data-difference={difference || undefined}
                                    style={{ '--heat': color, '--decrease': CONS_COLORS[4] } as CSSProperties} />
                                <span>{difference ? t('pages.analysis.higher', { amount: signedEnergy(max, 3) }) : cellValue(max, false)} kWh</span>
                            </>}
                            {values.includes(null) && <span><i className="analysis-missing" />{t('pages.analysis.missing')}</span>}
                        </div>
                    </div>
                    <div
                        ref={grid}
                        role="grid"
                        onFocus={() => { gridFocused.current = true }}
                        onBlur={() => {
                            // A removed button can blur before the layout effect restores focus.
                            queueMicrotask(() => { gridFocused.current = !!grid.current?.contains(document.activeElement) })
                        }}
                        aria-label={title}
                        aria-describedby={hintId}
                        className="analysis-heatmap"
                        style={{ '--heat': color, '--columns': columns.length } as CSSProperties}
                        onPointerLeave={() => setHovered(null)}
                    >
                        <div role="row">
                            <span role="columnheader" />
                            {columns.map(col => <span role="columnheader" key={col}>{col}</span>)}
                        </div>
                        {rows.map((row, y) => (
                            <div role="row" key={row}>
                                <span role="rowheader">{row}</span>
                                {columns.map((col, x) => {
                                    const index = narrow ? x * 24 + y : y * 24 + x
                                    const value = values[index]
                                    return (
                                        <div role="gridcell" key={col}>
                                            <button
                                                type="button"
                                                aria-label={details[index]}
                                                tabIndex={index === selected ? 0 : -1}
                                                data-active={index === active || undefined}
                                                className={value === null ? 'analysis-missing' : undefined}
                                                style={value !== null ? {
                                                    '--heat': difference && value < 0 ? CONS_COLORS[4] : color,
                                                    '--intensity': value === 0 ? '0%' : `${8 + Math.abs(value) / max * 92}%`,
                                                } as CSSProperties : undefined}
                                                onPointerEnter={event => { if (event.pointerType === 'mouse') setHovered(index) }}
                                                onFocus={() => { setPicked(index); setHovered(null) }}
                                                onClick={event => showDates(index, event.currentTarget)}
                                                onKeyDown={event => navigate(event, y, x)}
                                            />
                                        </div>
                                    )
                                })}
                            </div>
                        ))}
                    </div>
                </div>
                <div ref={detail} className="analysis-detail" onKeyDown={event => {
                    if (inspect && event.key === 'Escape') returnToHour()
                }}>
                    <Disclosure
                        summary={t('pages.analysis.inspect', { label: labelFor(selected) })}
                        open={!!inspect} onOpenChange={open => setInspect(open ? { opener: null } : null)} lazy
                    >
                        <HourDetails data={data} earlier={earlier} selected={selected} metric={metric} metricLabel={metricLabel} difference={difference} />
                        <button type="button" className="table-inline-link" onClick={returnToHour}>{t('pages.analysis.back')}</button>
                    </Disclosure>
                </div>
                <Disclosure summary={t('pages.analysis.table')} lazy>
                    <div className="table-scroll" tabIndex={0} role="region" aria-label={metricLabel}>
                        <table className="compact-table analysis-values">
                            <caption className="visually-hidden">{metricLabel} · {t('pages.analysis.table')}</caption>
                            <thead><tr>
                                <th scope="col">{t('common.timeHours')}</th>
                                {days.map(day => <th scope="col" key={day}>{day}</th>)}
                            </tr></thead>
                            <tbody>
                                {hours.map((hour, h) => (
                                    <tr key={hour}>
                                        <th scope="row">{hour}:00</th>
                                        {days.map((day, d) => {
                                            const value = values[d * 24 + h]
                                            return <td key={day} className="numeric">{value === null ? '–' : cellValue(value, difference)}</td>
                                        })}
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </Disclosure>
            </section>
        </>
    )
}

function cellValue(value: number, difference: boolean) {
    return difference ? signedEnergy(value, 3) : formatKwh(value, { maxDecimals: value < 0.001 ? 6 : 3 })
}
