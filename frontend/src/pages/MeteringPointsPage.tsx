import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { FilterSummary } from '../components/ListFilterFeedback'
import { PageHeader } from '../components/PageHeader'
import { PageState } from '../components/PageState'
import { Notice } from '../components/Notice'
import { ScopeGuard } from '../components/ScopeGuard'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { MeteringAssignmentFormModal } from '../features/meteringPoints/MeteringAssignmentFormModal'
import { MeteringDeleteDataModal } from '../features/meteringPoints/MeteringDeleteDataModal'
import { MeteringPointsEmptyState } from '../features/meteringPoints/MeteringPointsEmptyState'
import { MeteringPointsList } from '../features/meteringPoints/MeteringPointsList'
import { MeteringPointFormModal } from '../features/meteringPoints/MeteringPointFormModal'
import { BuildingFormModal } from '../features/zev/BuildingFormModal'
import { BuildingHeader } from '../features/meteringPoints/BuildingHeader'
import { MeteringPointsToolbar } from '../features/meteringPoints/MeteringPointsToolbar'
import { useMeteringPointActions } from '../features/meteringPoints/useMeteringPointActions'
import { PvPlanesDialog } from '../features/meteringPoints/PvPlanesDialog'
import { useLiveEnabled } from '../lib/live'
import { useAppSettings } from '../lib/appSettings'
import { useAuth } from '../lib/auth'
import { useManagedZev } from '../lib/managedZev'
import { useCommunityAccess, useScopeNote } from '../lib/communityAccess'
import { selectedCommunityName } from '../lib/membership'
import type { MeteringPoint } from '../types/api'

export function MeteringPointsPage() {
    const { user } = useAuth()
    const { selectedZevId, selectedZev, entries } = useManagedZev()
    const { canWriteSelectedCommunity: canWrite, isAdmin, isZevScope } = useCommunityAccess()
    const { t } = useTranslation()
    const scopeNote = useScopeNote()
    // Drafts survive a failed refresh, but never cross accounts, communities or write access.
    return (
        <div className="page-stack">
            <PageHeader
                eyebrow={selectedCommunityName({ selectedZev, entries, selectedZevId })}
                communitySwitch
                scopeNote={scopeNote}
                title={t('pages.meteringPoints.title')}
                description={t(isZevScope ? 'pages.meteringPoints.adminDescription' : 'pages.meteringPoints.participantDescription')}
            />
            <ScopeGuard>
                <MeteringPointsView
                    key={`${user?.id}:${selectedZevId}:${canWrite}:${isAdmin}`}
                    canWrite={canWrite}
                    canDeleteData={isAdmin}
                />
            </ScopeGuard>
        </div>
    )
}

