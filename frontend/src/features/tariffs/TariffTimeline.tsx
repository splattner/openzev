import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Disclosure } from '../../components/Disclosure'
import { IssueText } from '../../components/IssueText'
import { PeriodSelector } from '../../components/PeriodSelector'
import { formatShortDate } from '../../lib/appSettings'
import { alignedPeriodEndingWith, type BillingInterval } from '../../lib/billingPeriod'
import { daysInPeriod, todayBusinessIso } from '../../lib/dates'
import type { AppSettings, TariffSeries } from '../../types/api'
import { validityRange } from './datePresentation'
import { seriesKeyOf } from './useTariffDisplay'
import { validitySegments, versionBefore } from './validity'

type Props = {
    series: TariffSeries[]
    interval: BillingInterval
    settings: AppSettings
    onOpenDetail: (series: TariffSeries, versionId: string, trigger: HTMLButtonElement) => void
}

export function TariffTimeline(props: Props) {
    const { t } = useTranslation()
    return (
        <Disclosure
            lazy
            className="tariff-timeline"
            summary={<h2 className="tariff-overview-title">{t('pages.tariffs.timeline.title')}</h2>}
        >
            <TimelineBody {...props} />
        </Disclosure>
    )
}

function TimelineBody({ series, interval, settings, onOpenDetail }: Props) {
    const { t } = useTranslation()
    const today = todayBusinessIso()
    const current = alignedPeriodEndingWith({ from: today, to: today }, interval)
    const [period, setPeriod] = useState(current)
    const days = daysInPeriod(period.from, period.to)
    const rows = series.map(entry => ({ entry, segments: validitySegments(entry, period) }))
        .filter(row => row.segments.length > 0)

    // Give the shortest segment four pixels, including any divider. Zoom all rows together.
    const shortest = Math.min(days, ...rows.flatMap(row => row.segments.map(segment => segment.days)))
    const minWidth = `calc(var(--name-width) + ${Math.ceil(4 * days / shortest)}px)`

    return (
        <div className="card tariff-timeline-body">
            <div className="tariff-timeline-controls">
                <PeriodSelector compact allowCustomRange={false} interval={interval} currentPeriod={current}
                    {...period} onChange={setPeriod} />
                <p className="muted m-0">{t('pages.tariffs.timeline.description')}</p>
            </div>
            {rows.length === 0 ? (
                <p className="muted m-0">{t('pages.tariffs.timeline.empty')}</p>
            ) : (
                <div className="tariff-timeline-scroll" tabIndex={0} role="region" aria-label={t('pages.tariffs.timeline.title')}>
                    <div className="tariff-timeline-chart" style={{ minWidth }}>
                        <div className="tariff-timeline-axis" aria-hidden="true">
                            <span>{formatShortDate(period.from, settings)}</span>
                            <span>{formatShortDate(period.to, settings)}</span>
                        </div>
                        <ul>
                            {rows.map(row => (
                                <TimelineRow key={seriesKeyOf(row.entry)} {...row} days={days}
                                    settings={settings} onOpenDetail={onOpenDetail} />
                            ))}
                        </ul>
                    </div>
                </div>
            )}
        </div>
    )
}

type RowProps = Pick<Props, 'settings' | 'onOpenDetail'> & {
    entry: TariffSeries
    segments: ReturnType<typeof validitySegments>
    days: number
}

function TimelineRow({ entry, segments, days, settings, onOpenDetail }: RowProps) {
    const { t } = useTranslation()
    const first = segments[0]
    const coversWholePeriod = segments.length === 1 && first.days === days
    const fullVersion = coversWholePeriod ? first.versionId : null
    const previous = coversWholePeriod && !first.versionId ? versionBefore(entry.versions, first.from) : null

    function versionButton(id: string, label: string, context: string) {
        return (
            <button type="button" className="tariff-timeline-link" key={id}
                onClick={event => onOpenDetail(entry, id, event.currentTarget)}>
                {label}<span className="visually-hidden"> · {context}</span>
            </button>
        )
    }

    return (
        <li className="tariff-timeline-row">
            <strong>
                {fullVersion
                    ? versionButton(fullVersion, entry.name, validityRange(first.from, first.to, settings))
                    : entry.name}
            </strong>
            <div>
                <div className="tariff-timeline-track" aria-hidden="true"
                    style={{ gridTemplateColumns: `repeat(${days}, minmax(0, 1fr))` }}>
                    {segments.map(segment => (
                        <span key={segment.from} className={segment.versionId ? 'is-version' : 'is-gap'}
                            style={{ gridColumn: `${segment.column} / span ${segment.days}` }} />
                    ))}
                </div>
                {!fullVersion && (
                    <div className="tariff-timeline-dates">
                        {segments.map(({ from, to, versionId }) => {
                            const range = validityRange(from, to, settings)
                            return versionId
                                ? versionButton(versionId, range, entry.name)
                                : <IssueText key={from}>{t('pages.tariffs.timeline.gap', { range })}</IssueText>
                        })}
                        {previous && versionButton(previous.id, t('pages.tariffs.timeline.previous'), entry.name)}
                    </div>
                )}
            </div>
        </li>
    )
}
