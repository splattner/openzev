import { formatDynamicFetchError } from './errors'
import { ResponsiveTableHead, ResponsiveTableSheet, SortableHeader, useTableSorting } from '../../components/tableSorting'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faChevronRight, faClock } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import { IssueText } from '../../components/IssueText'
import { formatShortDate } from '../../lib/appSettings'
import { todayBusinessIso } from '../../lib/dates'
import { CHF_PREFIX } from '../../lib/numbers'
import type { AppSettings, Tariff, TariffSeries } from '../../types/api'
import { seriesKeyOf, useTariffDisplay } from './useTariffDisplay'
import type { TariffOverviewRow } from './validity'
import { emphasizedDate } from './datePresentation'
import { lowestTariffRate, nextChange, tariffRateUnit } from './rateLines'
import { deltaSummary } from './priceDelta'
import { bandCoverage } from './bandCoverage'
import { TariffTypeIcon } from './TariffTypeIcon'

const DATE_SLOT = '\u0000'

const categoryOrder: Tariff['category'][] = ['energy', 'grid_fees', 'levies', 'metering']

/** What a group of rows is about; it decides how a row words its validity. */
export type TariffRowsKind = 'current' | 'upcoming' | 'history'

type TariffCategorySectionsProps = {
    rows: TariffOverviewRow[]
    kind: TariffRowsKind
    settings: AppSettings
    /** The series and version shown in the detail pane, so its row can be highlighted. */
    selected: { seriesKey: string, versionId: string } | null
    /** Open the exact version displayed by the row. */
    onOpenDetail: (series: TariffSeries, versionId: string) => void
}

/**
 * One row per tariff series and group, in the category order; details and
 * write actions live in the detail pane.
 */
