import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { DraftNavigationBlock } from '../../components/DraftNavigationBlock'
import { ConfirmDialog, useConfirmDialog } from '../../components/ConfirmDialog'
import { EmptyState } from '../../components/EmptyState'
import { IssueLegend } from '../../components/IssueText'
import { Notice, QueryErrorNotice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { queryKeys } from '../../lib/api/queryKeys'
import { fetchZevEligibleSources, listSupplementarySources } from '../../lib/api/supplementary'
import { useLiveEnabled } from '../../lib/live'
import { capabilityProblem, forecastEligible, hasCapability, historyEligible, liveEligible, useEnergyDataEligibility } from '../../lib/supplementary'
import type { SupplementarySource } from '../../types/api'
import { CapabilityProblemText } from './CapabilityProblemText'
import { SourcePane } from './SourceDialog'
import { useSelectedSourceId, useSourcePane } from './useSourcePane'
import { connectableTargets, ZevConnectDialog } from './ZevConnectDialog'

/** Content width from which the list and the source pane sit side by side; below it the pane takes the area. */
const SPLIT_MIN_REM = 56

const CAPABILITIES = ['history', 'live', 'forecast'] as const

interface Props {
    zevId: string
    /** A manager (not a viewer) of the community. */
    canManage: boolean
}

/**
 * Managers connect community sources, including the grid connection. For participant
 * sources the menu lets them switch the source on or off, delete history or remove it.
 */
export function ZevEnergySources({ zevId, canManage }: Props) {
    const { t } = useTranslation()
    const energyData = useEnergyDataEligibility()
    const liveQuery = useLiveEnabled({ enabled: energyData.featureOn && canManage })
    const liveOn = energyData.featureOn && canManage && liveQuery.data === true
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()
    const [connecting, setConnecting] = useState(false)

    const sourcesQuery = useQuery({
        queryKey: queryKeys.metering.supplementarySources(),
        queryFn: listSupplementarySources,
        enabled: energyData.featureOn,
    })
    const eligibilityQuery = useQuery({
        queryKey: queryKeys.metering.supplementaryZevEligible(zevId),
        queryFn: () => fetchZevEligibleSources(zevId),
        enabled: liveOn,
        retry: false,
    })

    const sources = (sourcesQuery.data ?? [])
        .filter((source) => source.zev === zevId)
        // The grid connection point first, then the meters by id.
        .sort((a, b) => Number(b.target === 'connection_point') - Number(a.target === 'connection_point') || (a.metering_point_meter_id ?? '').localeCompare(b.metering_point_meter_id ?? ''))
    const ownPoints = new Map(energyData.eligible.filter((entry) => entry.zev === zevId).map((entry) => [entry.metering_point, entry]))

    const selectedSourceId = useSelectedSourceId()
    const selected = sources.find((source) => source.id === selectedSourceId)
    const { draftNavigation, splitRef, fitsTwoPanes, listHidden, paneTitleRef, setPaneDirty, openSource, closePane } = useSourcePane({
        splitMinRem: SPLIT_MIN_REM, confirm, selectedSourceId, paneOpen: !!selected,
    })

    const canConnect = liveOn && !!eligibilityQuery.data
    if (connecting && !canConnect) setConnecting(false)
    if (energyData.isLoading) return <PageSkeleton variant="cardList" />
    const eligibilityError = energyData.isError && (
        <QueryErrorNotice query={energyData} messageKey="supplementary.section.eligibilityError" />
    )
    if (!energyData.featureOn) return eligibilityError || <Notice tone="warning">{t('supplementary.zev.off')}</Notice>
    if (sourcesQuery.isLoading) return <PageSkeleton variant="cardList" />
    const sourceError = sourcesQuery.isError && (
        <QueryErrorNotice query={sourcesQuery} messageKey="supplementary.section.loadError" />
    )
    if (sourceError && !sourcesQuery.data) return sourceError
    const targets = connectableTargets(eligibilityQuery.data)
    const selectedPoint = selected?.metering_point ? ownPoints.get(selected.metering_point) : undefined
    // Where participants connect their own: a link for a manager who has that page too (a meter of their own), plain text otherwise.
    const holdsOwnMeter = [...ownPoints.values()].some((entry) => hasCapability(entry))
    const participantsNote = canManage && (
        holdsOwnMeter
            ? <>{t('supplementary.zev.participantsOwnSelf')} <Link className="text-link" to="/me/metering-points">{t('supplementary.zev.myPointsLink')}</Link></>
            : t('supplementary.zev.participantsOwn')
    )
    const sourceName = (source: SupplementarySource) => (source.target === 'connection_point' ? t('live.points.connection') : source.metering_point_meter_id ?? '')
    const holder = (source: SupplementarySource) => (source.held_by === 'zev' ? t('live.points.zevOperated') : source.participant_name ?? '')

    return (
        <section className="page-stack">
            {eligibilityError}
            {sourceError}
            {canManage && liveQuery.isError && (
                <QueryErrorNotice query={liveQuery} messageKey="supplementary.section.eligibilityError" />
            )}
            {liveOn && eligibilityQuery.isError && (
                <QueryErrorNotice query={eligibilityQuery} messageKey="supplementary.section.eligibilityError" />
            )}
            {/* An empty list explains itself once, in the empty state with its own button; the intro and the toolbar button come with the first source. */}
            {sources.length > 0 && (
                <div className="actions-row actions-row-wrap actions-row-between">
                    <p className="muted m-0 energy-sources-intro">
                        {t(canManage ? 'supplementary.zev.description' : 'supplementary.zev.descriptionReadOnly')}
                        {participantsNote && <> {participantsNote}</>}
                    </p>
                    {canConnect && (
                        <div className="energy-sources-connect">
                            {targets.any ? (
                                <button type="button" className="button button-primary" onClick={() => setConnecting(true)}>
                                    {t('supplementary.zev.connect')}
                                </button>
                            ) : <small className="muted">{t('supplementary.zev.nothingToConnect')}</small>}
                        </div>
                    )}
                </div>
            )}

            <div
                ref={splitRef}
                className="detail-split"
                data-layout={fitsTwoPanes ? 'wide' : 'narrow'}
                data-pane={selected ? 'open' : 'closed'}
            >
                <div className="detail-split-list issue-scope" hidden={listHidden}>
                    {sources.length === 0 ? (
                        <EmptyState
                            titleKey="supplementary.zev.empty.title"
                            descriptionKey={canConnect ? (targets.any ? 'supplementary.zev.empty.manager' : 'supplementary.zev.empty.nothing') : 'supplementary.zev.empty.other'}
                            note={participantsNote || undefined}
                            actions={canConnect && targets.any ? [{ labelKey: 'supplementary.zev.connect', onClick: () => setConnecting(true) }] : undefined}
                        />
                    ) : (
                        <ul className="source-rows">
                            {sources.map((source) => (
                                <li key={source.id}>
                                    <button
                                        type="button"
                                        className="source-row"
                                        data-source-open={source.id}
                                        aria-current={source.id === selectedSourceId ? 'true' : undefined}
                                        onClick={() => openSource(source)}
                                    >
                                        <span className="source-row-main">
                                            <strong>{sourceName(source)}</strong>
                                            <small className="muted">{holder(source)}</small>
                                        </span>
                                        <span className="source-row-capabilities">
                                            {CAPABILITIES.filter((capability) => source[`provides_${capability}`]).map((capability) => (
                                                <span key={capability} className="connection-capability">
                                                    <span>{t(`supplementary.capability.${capability}`)}</span>
                                                    <CapabilityProblemText problem={capabilityProblem(source, capability)} />
                                                </span>
                                            ))}
                                        </span>
                                    </button>
                                </li>
                            ))}
                        </ul>
                    )}
                    <IssueLegend />
                </div>

                {selected && (
                    <SourcePane
                        key={selected.id}
                        subject={sourceName(selected)}
                        source={selected}
                        sources={sourcesQuery.data}
                        eligible={selectedPoint ? { history: historyEligible(selectedPoint), live: liveEligible(selectedPoint), forecast: forecastEligible(selectedPoint) } : undefined}
                        confirm={confirm}
                        canManage={canManage}
                        onBehalfOf={selected.held_by === 'participant' ? { name: selected.participant_name, own: !!selectedPoint } : undefined}
                        titleRef={paneTitleRef}
                        onDirtyChange={setPaneDirty}
                        onClose={closePane}
                    />
                )}
            </div>

            {connecting && canConnect && (
                <ZevConnectDialog
                    zevId={zevId}
                    targets={targets}
                    sources={sourcesQuery.data}
                    onClose={() => setConnecting(false)}
                    onOpenSource={openSource}
                />
            )}
            {draftNavigation && <DraftNavigationBlock {...draftNavigation} />}
            {dialog && <ConfirmDialog {...dialog} isLoading={dialogLoading} onConfirm={handleConfirm} onCancel={handleCancel} />}
        </section>
    )
}
