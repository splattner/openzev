import { IconActionButton } from '../../components/IconActionButton'
import { formatDynamicFetchError } from './errors'
import { Fragment, useState, type ReactNode, type Ref } from 'react'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import {
    faChevronDown,
    faClone,
    faEllipsis,
    faPen,
    faPlus,
    faTag,
    faTrash,
    faTriangleExclamation,
} from '@fortawesome/free-solid-svg-icons'
import { Trans, useTranslation } from 'react-i18next'
import { formatShortDate } from '../../lib/appSettings'
import { todayBusinessIso } from '../../lib/dates'
import type { AppSettings, TariffPeriod, TariffSeries, TariffVersion } from '../../types/api'
import { MONTH_KEYS, WEEKDAY_KEYS } from './recurrence'
import { bandDisplayRows, bandPriceFigures, formatBandSchedule, isZeroShare, kwhPricePrecision, percentagePrice } from './rateLines'
import { CHF_PREFIX, finiteDecimal, formatChf, formatPercent } from '../../lib/numbers'
import { useTariffDisplay } from './useTariffDisplay'
import { listedVersion, validityState, versionBefore } from './validity'
import { validityRange } from './datePresentation'
import { deltaSummary, formatDelta, versionDeltas, type PriceDelta } from './priceDelta'
import { bandCoverage, type BandSeed } from './bandCoverage'
import { TariffPriceHistoryChart } from './TariffPriceHistoryChart'
import { TariffBandCoverage } from './TariffBandCoverage'
import { DemandReview } from './DemandReview'
import { DynamicSourceSection } from './DynamicSourceSection'
import { ActionMenu } from '../../components/ActionMenu'
import { DetailPane } from '../../components/DetailPane'
import { Disclosure } from '../../components/Disclosure'
import { IssueText } from '../../components/IssueText'
import { useAuth } from '../../lib/auth'

type TariffDetailPaneProps = {
    series: TariffSeries
    /** Every series in scope — percentage tariffs derive their price from the grid ones. */
    allSeries: TariffSeries[]
    settings: AppSettings
    /** The version within `series` currently shown, defaulting to the one in force. */
    shownVersionId: string | null
    onShowVersion: (versionId: string) => void
    onClose: () => void
    onEditTariff: (tariff: TariffVersion, actionKey: string) => void
    onOpenCreatePeriod: (tariffId: string, actionKey: string, seed?: BandSeed) => void
    onEditPeriod: (period: TariffPeriod, actionKey: string) => void
    /** Asks first; the page owns the confirmation and the request. */
    onDeleteVersion: (version: TariffVersion, window: string) => void
    onDeletePeriod: (period: TariffPeriod, band: string) => void
    onNewVersion: (series: TariffSeries, source: TariffVersion) => void
    onDuplicate: (series: TariffSeries, source: TariffVersion) => void
    onRenameSeries: (series: TariffSeries, source: TariffVersion) => void
    /** A viewer reads only (#761): no version, edit, rename, duplicate, delete or band changes. */
    readOnly?: boolean
    /** The title is where focus lands when the pane is opened on purpose. */
    titleRef?: Ref<HTMLHeadingElement>
    /** A form that replaces the body while the tariff is edited, with what it is for. */
    editor?: { label: string, content: ReactNode, version?: Pick<TariffVersion, 'valid_from' | 'valid_to'> }
}

function TariffBandPrices({ periods }: { periods: readonly TariffPeriod[] }) {
    const { t } = useTranslation()
    const figures = bandPriceFigures(periods)
    const firstPricedBand = figures.findIndex(figure => figure !== '—')
    if (firstPricedBand === -1) return figures.join(' / ')
    const amounts = figures.map((figure, index) => (
        <Fragment key={index}>
            {index > 0 && ' / '}{index === firstPricedBand && CHF_PREFIX}
            {figure === '—' ? figure : <strong>{figure}</strong>}
        </Fragment>
    ))
    return <Trans t={t} i18nKey="pages.tariffs.bandPricePerKwh" components={{ amount: <span>{amounts}</span> }} />
}

/**
 * Show one tariff series beside its list. Keep the list interactive while the pane is open (UI
 * patterns §6.2, tariff split view §5).
 */