export function TariffCategorySections({
    rows,
    kind,
    settings,
    selected,
    onOpenDetail,
}: TariffCategorySectionsProps) {
    const { t } = useTranslation()
    const today = todayBusinessIso()
    const { sourceById, validityBadge, rateLines, pricingTooltipFor } = useTariffDisplay(settings, today)
    const sorting = useTableSorting(rows, {
        name: row => row.series.name,
        price: row => lowestTariffRate(row.version),
        unit: row => tariffRateUnit(row.series, row.version),
        valid: row => row.version.valid_from,
    })
    const tariffSections = categoryOrder
        .map((category) => ({ category, rows: sorting.rows.filter((row) => row.series.category === category) }))
        .filter((section) => section.rows.length > 0)
    const labels = {
        name: t('pages.tariffs.form.name'),
        price: t('pages.tariffs.rateCard.lowestRate'),
        unit: t('pages.tariffs.rateCard.unit'),
        valid: t('pages.tariffs.form.validFrom'),
    }
    const canSort = tariffSections.some(section => section.rows.length > 1)

    // `ab 01.01.2027`, the year (and, within this year, the month) bold. The
    // sentence is cut at its date, so each language keeps its own word order.
    function upcomingStart(validFrom: string) {
        const [before, after] = t('pages.tariffs.validity.starts', { date: DATE_SLOT }).split(DATE_SLOT)
        const parts = emphasizedDate(formatShortDate(validFrom, settings), settings.date_format_short, validFrom.slice(0, 4) === today.slice(0, 4))
        return <>{before}{parts.map((part, index) => (part.strong ? <strong key={index}>{part.text}</strong> : part.text))}{after}</>
    }

    return (
        <ResponsiveTableSheet className="tariff-list" sort={sorting.cardSort(labels, canSort)}
            sortGroup={t(`pages.tariffs.overview.${kind}`)}>
            {tariffSections.map((section) => (
                <table key={section.category} className="tariff-table" tabIndex={-1}>
                    <ResponsiveTableHead>
                        <tr>
                            <SortableHeader {...sorting.header('name', section.rows.length)} scope="col">
                                {t(`pages.tariffs.categories.${section.category}` as Parameters<typeof t>[0])}
                            </SortableHeader>
                            <th scope="col" className="tariff-table-applies">{t('pages.tariffs.rateCard.applies')}</th>
                            <SortableHeader {...sorting.header('price', section.rows.length)} title={t('pages.tariffs.rateCard.sortLowestRate')} scope="col" className="numeric">{t('pages.tariffs.rateCard.price')}</SortableHeader>
                            <SortableHeader {...sorting.header('unit', section.rows.length)} scope="col" className="tariff-table-unit">{labels.unit}</SortableHeader>
                            <th scope="col" id={`tariff-bands-${kind}-${section.category}`} className="tariff-table-bands">
                                <span className="visually-hidden">
                                    {t('pages.tariffs.rateCard.applies')} · {t('pages.tariffs.rateCard.price')} · {labels.unit}
                                </span>
                            </th>
                            <SortableHeader {...sorting.header('valid', section.rows.length)} scope="col" className="tariff-table-valid">{t('pages.tariffs.rateCard.valid')}</SortableHeader>
                            <th scope="col" className="tariff-table-open">
                                <span className="visually-hidden">{t('pages.tariffs.viewDetails')}</span>
                            </th>
                        </tr>
                    </ResponsiveTableHead>
                    <tbody>
                        {section.rows.map(({ series, version: shown, upcomingVersion }) => {
                            const seriesKey = seriesKeyOf(series)

                            const dynamicSource = shown.dynamic_source ? sourceById.get(shown.dynamic_source) : undefined
                            const fetchFailed = dynamicSource?.last_fetch_status === 'failed'
                            const lines = rateLines(series, shown)
                            const pricingExplanation = pricingTooltipFor(series, shown, dynamicSource)
                            const badge = validityBadge(shown)
                            const notes = shown.notes?.trim()
                            const isOpen = seriesKey === selected?.seriesKey
                                && (shown.id === selected.versionId || upcomingVersion?.id === selected.versionId)
                            // Only a row about now or later: an ended version's holes are history.
                            const hasUncoveredHours = kind !== 'history' && !shown.dynamic_source
                                && (series.billing_mode === 'energy' || series.billing_mode === 'percentage_of_energy')
                                && shown.periods.length > 0 && bandCoverage(shown.periods, shown).uncovered
                            const change = upcomingVersion && series.billing_mode === 'fixed_share'
                                ? { kind: 'version' as const }
                                : upcomingVersion ? nextChange(lines, rateLines(series, upcomingVersion)) : null
                            const changeSummary = upcomingVersion && change?.kind === 'prices'
                                ? deltaSummary(series, shown, upcomingVersion, (diff) => t('pages.tariffs.change.points', { diff }))
                                : null
                            const changeDate = upcomingVersion ? formatShortDate(upcomingVersion.valid_from, settings) : ''
                            function openRow() {
                                onOpenDetail(series, shown.id)
                            }

                            return (
                                <tr
                                    key={`${seriesKey}:${shown.id}`}
                                    data-series-key={seriesKey}
                                    data-row-key={`${seriesKey}:${shown.id}`}
                                    className={[isOpen && 'is-selected', kind === 'history' && 'is-ended'].filter(Boolean).join(' ') || undefined}
                                    onClick={openRow}
                                >
                                    <td className="tariff-table-tariff">
                                        <div className="tariff-table-name">
                                            <TariffTypeIcon type={series.energy_type} />
                                            <button
                                                type="button"
                                                className="tariff-select"
                                                aria-expanded={isOpen}
                                                onClick={(event) => {
                                                    event.stopPropagation()
                                                    openRow()
                                                }}
                                            >
                                                {series.name}
                                            </button>
                                            {series.gaps.length > 0 && (
                                                <IssueText title={t('pages.tariffs.versions.gapWarningBody')}>
                                                    {t('pages.tariffs.versions.gapBadge', { count: series.gaps.length })}
                                                </IssueText>
                                            )}
                                            {hasUncoveredHours && (
                                                <IssueText title={t('pages.tariffs.coverage.badgeTooltip')}>
                                                    {t('pages.tariffs.coverage.badge')}
                                                </IssueText>
                                            )}
                                            {fetchFailed && (
                                                <IssueText title={t('pages.tariffs.dynamicFetchFailedTooltip', { error: formatDynamicFetchError(dynamicSource, t) })}>
                                                    {t('pages.tariffs.dynamicFetchFailed')}
                                                </IssueText>
                                            )}
                                        </div>
                                        {notes && <div className="tariff-table-notes" title={notes}>{notes}</div>}
                                    </td>
                                    <td className="tariff-table-lines tariff-table-applies">
                                        {lines.map((line, index) => <div key={index} title={line.applies}>{line.applies}</div>)}
                                    </td>
                                    <td className="tariff-table-lines numeric" title={pricingExplanation}>
                                        {lines.map((line, index) => <div key={index}>{line.approximate && line.price !== '—' && '≈ '}{line.price}</div>)}
                                    </td>
                                    <td className="tariff-table-lines tariff-table-unit">
                                        {lines.map((line, index) => <div key={index} title={line.price === '—' ? undefined : line.unit}>{line.price === '—' ? null : line.unit}</div>)}
                                    </td>
                                    <td className="tariff-table-bands" headers={`tariff-bands-${kind}-${section.category}`}>
                                        {lines.map((line, index) => (
                                            <div key={index} className="tariff-table-band" title={pricingExplanation ?? line.applies}>
                                                <span className="tariff-table-band-applies">{line.applies}</span>
                                                {line.price && (
                                                    <span className="tariff-table-band-price">
                                                        {line.price === '—' ? line.price : <>
                                                            {line.approximate && '≈ '}{CHF_PREFIX}<strong>{line.price}</strong>{line.unit && ` ${line.unit}`}
                                                        </>}
                                                    </span>
                                                )}
                                            </div>
                                        ))}
                                    </td>
                                    <td className="tariff-table-valid">
                                        {kind === 'upcoming'
                                            ? upcomingStart(shown.valid_from)
                                            : kind === 'history'
                                                ? <span>{formatShortDate(shown.valid_from, settings)} – {formatShortDate(shown.valid_to ?? shown.valid_from, settings)}</span>
                                                : <span title={badge.tooltip}>{badge.label}</span>}
                                        {upcomingVersion && change && (
                                            <button
                                                type="button"
                                                className="tariff-next-change"
                                                data-change-key={upcomingVersion.id}
                                                onClick={(event) => {
                                                    event.stopPropagation()
                                                    onOpenDetail(series, upcomingVersion.id)
                                                }}
                                            >
                                                <FontAwesomeIcon icon={faClock} fixedWidth aria-hidden="true" />
                                                <span>{change.kind === 'prices'
                                                    ? t(changeSummary ? 'pages.tariffs.overview.nextPricesChange' : 'pages.tariffs.overview.nextPrices', { date: changeDate, prices: change.prices, unit: change.unit, change: changeSummary })
                                                    : t(change.kind === 'schedule' ? 'pages.tariffs.overview.nextSchedule' : 'pages.tariffs.overview.nextVersion', { date: changeDate })}</span>
                                            </button>
                                        )}
                                    </td>
                                    <td className="tariff-table-open">
                                        <FontAwesomeIcon icon={faChevronRight} fixedWidth />
                                    </td>
                                </tr>
                            )
                        })}
                    </tbody>
                </table>
            ))}
        </ResponsiveTableSheet>
    )
}