function MeteringPointsView({ canWrite, canDeleteData }: { canWrite: boolean; canDeleteData: boolean }) {
    const { selectedZevId } = useManagedZev()
    const { settings } = useAppSettings()
    const { t } = useTranslation()
    const { isZevScope: isManagedScope } = useCommunityAccess()
    const canCreate = isManagedScope && canWrite
    // The roof planes of a plant are for the forecast, which exists while the live view is on.
    const liveOn = useLiveEnabled({ enabled: isManagedScope }).data === true
    const [planesPoint, setPlanesPoint] = useState<MeteringPoint | null>(null)
    const searchRef = useRef<HTMLInputElement>(null)

    const {
        meteringPointsQuery,
        dataQualityQuery,
        assignmentsQuery,
        scope,
        saveMpMutation,
        deleteMpMutation,
        saveAssignMutation,
        deleteAssignMutation,
        deleteMeteringDataMutation,
        mpForm,
        setMpForm,
        mpFieldErrors,
        editingMpId,
        showMpModal,
        assignForm,
        setAssignForm,
        editingAssignId,
        initialAssignForm,
        assignError,
        participantsQuery,
        openEndedAssignment,
        showDeleteDataModal,
        deleteDataTarget,
        deleteDataMode,
        setDeleteDataMode,
        deleteDataFrom,
        setDeleteDataFrom,
        deleteDataTo,
        setDeleteDataTo,
        searchTerm,
        setSearchTerm,
        view,
        setView,
        typeFilter,
        setTypeFilter,
        buildingFilter,
        setBuildingFilter,
        sort,
        setSort,
        buildings,
        landownersOf,
        editingBuilding,
        showBuildingModal,
        openCreateBuildingModal,
        openEditBuildingModal,
        closeBuildingModal,
        saveBuildingMutation,
        submitBuilding,
        deleteBuildingMutation,
        confirmDeleteBuilding,
        openCreateMpModalInBuilding,
        clearFilters,
        showSearchMatches,
        openCreateMpModal,
        openEditMpModal,
        closeMpModal,
        submitMpForm,
        openCreateAssignModal,
        openEditAssignModal,
        closeAssignModal,
        submitAssignForm,
        openDeleteDataModal,
        closeDeleteDataModal,
        submitDeleteData,
        participantNameById,
        assignParticipants,
        filteredAssignmentsByMeteringPoint,
        meteringPoints,
        groups,
        bulk,
        inventoryExport,
        scopedMeteringPoints,
        activeCount,
        inactiveCount,
        unassignedCount,
        needsAttentionCount,
        hasFilters,
        meteringPointHealthById,
        meteringPointHolderLessById,
        dialog,
        confirm,
        dialogLoading,
        handleConfirm,
        handleCancel,
    } = useMeteringPointActions({
        selectedZevId,
        isManagedScope,
        canWrite,
        canDeleteData,
    })

    // An empty building still shows its header, so the page is not "empty".
    const hasGroups = !!groups && groups.length > 0
    const hasInventory = scopedMeteringPoints.length > 0

    function resetFilters() {
        clearFilters()
        // A bookmarked filter can be active even before the first meter exists.
        const target = searchRef.current ?? document.getElementById('main-content')
        target?.focus()
    }

    const typeCounts: Partial<Record<MeteringPoint['meter_type'], number>> = {}
    for (const point of scopedMeteringPoints) typeCounts[point.meter_type] = (typeCounts[point.meter_type] ?? 0) + 1

    return (
        <>
            {meteringPointsQuery.isError && meteringPointsQuery.data !== undefined && (
                <Notice tone="warning" onRetry={() => void meteringPointsQuery.refetch()} isRetrying={meteringPointsQuery.isFetching}>
                    {t('pages.meteringPoints.loadFailed')}
                </Notice>
            )}
            <PageState
                isLoading={meteringPointsQuery.isLoading}
                isError={meteringPointsQuery.isError && meteringPointsQuery.data === undefined}
                skeleton="cardList"
                error={t('pages.meteringPoints.loadFailed')}
                onRetry={() => void meteringPointsQuery.refetch()}
                isRetrying={meteringPointsQuery.isFetching}
            >
                {dataQualityQuery.isError ? (
                    <Notice tone="warning" onRetry={() => void dataQualityQuery.refetch()} isRetrying={dataQualityQuery.isFetching}>
                        {t('pages.meteringPoints.qualityLoadFailed')}
                    </Notice>
                ) : scopedMeteringPoints.some(point => meteringPointHealthById.get(point.id) === 'unknown') && (
                    <p className="muted" role="status">{t(dataQualityQuery.isFetching ? 'pages.meteringPoints.qualityLoading' : 'pages.meteringPoints.qualityIncomplete')}</p>
                )}
                {isManagedScope && (assignmentsQuery.isError ? (
                    <Notice tone="warning" onRetry={() => void assignmentsQuery.refetch()} isRetrying={assignmentsQuery.isFetching}>
                        {t('pages.meteringPoints.assignmentsLoadFailed')}
                    </Notice>
                ) : assignmentsQuery.data === undefined && (
                    <p className="muted" role="status">{t('pages.meteringPoints.assignmentsLoading')}</p>
                ))}
                {(hasInventory || (hasGroups && canCreate)) && <MeteringPointsToolbar
                    isManagedScope={isManagedScope}
                    canCreate={canCreate}
                    totalCount={scopedMeteringPoints.length}
                    filteredCount={meteringPoints.length}
                    activeCount={activeCount}
                    inactiveCount={inactiveCount}
                    unassignedCount={unassignedCount}
                    needsAttentionCount={needsAttentionCount}
                    searchTerm={searchTerm}
                    searchRef={searchRef}
                    view={view}
                    sort={sort}
                    typeFilter={typeFilter}
                    typeCounts={typeCounts}
                    buildings={buildings}
                    buildingFilter={buildingFilter}
                    onChangeBuildingFilter={setBuildingFilter}
                    onChangeSearchTerm={setSearchTerm}
                    onChangeView={setView}
                    onChangeSort={setSort}
                    onChangeTypeFilter={setTypeFilter}
                    onOpenCreateModal={openCreateMpModal}
                    onOpenCreateBuildingModal={openCreateBuildingModal}
                    bulk={bulk}
                    inventoryExport={inventoryExport}
                />}
                {isManagedScope && (
                    <BuildingFormModal
                        isOpen={showBuildingModal}
                        zevId={selectedZevId ?? ''}
                        building={editingBuilding}
                        isPending={saveBuildingMutation.isPending}
                        onClose={closeBuildingModal}
                        onSubmit={submitBuilding}
                    />
                )}
                <MeteringPointFormModal
                    isOpen={showMpModal}
                    title={editingMpId ? t('pages.meteringPoints.editTitle') : t('pages.meteringPoints.createTitle')}
                    submitLabel={editingMpId ? t('pages.meteringPoints.saveChanges') : t('pages.meteringPoints.createButton')}
                    form={mpForm}
                    fieldErrors={mpFieldErrors}
                    historyProtected={meteringPointsQuery.data?.find((point) => point.id === editingMpId)?.history_protected}
                    isPending={saveMpMutation.isPending}
                    onClose={closeMpModal}
                    onSubmit={submitMpForm}
                    setForm={setMpForm}
                    buildings={buildings}
                />
                {initialAssignForm && <MeteringAssignmentFormModal
                    initial={initialAssignForm}
                    editing={!!editingAssignId}
                    error={assignError}
                    title={editingAssignId ? t('pages.meteringPoints.editAssignTitle') : t('pages.meteringPoints.assignTitle')}
                    form={assignForm}
                    participants={assignParticipants}
                    isPending={saveAssignMutation.isPending}
                    participantsQuery={participantsQuery}
                    onEditOpenEnded={openEndedAssignment ? () => openEditAssignModal(openEndedAssignment) : undefined}
                    onClose={closeAssignModal}
                    onSubmit={submitAssignForm}
                    setForm={setAssignForm}
                    submitLabel={editingAssignId ? t('pages.meteringPoints.saveAssignment') : t('pages.meteringPoints.assignParticipant')}
                />}

                {hasInventory && (
                    <FilterSummary
                        countKey="pages.meteringPoints.filteredCount"
                        shown={hasFilters ? meteringPoints.length : null}
                        total={scopedMeteringPoints.length}
                        clearLabelKey="pages.meteringPoints.filters.clear"
                        onClear={resetFilters}
                    />
                )}
                {meteringPoints.length === 0 && !hasGroups ? (
                    <MeteringPointsEmptyState
                        canCreate={canCreate}
                        hasFilters={hasFilters}
                        hasInventory={hasInventory}
                        onOpenCreateModal={openCreateMpModal}
                        onOpenCreateBuildingModal={openCreateBuildingModal}
                        onClearFilters={resetFilters}
                        onShowMatches={showSearchMatches && (() => {
                            showSearchMatches()
                            searchRef.current?.focus()
                        })}
                    />
                ) : (
                    <MeteringPointsList
                        settings={settings}
                        meteringPoints={meteringPoints}
                        selection={bulk?.selecting ? bulk : undefined}
                        sort={sort}
                        onChangeSort={setSort}
                        assignmentsAvailable={assignmentsQuery.data !== undefined}
                        assignmentsByMeteringPoint={filteredAssignmentsByMeteringPoint}
                        participantNameById={participantNameById}
                        healthByMeteringPoint={meteringPointHealthById}
                        holderLessByMeteringPoint={meteringPointHolderLessById}
                        isManagedScope={isManagedScope}
                        groups={groups}
                        renderGroupHeader={(group) => (
                            <BuildingHeader
                                building={group.building}
                                landowners={landownersOf(group.building)}
                                canManage={canWrite}
                                deletePending={deleteBuildingMutation.isPending}
                                onEdit={openEditBuildingModal}
                                onDelete={confirmDeleteBuilding}
                                onAddMeteringPoint={(building) => openCreateMpModalInBuilding(building.id)}
                            />
                        )}
                        readOnly={!canWrite}
                        canDeleteData={canDeleteData}
                        deleteMeteringPointPending={deleteMpMutation.isPending}
                        deleteAssignmentPending={deleteAssignMutation.isPending}
                        dialogLoading={dialogLoading}
                        confirm={confirm}
                        onOpenCreateAssignModal={openCreateAssignModal}
                        onOpenEditMeteringPoint={openEditMpModal}
                        onOpenDeleteDataModal={openDeleteDataModal}
                        onOpenEditAssignment={openEditAssignModal}
                        onDeleteMeteringPoint={(id) => deleteMpMutation.mutate({ id, scope })}
                        onDeleteAssignment={(id) => deleteAssignMutation.mutate({ id, scope })}
                        onOpenPlanes={liveOn ? setPlanesPoint : undefined}
                    />
                )}

                <MeteringDeleteDataModal
                    settings={settings}
                    isOpen={showDeleteDataModal}
                    meterId={deleteDataTarget?.meter_id}
                    mode={deleteDataMode}
                    dateFrom={deleteDataFrom}
                    dateTo={deleteDataTo}
                    isPending={deleteMeteringDataMutation.isPending}
                    onClose={closeDeleteDataModal}
                    onConfirm={submitDeleteData}
                    onChangeMode={setDeleteDataMode}
                    onChangeRange={(nextFrom, nextTo) => {
                        setDeleteDataFrom(nextFrom)
                        setDeleteDataTo(nextTo)
                    }}
                />

                {planesPoint && (
                    <PvPlanesDialog
                        point={planesPoint}
                        canWrite={canWrite}
                        building={buildings.find((building) => building.id === planesPoint.building)}
                        onEditBuilding={(building) => {
                            setPlanesPoint(null)
                            openEditBuildingModal(building)
                        }}
                        onClose={() => setPlanesPoint(null)}
                    />
                )}

                {dialog && (
                    <ConfirmDialog {...dialog} isLoading={dialogLoading} onConfirm={handleConfirm} onCancel={handleCancel} />
                )}
            </PageState>
        </>
    )
}