export function TariffDetailPane({
    series,
    allSeries,
    settings,
    shownVersionId,
    onShowVersion,
    onClose,
    onEditTariff,
    onOpenCreatePeriod,
    onEditPeriod,
    onDeleteVersion,
    onDeletePeriod,
    onNewVersion,
    onDuplicate,
    onRenameSeries,
    readOnly = false,
    titleRef,
    editor,
}: TariffDetailPaneProps) {
    const { t } = useTranslation()
    const { user } = useAuth()
    const monthNames = MONTH_KEYS.map(
        (key) => t(`pages.tariffs.monthsShort.${key}` as Parameters<typeof t>[0]),
    )
    const dayNames = WEEKDAY_KEYS.map(
        (key) => t(`pages.tariffs.weekdaysShort.${key}` as Parameters<typeof t>[0]),
    )
    const today = todayBusinessIso()
    // A scheduled version starts folded to a line; what a person opened or folded stays so.
    const [unfolded, setUnfolded] = useState<Record<string, boolean>>({})
    const { sourceById, priceSummary, pricingTooltipFor } = useTariffDisplay(settings, today)

    const versions = series.versions
    const shown = versions.find((version) => version.id === shownVersionId)
        ?? listedVersion(versions, today)
    const shownState = validityState(shown, today)

    // Checked on the shown *version*, not the series: a series can hold both a
    // static and a dynamic version (an operator switching to dynamic pricing
    // at a version boundary, ADR 0018) since dynamic_source is deliberately
    // not one of the fields versions must agree on.
    const dynamicSource = shown.dynamic_source ? sourceById.get(shown.dynamic_source) : undefined
    const isDynamic = Boolean(shown.dynamic_source)
    const isPercentageTariff = series.billing_mode === 'percentage_of_energy'
    // One quiet line of facts under the name: no status and no counts. What a
    // version's dates mean is said where they are shown.
    const meta = [
        t(`pages.tariffs.billingModes.${series.billing_mode}` as Parameters<typeof t>[0], { defaultValue: series.billing_mode }),
        series.energy_type && t(`pages.tariffs.energyTypes.${series.energy_type}` as Parameters<typeof t>[0]),
        isDynamic && t('pages.tariffs.dynamicBadge'),
    ].filter(Boolean).join(' · ')

    const dateWindow = (version: Pick<TariffVersion, 'valid_from' | 'valid_to'>) => `${formatShortDate(version.valid_from, settings)} – ${
        version.valid_to ? formatShortDate(version.valid_to, settings) : t('pages.tariffs.openEnded')}`

    // The action source can be inside a folded history, or differ from the version in force.
    const selectedLabel = `${t('pages.tariffs.versions.selected')} · ${dateWindow(shown)}`
    const actionSource = versions.length > 1 && <span className="visually-hidden"> · {selectedLabel}</span>

    // In time order: what is in force, then what is scheduled (nearest first;
    // the API sends newest first), with the past folded into the history.
    const currentVersions = versions.filter((version) => validityState(version, today) === 'active')
    const upcomingVersions = versions.filter((version) => validityState(version, today) === 'scheduled').reverse()
    const pastVersions = versions.filter((version) => validityState(version, today) === 'expired')
    const rowNotes = listedVersion(versions, today).notes?.trim()
    const inForceAndNext = [...currentVersions, ...upcomingVersions]

    /** The version a scheduled one replaces, to read its prices against. */
    function previousOf(version: TariffVersion) {
        const index = inForceAndNext.indexOf(version)
        return index < 1 || validityState(version, today) !== 'scheduled' ? null : inForceAndNext[index - 1]
    }
    function deltasFor(version: TariffVersion) {
        const previous = previousOf(version)
        return previous ? versionDeltas(series, previous, version) : null
    }

    function change(value: PriceDelta) {
        return (
            <span className="tariff-change">
                <span className="visually-hidden">{t('pages.tariffs.change.label')} </span>
                {formatDelta(value, (diff) => t('pages.tariffs.change.points', { diff }))}
            </span>
        )
    }

    function versionPrice(version: TariffVersion) {
        if (series.billing_mode === 'energy' && !version.dynamic_source && version.periods.length > 0) {
            return <TariffBandPrices periods={version.periods} />
        }
        return priceSummary(series, version)
    }

    function versionRow(version: TariffVersion) {
        const isShown = version.id === shown.id
        return (
            <li key={version.id} className={`tariff-version-row is-ended${isShown ? ' is-shown' : ''}`}>
                <button
                    type="button"
                    className="tariff-version-select"
                    aria-pressed={isShown}
                    onClick={() => onShowVersion(version.id)}
                >
                    <span className="tariff-version-window">{dateWindow(version)}</span>
                    <span className="tariff-version-row-price">{versionPrice(version)}</span>
                </button>
            </li>
        )
    }

    function percentageLabel(percentage: TariffPeriod['percentage'], summary: TariffVersion['percentage_base_summary']) {
        if (isZeroShare(percentage)) return t('pages.tariffs.pricePerKwh', { price: formatChf(0, kwhPricePrecision) })
        if (summary?.dynamic_status === 'unavailable') return t('pages.tariffs.dynamicBaseUnavailableTooltip')
        const price = percentagePrice(percentage, summary?.price_chf_per_kwh)
        if (price == null) return t('pages.tariffs.gridPriceUnavailable')
        const estimate = t('pages.tariffs.approxPrice', { price: formatChf(price, { minDecimals: 3 }) })
        return summary?.dynamic_status === 'partial'
            ? `${estimate} · ${t('pages.tariffs.rateCard.incompleteBaseAverage')}`
            : estimate
    }

    /** One version in full: its window and standing, its price or bands, what it changes. */
    function versionCard(version: TariffVersion) {
        const state = validityState(version, today)
        const source = version.dynamic_source ? sourceById.get(version.dynamic_source) : undefined
        // A version with a fetched price has no bands of its own (see above).
        const hasBands = (series.billing_mode === 'energy' && !version.dynamic_source) || isPercentageTariff
        const deltas = deltasFor(version)
        // The overview row already shows its own version's notes.
        const versionNotes = version.notes?.trim() !== rowNotes ? version.notes?.trim() : undefined
        // The version in force is always open; a scheduled one is a line until asked for.
        const collapsible = state === 'scheduled'
        const open = !collapsible || (unfolded[version.id] ?? version.id === shown.id)
        const isShown = version.id === shown.id && versions.length > 1
        // Keep the record identifiable even when a list of buttons omits the card around it.
        const windowLabel = dateWindow(version)
        const versionContext = versions.length > 1 ? windowLabel : undefined
        const bands = open && hasBands ? bandDisplayRows(version.periods, t, dayNames, monthNames) : []
        const bodyId = `tariff-version-${version.id}`
        const previous = previousOf(version)
        const comparison = previous ? deltaSummary(series, previous, version, (diff) => t('pages.tariffs.change.points', { diff })) : null
        const uncovered = hasBands && version.periods.length > 0 && bandCoverage(version.periods, version).uncovered
        // Plain words, not a pill: the state is the text, never a colour. A past
        // version sits under the history heading, which already says it ended.
        const standing = (
            <span className="tariff-version-card-window">
                {state !== 'expired' && (
                    <>
                        <strong className="tariff-version-card-state">
                            {t(state === 'active' ? 'pages.tariffs.overview.current' : 'pages.tariffs.overview.upcoming')}
                        </strong>
                        {' \u00b7 '}
                    </>
                )}
                {windowLabel}
            </span>
        )
        return (
            <section
                key={version.id}
                className={`tariff-version-card${isShown ? ' is-shown' : ''}`}
                aria-label={isShown ? selectedLabel : windowLabel}
            >
                <div className="tariff-version-card-head">
                    {collapsible ? (
                        <button
                            type="button"
                            className="tariff-version-toggle disclosure-toggle"
                            aria-expanded={open}
                            aria-controls={open ? bodyId : undefined}
                            onClick={() => setUnfolded((current) => ({ ...current, [version.id]: !open }))}
                        >
                            <FontAwesomeIcon icon={faChevronDown} className="disclosure-toggle-icon" fixedWidth aria-hidden="true" />
                            {standing}
                        </button>
                    ) : (
                        <div className="tariff-version-card-title">
                            {standing}
                        </div>
                    )}
                    {!readOnly && (
                        <div className="tariff-version-card-actions">
                            <IconActionButton
                                label={t('common.editNamed', { name: windowLabel })}
                                data-action-key={`edit-${version.id}`}
                                onClick={() => onEditTariff(version, `edit-${version.id}`)}
                            >
                                <FontAwesomeIcon icon={faPen} fixedWidth />
                            </IconActionButton>
                            <ActionMenu
                                iconOnly
                                label={t('pages.tariffs.versions.moreActions')}
                                icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
                                items={[{
                                    key: 'delete',
                                    label: t('pages.tariffs.versions.deleteVersion'),
                                    iconButtonLabel: `${t('pages.tariffs.versions.deleteVersion')}: ${windowLabel}`,
                                    icon: <FontAwesomeIcon icon={faTrash} fixedWidth />,
                                    danger: true,
                                    onClick: () => onDeleteVersion(version, windowLabel),
                                }]}
                            />
                        </div>
                    )}
                </div>
                {!open && (
                    <p className="tariff-version-card-summary">
                        <span>{versionPrice(version)}</span>
                        {comparison && <span className="tariff-change">({comparison})</span>}
                        {uncovered && (
                            <IssueText title={t('pages.tariffs.coverage.badgeTooltip')}>
                                {t('pages.tariffs.coverage.badge')}
                            </IssueText>
                        )}
                    </p>
                )}
                {open && <div id={bodyId} className="tariff-version-card-body">
                {!hasBands && (
                    <p className="tariff-version-card-price" title={pricingTooltipFor(series, version, source)}>
                        {priceSummary(series, version, { includeSourceLabel: !source })}
                        {deltas?.version && <> {change(deltas.version)}</>}
                    </p>
                )}
                {series.billing_mode === 'demand' && <DemandReview tariff={version} readOnly={readOnly} />}
                {versionNotes && <p className="tariff-version-card-notes">{versionNotes}</p>}

                {source && (
                    <section className="tariff-period-section">
                        <div className="tariff-period-section-header">
                            <h4>{t('pages.tariffs.pane.dynamicSource')}</h4>
                        </div>
                        <DynamicSourceSection source={source} tariff={version} settings={settings} canOperate={user?.role === 'admin'} />
                    </section>
                )}

                {hasBands && (
                    <section className="tariff-period-section">
                        <div className="tariff-period-section-header">
                            <h4>{t('pages.tariffs.tariffPeriods')}</h4>
                        </div>

                        {version.periods.length === 0 ? (
                            <p className="muted tariff-period-empty">{t('pages.tariffs.noPeriods')}</p>
                        ) : (
                            <div className="tariff-period-list">
                                {bands.map(({ period, name, actionLabel }) => {
                                    const periodChange = deltas?.bands.get(period.id)
                                    const actionName = [actionLabel, versionContext].filter(Boolean).join(' · ')
                                    const percentage = finiteDecimal(period.percentage)
                                    return (
                                        <div key={period.id} className="tariff-period-row">
                                            <div className="tariff-period-main">
                                                <div className="tariff-period-line">
                                                    <span className="tariff-band-name">{name}</span>
                                                    {isPercentageTariff ? (
                                                        <span className="tariff-period-price">
                                                            <strong>{formatPercent(period.percentage)}</strong>
                                                            {percentage != null && (
                                                                <span className="muted">
                                                                    {' '}
                                                                    {percentageLabel(period.percentage, version.percentage_base_summary)}
                                                                </span>
                                                            )}
                                                        </span>
                                                    ) : (
                                                        <span className="tariff-period-price">
                                                            <TariffBandPrices periods={[period]} />
                                                        </span>
                                                    )}
                                                    {periodChange && change(periodChange)}
                                                </div>
                                                <div className="muted tariff-period-meta">
                                                    {formatBandSchedule(period, t, dayNames, monthNames)}
                                                </div>
                                            </div>

                                            {!readOnly && (
                                                <div className="tariff-period-actions">
                                                    <IconActionButton
                                                        label={t('common.editNamed', { name: actionName })}
                                                        data-action-key={`edit-period-${period.id}`}
                                                        onClick={() => onEditPeriod(period, `edit-period-${period.id}`)}
                                                    >
                                                        <FontAwesomeIcon icon={faPen} fixedWidth />
                                                    </IconActionButton>
                                                    <IconActionButton danger label={t('common.deleteNamed', { name: actionName })} onClick={() => onDeletePeriod(period, actionName)}>
                                                        <FontAwesomeIcon icon={faTrash} fixedWidth />
                                                    </IconActionButton>
                                                </div>
                                            )}
                                        </div>
                                    )
                                })}
                            </div>
                        )}
                        {!readOnly && (
                            <button
                                className="button button-ghost button-compact tariff-add-band"
                                type="button"
                                data-action-key={`add-period-${version.id}`}
                                onClick={() => onOpenCreatePeriod(version.id, `add-period-${version.id}`)}
                            >
                                <FontAwesomeIcon icon={faPlus} fixedWidth aria-hidden="true" />
                                {t('pages.tariffs.addPeriod')}
                                {versionContext && <span className="visually-hidden"> · {versionContext}</span>}
                            </button>
                        )}
                        <TariffBandCoverage bands={version.periods} validity={version}
                            onAddBand={readOnly ? undefined : (seed) => onOpenCreatePeriod(version.id, `add-gap-band-${version.id}`, seed)}
                            addBandActionKey={`add-gap-band-${version.id}`} addBandContext={versionContext} />
                    </section>
                )}
                </div>}
            </section>
        )
    }

    const failedFetch = dynamicSource?.last_fetch_status === 'failed' && (
        <IssueText title={t('pages.tariffs.dynamicFetchFailedTooltip', { error: formatDynamicFetchError(dynamicSource, t) })}>
            {t('pages.tariffs.dynamicFetchFailed')}
        </IssueText>
    )

    if (editor) {
        return (
            <DetailPane
                tone="brand"
                title={editor.label || series.name}
                subtitle={[series.name, editor.version && dateWindow(editor.version)].filter(Boolean).join(' · ')}
                onClose={onClose}
                titleRef={titleRef}
            >
                <div className="detail-pane-body page-stack">{editor.content}</div>
            </DetailPane>
        )
    }

    return (
        <DetailPane tone="brand" title={series.name} subtitle={meta} notice={failedFetch || undefined} onClose={onClose} titleRef={titleRef}>
            <div className="detail-pane-body page-stack">
                {!readOnly && (
                    <div className="tariff-pane-actions actions-row actions-row-wrap">
                        <button
                            className="button button-primary button-compact"
                            type="button"
                            data-action-key="new-version"
                            onClick={() => onNewVersion(series, shown)}
                        >
                            <FontAwesomeIcon icon={faPlus} fixedWidth />
                            {t('pages.tariffs.versions.schedule')}{actionSource}
                        </button>
                        <button
                            className="button button-secondary button-compact"
                            type="button"
                            data-action-key="rename"
                            onClick={() => onRenameSeries(series, shown)}
                        >
                            <FontAwesomeIcon icon={faTag} fixedWidth />
                            {t('pages.tariffs.versions.rename')}
                        </button>
                        <button
                            className="button button-secondary button-compact"
                            type="button"
                            data-action-key="duplicate"
                            onClick={() => onDuplicate(series, shown)}
                        >
                            <FontAwesomeIcon icon={faClone} fixedWidth />
                            {t('pages.tariffs.versions.duplicate')}{actionSource}
                        </button>
                    </div>
                )}

                {series.gaps.length > 0 && (
                    <div className="tariff-gap-warning">
                        <FontAwesomeIcon icon={faTriangleExclamation} fixedWidth />
                        <div>
                            <strong>{t('pages.tariffs.versions.gapBadge', { count: series.gaps.length })}</strong>
                            <p className="muted">
                                {t('pages.tariffs.versions.gapWarningBody')}
                                {!readOnly && <> {t('pages.tariffs.versions.gapRemedy')}</>}
                            </p>
                            <ul>
                                {series.gaps.map(gap => {
                                    const previous = versionBefore(versions, gap.start)
                                    const actionKey = `edit-before-gap-${gap.start}`
                                    return (
                                        <li key={gap.start} className="actions-row actions-row-wrap">
                                            {validityRange(gap.start, gap.end, settings)}
                                            {!readOnly && previous && (
                                                <button type="button" className="button button-secondary button-compact"
                                                    data-action-key={actionKey} onClick={() => onEditTariff(previous, actionKey)}>
                                                    {t('pages.tariffs.versions.editPrevious')}
                                                    <span className="visually-hidden"> · {dateWindow(previous)}</span>
                                                </button>
                                            )}
                                        </li>
                                    )
                                })}
                            </ul>
                        </div>
                    </div>
                )}

                {series.billing_mode === 'fixed_share' && (
                    <p className="muted">{t('pages.tariffs.form.shareHint')} {t('pages.tariffs.form.shareBounds')}</p>
                )}
                {inForceAndNext.map(versionCard)}

                {pastVersions.length > 0 && (
                    <Disclosure
                        lazy
                        key={`${series.name}-${shownState === 'expired'}`}
                        summary={shownState === 'expired'
                            ? `${t('pages.tariffs.versions.history')} · ${selectedLabel}`
                            : t('pages.tariffs.versions.history')}
                        defaultOpen={shownState === 'expired' || inForceAndNext.length === 0}
                    >
                        <div className="page-stack">
                            {series.version_count > 1 && (
                                <TariffPriceHistoryChart
                                    series={series}
                                    allSeries={allSeries}
                                    settings={settings}
                                    titled={false}
                                />
                            )}
                            <ul className="tariff-version-list">{pastVersions.map(versionRow)}</ul>
                            {shownState === 'expired' && versionCard(shown)}
                        </div>
                    </Disclosure>
                )}
            </div>
        </DetailPane>
    )
}
