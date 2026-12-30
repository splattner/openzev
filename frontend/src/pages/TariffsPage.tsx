import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useEffectEvent, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { ConfirmDialog, useConfirmDialog } from '../components/ConfirmDialog'
import { TariffOverview } from '../features/tariffs/TariffOverview'
import { TariffTimeline } from '../features/tariffs/TariffTimeline'
import { TariffDetailPane } from '../features/tariffs/TariffDetailPane'
import { DetailPane } from '../components/DetailPane'
import { useTariffCrud } from '../features/tariffs/useTariffCrud'
import { EmptyState } from '../components/EmptyState'
import { TariffForm } from '../features/tariffs/TariffForm'
import { VseTariffImportModal } from '../features/tariffs/VseTariffImportModal'
import { TariffPeriodForm } from '../features/tariffs/TariffPeriodForm'
import { TariffActions } from '../features/tariffs/TariffActions'
import { ElcomComparison } from '../features/tariffs/ElcomComparison'
import { OverviewDateDialog } from '../features/tariffs/OverviewDateDialog'
import { TariffVersionForm } from '../features/tariffs/TariffVersionForm'
import { useTariffVersions } from '../features/tariffs/useTariffVersions'
import { useDraftGuard, allowNavigation } from '../components/useDraftGuard'
import { setZevUnsavedDraftGuard } from '../lib/zevUnsavedGuard'
import { listedVersion, tariffOverview } from '../features/tariffs/validity'
import { seriesKeyOf, useTariffDisplay } from '../features/tariffs/useTariffDisplay'
import { tariffOverviewParams } from '../features/tariffs/tariffOverview'
import { fetchTariffSeries } from '../lib/api/tariffs'
import { downloadTariffOverview } from '../lib/api/invoices'
import { formatApiError } from '../lib/api/errors'
import { queryKeys } from '../lib/api/queryKeys'
import { useBusinessDate } from '../lib/useBusinessDate'
import { downloadBlob } from '../lib/downloadBlob'
import { useAppSettings } from '../lib/appSettings'
import { useAuth } from '../lib/auth'
import { useManagementList } from '../lib/useManagementList'
import { useMinWidth } from '../lib/useMinWidth'
import { useManagedZev } from '../lib/managedZev'
import { useCommunityAccess } from '../lib/communityAccess'
import { PageState } from '../components/PageState'
import { useTranslation } from 'react-i18next'
import { useToast } from '../lib/toast'
import type { Tariff, TariffSeries, TariffVersion } from '../types/api'
import { Notice } from '../components/Notice'
import { ScopeGuard } from '../components/ScopeGuard'

const TARIFF_PARAM = 'tariff'
const VERSION_PARAM = 'version'

/** Content width from which the list and the pane sit side by side; below it
 * the pane takes the whole area (SPEC-2026-10-detail-split-view §5.1). */
const SPLIT_MIN_REM = 62

/** Marks the history entry that opening a tariff from the list added, so X
 * can take it back instead of leaving a Back step behind. */
const PANE_STATE = { tariffPane: true }

type EditorKind = 'create' | 'edit' | 'period' | 'new-version' | 'duplicate' | 'rename'

// Orca can announce only "collapsed" when focus and pane removal arrive together.
// Give the list time to update, but let an immediate Tab start from the opener.
function returnToOpener(target: HTMLElement, list: HTMLElement | null) {
    const timer = window.setTimeout(restore, 100)
    document.addEventListener('keydown', restore, true)
    function cancel() {
        window.clearTimeout(timer)
        document.removeEventListener('keydown', restore, true)
    }
    function restore() {
        cancel()
        if (document.activeElement !== document.body) return
        const opener = target.isConnected ? target : list
        opener?.focus()
    }
    return cancel
}

export function TariffsPage() {
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()
    const { user } = useAuth()
    const cancelConfirmation = useEffectEvent(handleCancel)
    const { settings } = useAppSettings()
    const { selectedZevId, selectedZev } = useManagedZev()
    const { t } = useTranslation()
    const { isZevScope, canWriteSelectedCommunity, shellRole } = useCommunityAccess()
    const isManagedScope = isZevScope
    const [showImportModal, setShowImportModal] = useState(false)
    const [overviewScope, setOverviewScope] = useState<string | null>(null)
    const [searchParams, setSearchParams] = useSearchParams()
    const location = useLocation()
    const navigate = useNavigate()
    // Which group a tariff is in and what its row says both follow today's date.
    const today = useBusinessDate()

    // One query, not three: the series endpoint already groups versions, names
    // the active one, detects gaps, and nests each version's price bands. The
    // flat lists below are derived from it so nothing can drift out of step
    // after a mutation.
    const seriesQuery = useManagementList({
        queryKey: queryKeys.tariffs.series(selectedZevId || undefined),
        queryFn: () => fetchTariffSeries(isManagedScope ? selectedZevId || undefined : undefined),
        enabled: !!selectedZevId && selectedZev?.id === selectedZevId,
    })
    const readOnly = !canWriteSelectedCommunity || seriesQuery.accessDenied

    // Starts the list's dynamic-source lookup now, beside the series, not after the series has loaded.
    useTariffDisplay(settings, today)

    const allSeries = useMemo(
        () => (seriesQuery.data ?? []).filter(
            (series) => !isManagedScope || series.zev === selectedZevId,
        ),
        [seriesQuery.data, isManagedScope, selectedZevId],
    )

    const tariffs = useMemo<Tariff[]>(
        () => allSeries.flatMap((series) => series.versions),
        [allSeries],
    )

    // The pane's open tariff (and, within it, which version) lives in the URL
    // rather than component state: a reload, the back button, or a shared
    // link all reopen the same view instead of dropping back to the bare
    // list (#728). A renamed tariff is still found by its version, so a link
    // or a rename in flight does not close the pane.
    const tariffParam = searchParams.get(TARIFF_PARAM)
    const shownVersionId = searchParams.get(VERSION_PARAM)
    const openSeries = useMemo<TariffSeries | null>(() => {
        if (!tariffParam) return null
        return allSeries.find((series) => seriesKeyOf(series) === tariffParam)
            ?? (shownVersionId ? allSeries.find((series) => series.versions.some((version) => version.id === shownVersionId)) : undefined)
            ?? null
    }, [allSeries, tariffParam, shownVersionId])
    const openSeriesKey = openSeries ? seriesKeyOf(openSeries) : null

    // The version the pane shows: the linked one, else the one in force. The
    // list highlights that row, so it reads the same as the pane.
    const selected = useMemo(() => {
        if (!openSeries) return null
        const version = openSeries.versions.find((candidate) => candidate.id === shownVersionId)
            ?? listedVersion(openSeries.versions, today)
        return { seriesKey: seriesKeyOf(openSeries), versionId: version.id }
    }, [openSeries, shownVersionId, today])

    const [splitRef, fitsTwoPanes] = useMinWidth<HTMLDivElement>(SPLIT_MIN_REM)
    const paneTitleRef = useRef<HTMLHeadingElement>(null)
    // Where the list was scrolled to when the pane took its place.
    const listScroll = useRef<number | null>(null)
    // Opening or saving moves focus to the pane's title; closing moves it back
    // to the control or row that opened it.
    const focusPaneTitle = useRef(false)
    const listRef = useRef<HTMLDivElement>(null)
    const returnFocusTo = useRef<(NonNullable<typeof selected> & { trigger?: HTMLElement }) | null>(null)
    const returnFocusAction = useRef<string | null>(null)
    // Raised while the page navigates on its own account, which the unsaved-
    // input guard must not ask about.
    const bypassGuard = useRef(false)

    function withParams(change: (params: URLSearchParams) => void) {
        return (previous: URLSearchParams) => {
            const next = new URLSearchParams(previous)
            change(next)
            return next
        }
    }

    // Opening from the list adds one history step; switching tariff or
    // version while the pane is open replaces it, so Back returns to the
    // list rather than stepping through every tariff looked at.
    function select(series: Pick<TariffSeries, 'zev' | 'name'>, versionId: string) {
        const fromList = !searchParams.get(TARIFF_PARAM)
        if (fromList && !fitsTwoPanes) listScroll.current = window.scrollY
        focusPaneTitle.current = true
        allowNavigation(bypassGuard, () => setSearchParams(withParams((params) => {
            params.set(TARIFF_PARAM, seriesKeyOf(series))
            params.set(VERSION_PARAM, versionId)
        }), { replace: !fromList, state: fromList ? PANE_STATE : location.state }))
    }

    // X takes back the step opening added; a pane reached by a link has no
    // step of ours behind it, so it returns to the list in place.
    function deselect() {
        allowNavigation(bypassGuard, () => {
            if (location.state?.tariffPane) {
                navigate(-1)
                return
            }
            setSearchParams(withParams((params) => {
                params.delete(TARIFF_PARAM)
                params.delete(VERSION_PARAM)
            }), { replace: true })
        })
    }

    const periods = useMemo(
        () => allSeries.flatMap((series) => series.versions.flatMap((version) => version.periods)),
        [allSeries],
    )

    const tariffNameById = useMemo(() => {
        return new Map((tariffs || []).map((tariff) => [tariff.id, tariff.name]))
    }, [tariffs])

    // Keep both band-based tariff modes available when resolving a band's parent version.
    const bandableTariffs = useMemo(() => {
        return tariffs.filter((tariff) => tariff.billing_mode === 'energy' || tariff.billing_mode === 'percentage_of_energy')
    }, [tariffs])

    const overview = useMemo(() => tariffOverview(allSeries, today), [allSeries, today])

    const {
        tariffFormOpen,
        periodFormOpen,
        editingTariffId,
        editingPeriodId,
        periodTariffId,
        periodSeed,
        editingTariff,
        editingPeriod,
        saveError: crudSaveError,
        saveBandErrors,
        tariffPending,
        periodPending,
        submitTariff,
        submitPeriod,
        startTariffEdit,
        startPeriodEdit,
        openCreateTariff,
        closeTariffForm,
        openCreatePeriod,
        closePeriodForm,
        confirmDeleteTariff,
        confirmDeletePeriod,
    } = useTariffCrud({
        selectedZevId,
        canWrite: !readOnly,
        shellRole,
        tariffs,
        periods,
        bandableTariffs,
        tariffNameById,
        queryClient,
        pushToast,
        confirm,
        t,
        // A new tariff is a new selection; a changed version stays in view.
        onTariffSaved: (saved) => select(saved, saved.id),
        onPeriodSaved: () => { focusPaneTitle.current = true },
    })

    const versions = useTariffVersions({
        selectedZevId,
        canWrite: !readOnly,
        shellRole,
        queryClient,
        pushToast,
        t,
        // A new version, a copy or a new name: the pane shows what was saved.
        onSaved: (saved) => select(saved, saved.id),
    })

    // What the pane is for right now: viewing, or one of the forms.
    const editor: EditorKind | null = versions.dialog?.kind
        ?? (tariffFormOpen ? (editingTariffId ? 'edit' : 'create') : periodFormOpen ? 'period' : null)
    const [formDirty, setFormDirty] = useState(false)
    const [newTariffKey, setNewTariffKey] = useState(0)
    const dirty = editor !== null && formDirty
    const saving = editor !== null && (tariffPending || periodPending || versions.isPending)
    const guard = useDraftGuard({
        dirty,
        saving,
        confirm,
        bypass: bypassGuard,
    })

    function resetEditing() {
        closeTariffForm()
        closePeriodForm()
        versions.closeDialog()
    }

    // Shared with the community switcher in the hub header.
    useEffect(() => {
        setZevUnsavedDraftGuard(dirty || saving)
        return () => setZevUnsavedDraftGuard(false)
    }, [dirty, saving])

    function beginEditing(actionKey: string, open: () => void) {
        returnFocusAction.current = actionKey
        open()
    }

    // Creating from the header, over whatever is shown: the selection waits behind it.
    const createTariff = () => guard.run(() => {
        resetEditing()
        // React batches close and reopen. Discard must start a fresh form.
        setNewTariffKey(key => key + 1)
        beginEditing('new-tariff', openCreateTariff)
    })

    // Switching tariff or version, or leaving the pane, asks first when a form has unsaved input.
    const openFromList = (series: TariffSeries, versionId: string, trigger?: HTMLElement) => guard.run(() => {
        returnFocusTo.current = { seriesKey: seriesKeyOf(series), versionId, trigger }
        resetEditing()
        select(series, versionId)
    })
    const closePane = () => guard.run(() => {
        resetEditing()
        if (openSeries) deselect()
    })
    // Cancel, and Escape while a form is open: back to viewing.
    const cancelEditing = () => guard.run(resetEditing)
    const escapePane = () => (editor ? cancelEditing() : closePane())

    // A change of community, permission or account drops the selection and
    // whatever is open on top of it, drafts included. The first resolved
    // scope is not a change: a link to a tariff must survive the page finding
    // out which community it is in.
    const scopeKey = `${selectedZevId ?? ''}|${readOnly}|${user?.id ?? ''}|${shellRole}`
    const lastScopeKey = useRef(scopeKey)
    useEffect(() => {
        setShowImportModal(false)
        cancelConfirmation()
        const previous = lastScopeKey.current
        lastScopeKey.current = scopeKey
        setOverviewScope(null)
        if (previous === scopeKey || previous.startsWith('|')) return
        returnFocusTo.current = null
        returnFocusAction.current = null
        allowNavigation(bypassGuard, () => setSearchParams(withParams((params) => {
            params.delete(TARIFF_PARAM)
            params.delete(VERSION_PARAM)
        }), { replace: true }))
        // eslint-disable-next-line react-hooks/exhaustive-deps -- the scope is the trigger; the rest is stable
    }, [scopeKey])

    // Back or a link changes the requested selection. A refresh can change
    // what that link resolves to without the user ever leaving the form.
    useEffect(() => {
        resetEditing()
        // eslint-disable-next-line react-hooks/exhaustive-deps -- only navigation resets the editor
    }, [tariffParam, shownVersionId])

    // A rename or a link by version leaves the old name in the URL; say the current one.
    useEffect(() => {
        if (!editor && openSeriesKey && tariffParam !== openSeriesKey) {
            setSearchParams(withParams((params) => params.set(TARIFF_PARAM, openSeriesKey)), { replace: true, state: location.state })
        }
        // eslint-disable-next-line react-hooks/exhaustive-deps -- only when the name and the link disagree
    }, [editor, openSeriesKey, tariffParam])

    // A link to a tariff that is gone (deleted here or elsewhere, or another
    // community's) opens the list, not an empty pane.
    useEffect(() => {
        if (editor === 'create' || !seriesQuery.isSuccess || seriesQuery.isFetching || !tariffParam || openSeries) return
        allowNavigation(bypassGuard, () => setSearchParams(withParams((params) => {
            params.delete(TARIFF_PARAM)
            params.delete(VERSION_PARAM)
        }), { replace: true }))
        // eslint-disable-next-line react-hooks/exhaustive-deps -- when the data has settled and the link points nowhere
    }, [editor, seriesQuery.isSuccess, seriesQuery.isFetching, tariffParam, openSeries])

    const paneOpen = openSeries !== null || editor === 'create'
    // Two panes that cannot both be useful become one: the pane, and the list
    // out of sight and out of the tab order until it is closed.
    const listHidden = paneOpen && !fitsTwoPanes

    // Where focus goes as the pane changes: to its title when it opens or a
    // save has landed; back to the control that opened a form when it is
    // cancelled; back to the opener or list when it closes.
    // Reopening a row or switching versions can change only the location key.
    useEffect(() => {
        // A deep link has no opener. Keep its initial target across changes inside the pane.
        if (selected && returnFocusTo.current?.seriesKey !== selected.seriesKey) returnFocusTo.current = selected
        if (paneOpen && focusPaneTitle.current) {
            focusPaneTitle.current = false
            returnFocusAction.current = null
            paneTitleRef.current?.focus()
            return
        }
        // The previous selection may have disappeared while creating a tariff.
        if (!paneOpen && returnFocusAction.current === 'new-tariff') returnFocusTo.current = null
        if (!paneOpen && returnFocusTo.current) {
            const { seriesKey, versionId, trigger } = returnFocusTo.current
            returnFocusTo.current = null
            returnFocusAction.current = null
            const list = listRef.current
            const row = list?.querySelector<HTMLElement>(`[data-series-key="${CSS.escape(seriesKey)}"]`)
            const timeline = trigger?.isConnected ? trigger : trigger && list?.querySelector<HTMLElement>('#tariff-timeline-title')
            const opener = timeline ?? row?.querySelector<HTMLElement>(`[data-change-key="${CSS.escape(versionId)}"]`)
                ?? row?.querySelector<HTMLElement>('.tariff-select')
            const folded = opener?.closest('details:not([open])')
            const target = folded?.querySelector('summary') ?? opener
            if (target) return returnToOpener(target, list)
            list?.focus()
            return
        }
        if (editor === null && returnFocusAction.current) {
            const control = document.querySelector<HTMLElement>(`[data-action-key="${CSS.escape(returnFocusAction.current)}"]`)
            returnFocusAction.current = null
            const target = control ?? paneTitleRef.current
            target?.focus()
        }
    }, [paneOpen, selected, editor, location.key])

    // The list comes back where the user left it.
    useLayoutEffect(() => {
        if (!listHidden && listScroll.current !== null) {
            window.scrollTo(0, listScroll.current)
            listScroll.current = null
        }
    }, [listHidden])

    // The scope is chosen at the download, not by the list: the overview
    // groups series by validity, and "all" is what also adds every
    // superseded version to the PDF.
    const overviewMutation = useMutation({
        mutationFn: downloadTariffOverview,
        onSuccess: ({ blob, filename }) => downloadBlob(blob, filename),
        onError: (error) => pushToast(formatApiError(error, t('pages.tariffs.overviewPdf.error')), 'error'),
    })

    const actions = selectedZevId && seriesQuery.data !== undefined ? (
        <div className="tariff-page-actions">
            {selectedZev?.vat_mode === 'inclusive' && (
                <p className="muted m-0">{allSeries.some(series => series.billing_mode === 'fixed_share')
                    ? t('pages.tariffs.fixedShareVat')
                    : t('pages.tariffs.vatInclusiveNotice')}</p>
            )}
            <div className="actions-row actions-row-wrap actions-row-end">
                <TariffActions
                    onOpenCreateTariff={createTariff}
                    onOpenImportModal={!readOnly ? () => setShowImportModal(true) : undefined}
                    readOnly={readOnly}
                    onDownloadOverview={(scope) => scope === 'valid'
                        ? setOverviewScope(scopeKey)
                        : overviewMutation.mutate(tariffOverviewParams(selectedZevId, scope))}
                    overviewBusy={overviewMutation.isPending}
                />
            </div>
        </div>
    ) : null

    // The form for the task in hand, and what to call it under the tariff's name.
    function renderEditor(): { label: string, content: ReactNode, version?: Pick<TariffVersion, 'valid_from' | 'valid_to'> } | null {
        const task = versions.dialog
        if (task) {
            return {
                label: t(`pages.tariffs.pane.task.${task.kind}` as Parameters<typeof t>[0]),
                version: task.source,
                content: (
                    <TariffVersionForm
                        key={`${task.kind}:${task.source.id}`}
                        dialog={task}
                        settings={settings}
                        isPending={versions.isPending}
                        error={versions.saveError}
                        onCancel={cancelEditing}
                        onDirtyChange={setFormDirty}
                        onSubmitNewVersion={versions.submitNewVersion}
                        onSubmitDuplicate={versions.submitDuplicate}
                        onSubmitRename={versions.submitRename}
                    />
                ),
            }
        }
        if (tariffFormOpen) {
            return {
                label: editingTariffId ? t('pages.tariffs.pane.task.edit') : '',
                version: editingTariff,
                content: (
                    <TariffForm
                        key={editingTariffId ?? newTariffKey}
                        initialTariff={editingTariff}
                        selectedZevId={selectedZevId || ''}
                        isPending={tariffPending}
                        error={crudSaveError}
                        bandErrors={saveBandErrors}
                        onSubmit={submitTariff}
                        onCancel={cancelEditing}
                        onDirtyChange={setFormDirty}
                    />
                ),
            }
        }
        if (periodFormOpen) {
            return {
                label: t(editingPeriodId ? 'pages.tariffs.editPeriodTitle' : 'pages.tariffs.createPeriodTitle'),
                version: tariffs.find((tariff) => tariff.id === (editingPeriod?.tariff ?? periodTariffId)),
                content: (
                    <TariffPeriodForm
                        key={editingPeriodId ?? 'new'}
                        initialPeriod={editingPeriod}
                        defaultTariffId={periodTariffId}
                        seed={periodSeed}
                        tariffs={bandableTariffs}
                        periods={periods}
                        isPending={periodPending}
                        error={crudSaveError}
                        onSubmit={submitPeriod}
                        onCancel={cancelEditing}
                        onDirtyChange={setFormDirty}
                    />
                ),
            }
        }
        return null
    }
    const editorPane = renderEditor()
    const retry = { onRetry: () => void seriesQuery.refetch(), isRetrying: seriesQuery.isFetching }
    const refreshWarning = seriesQuery.isRefetchError && (
        <Notice tone="warning" {...retry} focusRetryIfLost={seriesQuery.isPostWriteError}>
            {t(seriesQuery.isPostWriteError ? 'common.refreshAfterSaveError' : 'common.refreshError')}
        </Notice>
    )

    return (
        <div className="page-stack">
            <ScopeGuard skeleton="table">
                <PageState isLoading={seriesQuery.isLoading} isError={seriesQuery.isLoadingError} skeleton="table" {...retry}>
                    {!showImportModal && refreshWarning}
                    {actions}
                    {selectedZevId && !seriesQuery.accessDenied && <ElcomComparison zevId={selectedZevId} />}
                    {selectedZevId && (
                        <VseTariffImportModal
                            key={scopeKey}
                            isOpen={showImportModal}
                            refreshWarning={refreshWarning}
                            onClose={() => setShowImportModal(false)}
                            zevId={selectedZevId}
                            initialUrl={selectedZev?.tariff_source_url ?? ''}
                        />
                    )}
                    {selectedZevId && (
                        <OverviewDateDialog
                            key={`overview-${scopeKey}`}
                            isOpen={overviewScope === scopeKey}
                            onClose={() => setOverviewScope(null)}
                            zevId={selectedZevId}
                            savedNote={selectedZev?.tariff_overview_note ?? ''}
                            readOnly={readOnly}
                            onSubmit={(asOf) => overviewMutation.mutate(tariffOverviewParams(selectedZevId, 'valid', asOf))}
                        />
                    )}

                    <div
                        ref={splitRef}
                        className="detail-split"
                        data-layout={fitsTwoPanes ? 'wide' : 'narrow'}
                        data-pane={paneOpen ? 'open' : 'closed'}
                    >
                        <div
                            ref={listRef}
                            className="detail-split-list"
                            hidden={listHidden}
                            role="group"
                            aria-label={t('pages.tariffs.title')}
                            tabIndex={-1}
                        >
                            {tariffs.length === 0 ? (
                                <EmptyState titleKey="pages.tariffs.noTariffs" />
                            ) : (
                                <>
                                    <TariffOverview
                                        groups={overview}
                                        settings={settings}
                                        selected={selected}
                                        onOpenDetail={openFromList}
                                    />
                                    {selectedZev && (
                                        <TariffTimeline
                                            key={`${scopeKey}|${selectedZev.billing_interval}`}
                                            today={today}
                                            series={allSeries}
                                            interval={selectedZev.billing_interval}
                                            settings={settings}
                                            onOpenDetail={openFromList}
                                        />
                                    )}
                                </>
                            )}
                        </div>

                        {editor === 'create' && editorPane ? (
                            <DetailPane
                                tone="brand"
                                title={t('pages.tariffs.createTitle')}
                                onClose={escapePane}
                                titleRef={paneTitleRef}
                            >
                                <div className="detail-pane-body page-stack">{editorPane.content}</div>
                            </DetailPane>
                        ) : openSeries && (
                            <TariffDetailPane
                                series={openSeries}
                                allSeries={allSeries}
                                settings={settings}
                                shownVersionId={shownVersionId}
                                onShowVersion={(versionId) => guard.run(() => select(openSeries, versionId))}
                                onClose={escapePane}
                                onEditTariff={(version, actionKey) => beginEditing(actionKey, () => startTariffEdit(version))}
                                onOpenCreatePeriod={(versionId, actionKey, seed) => beginEditing(actionKey, () => openCreatePeriod(versionId, seed))}
                                onEditPeriod={(period, actionKey) => beginEditing(actionKey, () => startPeriodEdit(period))}
                                onDeleteVersion={confirmDeleteTariff}
                                onDeletePeriod={confirmDeletePeriod}
                                onNewVersion={(series, source) => beginEditing('new-version', () => versions.openNewVersion(series, source))}
                                onDuplicate={(series, source) => beginEditing('duplicate', () => versions.openDuplicate(series, source))}
                                onRenameSeries={(series, source) => beginEditing('rename', () => versions.openRename(series, source))}
                                readOnly={readOnly || seriesQuery.isPostWriteError}
                                titleRef={paneTitleRef}
                                editor={editorPane ?? undefined}
                            />
                        )}
                    </div>

                    {dialog && (
                        <ConfirmDialog {...dialog} isLoading={dialogLoading} onConfirm={handleConfirm} onCancel={handleCancel} />
                    )}
                </PageState>
            </ScopeGuard>
        </div>
    )
}
