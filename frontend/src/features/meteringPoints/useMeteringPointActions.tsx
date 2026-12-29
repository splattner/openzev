import { onlineManager, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useConfirmDialog, consumeReportedError } from '../../components/ConfirmDialog'
import {
    createBuilding,
    createMeteringPoint,
    createMeteringPointAssignment,
    deleteBuilding,
    deleteMeteringPoint,
    deleteMeteringPointReadings,
    deleteMeteringPointAssignment,
    fetchBuildings,
    fetchMeteringPointAssignments,
    fetchMeteringPoints,
    fetchPartyRoles,
    fetchParticipants,
    updateBuilding,
    updateMeteringPoint,
    updateMeteringPointAssignment,
} from '../../lib/api/zev'
import { apiErrorPayload, formatApiError } from '../../lib/api/errors'
import { fetchMeteringDataQualityStatus } from '../../lib/api/metering'
import { queryKeys } from '../../lib/api/queryKeys'
import { invalidateReadingQueries } from '../../lib/api/invalidateReadingQueries'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { useBusinessDate } from '../../lib/useBusinessDate'
import { isAssignmentCurrent, METERING_POINT_FILTER_KEYS } from '../../lib/meteringPoints'
import { formatParticipantName } from '../../lib/participantFormat'
import { roleActiveOn } from '../../lib/partyRoles'
import { createSearch } from '../../lib/search'
import { useToast } from '../../lib/toast'
import { useAuth } from '../../lib/auth'
import { usePageNavigation } from '../../lib/usePageNavigation'
import { useWriteScope } from '../../lib/useWriteScope'
import { useMeteringPointExport } from './useMeteringPointExport'
import { useMeteringPointBulk } from './useMeteringPointBulk'
import {
    assignmentChanges,
    defaultAssignmentForm,
    defaultMeteringPointForm,
    getMeteringPointHealth,
    getMeteringPointHealthWindow,
    nextAssignmentStart,
    groupMeteringPointsByBuilding,
    isMeteringPointHolderLess,
    meteringPointFieldErrors,
    meteringPointNeedsAttention,
    METERING_POINT_SORT_KEY,
    readMeteringPointBuildingFilter,
    readMeteringPointSort,
    readMeteringPointTypeFilter,
    readMeteringPointView,
    sortMeteringPoints,
    toMeteringPointPayload,
    type MeteringPointBuildingFilter,
    type MeteringPointHealth,
    type MeteringPointSort,
    type MeteringPointTypeFilter,
    type MeteringPointView,
} from './useMeteringPointForms'
import type {
    Building,
    BuildingInput,
    MeteringPoint,
    MeteringPointAssignment,
    MeteringPointAssignmentInput,
    MeteringPointDataQuality,
    MeteringPointInput,
} from '../../types/api'

export function getScopedAndFilteredMeteringPoints(
    points: MeteringPoint[],
    {
        selectedZevId,
        isManagedScope,
        searchTerm,
        view = 'all',
        needsAttentionByMeteringPoint,
        typeFilter,
        buildingFilter = 'all',
        isAssignedByMeteringPoint,
        participantNamesByMeteringPoint,
    }: {
        selectedZevId: string | null
        isManagedScope: boolean
        searchTerm: string
        view?: MeteringPointView
        needsAttentionByMeteringPoint: Map<string, boolean>
        typeFilter: MeteringPointTypeFilter
        /** `'all'`, or a building id (#890). */
        buildingFilter?: MeteringPointBuildingFilter
        /** Only consulted for the `'unassigned'` view; a missing entry means assignment status is unavailable. */
        isAssignedByMeteringPoint?: Map<string, boolean>
        /** Space-joined names of every participant ever assigned to the meter, so search can match "which meter is Anna's?". */
        participantNamesByMeteringPoint?: Map<string, string>
    },
) {
    const scopedMeteringPoints = points.filter(
        (point) => !isManagedScope || point.zev === selectedZevId,
    )

    const search = createSearch(searchTerm)
    const searchMatches = search.text ? scopedMeteringPoints.filter(point => search.matches(
        point.meter_id,
        point.secondary_meter_id,
        point.location_description,
        point.building_name,
        participantNamesByMeteringPoint?.get(point.id),
    )) : scopedMeteringPoints
    const meteringPoints = searchMatches.filter((point) => {
        const matchesView = view === 'all'
            || (view === 'active' && point.is_active)
            || (view === 'inactive' && !point.is_active)
            || (view === 'unassigned' && isAssignedByMeteringPoint?.get(point.id) === false)
            || (view === 'attention' && !!needsAttentionByMeteringPoint.get(point.id))
        const matchesType = typeFilter === 'all' || point.meter_type === typeFilter
        const matchesBuilding = buildingFilter === 'all' || point.building === buildingFilter

        return matchesView && matchesType && matchesBuilding
    })

    const hasHiddenMatches = !!search.text && searchMatches.length > 0 && meteringPoints.length === 0
    return { scopedMeteringPoints, meteringPoints, hasHiddenMatches, hasSearch: !!search.text }
}

export type MeteringPointCounts = {
    activeCount: number
    inactiveCount: number
    /** Meters with a holder *today* — an assignment that already ended (or has yet to start) does not count. */
    assignedCount: number
    unassignedCount: number
    needsAttentionCount: number
}

export function getMeteringPointCounts(
    scopedMeteringPoints: MeteringPoint[],
    assignmentsByMeteringPoint: Map<string, MeteringPointAssignment[]> | undefined,
    todayIso: string,
    needsAttentionByMeteringPoint: Map<string, boolean>,
): MeteringPointCounts {
    const activeCount = scopedMeteringPoints.filter((point) => point.is_active).length
    const inactiveCount = scopedMeteringPoints.length - activeCount
    const assignedCount = scopedMeteringPoints.filter((point) =>
        (assignmentsByMeteringPoint?.get(point.id) ?? []).some((assignment) => isAssignmentCurrent(assignment, todayIso)),
    ).length

    const needsAttentionCount = scopedMeteringPoints.filter((point) => needsAttentionByMeteringPoint.get(point.id)).length

    const unassignedCount = assignmentsByMeteringPoint === undefined ? 0 : scopedMeteringPoints.length - assignedCount
    return { activeCount, inactiveCount, assignedCount, unassignedCount, needsAttentionCount }
}

export function useMeteringPointActions({
    selectedZevId,
    isManagedScope,
    canWrite,
    canDeleteData,
}: {
    selectedZevId: string | null
    isManagedScope: boolean
    canWrite: boolean
    canDeleteData: boolean
}) {
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { settings } = useAppSettings()
    const { t, i18n } = useTranslation()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()

    const { user } = useAuth()
    const writeScope = useWriteScope({ selectedZevId, canWrite, accountId: user?.id }, t('common.error'))
    const { scope, isCurrent, assertWritable } = writeScope

    function ownsCurrentSession(submittedScope: { selectedZevId: string | null }) {
        // AuthProvider clears the mutation cache on account/session changes.
        // Community switches and ordinary navigation leave this operation there.
        return queryClient.getMutationCache().getAll().some(mutation => mutation.state.context === submittedScope)
    }

    function requireWriteAccess(submittingScope: typeof scope) {
        assertWritable(submittingScope, isManagedScope)
    }

    const todayIso = useBusinessDate()

    const [mpForm, setMpFormState] = useState<MeteringPointInput>(defaultMeteringPointForm())
    const [editingMpId, setEditingMpId] = useState<string | null>(null)
    const [showMpModal, setShowMpModal] = useState(false)
    // A callback from an older form must not reset a newly opened or edited one.
    const mpFormGeneration = useRef(0)
    const [mpFieldErrors, setMpFieldErrors] = useState<Record<string, string>>({})
    function setMpForm(update: React.SetStateAction<MeteringPointInput>) {
        mpFormGeneration.current += 1
        setMpFormState(update)
        setMpFieldErrors({})
    }

    const [assignForm, setAssignForm] = useState<MeteringPointAssignmentInput>(defaultAssignmentForm())
    const [assignDraft, setAssignDraft] = useState<{
        initial: MeteringPointAssignmentInput
        original?: MeteringPointAssignment
    } | null>(null)
    const [assignError, setAssignError] = useState('')
    const editingAssignId = assignDraft?.original?.id

    const [showDeleteDataModal, setShowDeleteDataModal] = useState(false)
    const [deleteDataTarget, setDeleteDataTarget] = useState<MeteringPoint | null>(null)
    const [deleteDataMode, setDeleteDataMode] = useState<'all' | 'range'>('all')
    const [deleteDataFrom, setDeleteDataFrom] = useState('')
    const [deleteDataTo, setDeleteDataTo] = useState('')

    // The URL is the source of truth, including same-page and back/forward navigation.
    const { searchParams, updateParams } = usePageNavigation()
    const FILTER = METERING_POINT_FILTER_KEYS
    const searchTerm = searchParams.get(FILTER.search) ?? ''
    const view = readMeteringPointView(searchParams.get(FILTER.view))
    const typeFilter = readMeteringPointTypeFilter(searchParams.get(FILTER.type))
    const buildingFilter = readMeteringPointBuildingFilter(searchParams.get(FILTER.building))
    const sort = readMeteringPointSort(searchParams.get(METERING_POINT_SORT_KEY))

    function writeFilterParam(key: string, value: string, isDefault: boolean) {
        updateParams(params => {
            if (key !== METERING_POINT_SORT_KEY) params.delete('history')
            if (isDefault) params.delete(key)
            else params.set(key, value)
        })
    }

    function setSearchTerm(value: string) {
        writeFilterParam(FILTER.search, value, value === '')
    }
    function setView(value: MeteringPointView) {
        writeFilterParam(FILTER.view, value, value === 'all')
    }
    function setTypeFilter(value: MeteringPointTypeFilter) {
        writeFilterParam(FILTER.type, value, value === 'all')
    }

    function setBuildingFilter(value: MeteringPointBuildingFilter) {
        writeFilterParam(FILTER.building, value, value === 'all')
    }
    function setSort(value: MeteringPointSort) {
        // Keep an explicit ID choice selected after a reload.
        writeFilterParam(METERING_POINT_SORT_KEY, value, false)
    }

    function clearFilters() {
        updateParams(params => Object.values(FILTER).forEach(key => params.delete(key)))
    }

    function showSearchMatches() {
        updateParams(params => {
            params.delete(FILTER.view)
            params.delete(FILTER.type)
            params.delete(FILTER.building)
        })
    }

    const participantsQuery = useQuery({
        queryKey: queryKeys.zev.participants(selectedZevId || undefined),
        queryFn: () => fetchParticipants(selectedZevId || ''),
        enabled: isManagedScope && !!selectedZevId,
    })
    // The building select and filter only exist for a ZEV with several (#890).
    const buildingsQuery = useQuery({
        queryKey: queryKeys.zev.buildings(selectedZevId || ''),
        queryFn: () => fetchBuildings(selectedZevId || ''),
        enabled: isManagedScope && !!selectedZevId,
    })
    const buildings = buildingsQuery.data ?? []
    // Which landowners own which building (their role row names it).
    const partyRolesQuery = useQuery({
        queryKey: queryKeys.zev.partyRoles(selectedZevId || '', false),
        queryFn: () => fetchPartyRoles(selectedZevId || ''),
        enabled: isManagedScope && !!selectedZevId,
    })
    const landownersOf = (building: Building): string[] => [
        ...new Set(
            (partyRolesQuery.data ?? [])
                .filter((row) => row.role === 'landowner' && row.building === building.id
                    && roleActiveOn(row, todayIso))
                .map((row) => row.party_display_name),
        ),
    ]

    const [editingBuilding, setEditingBuilding] = useState<Building | null>(null)
    const [showBuildingModal, setShowBuildingModal] = useState(false)
    function openCreateBuildingModal() {
        if (!isCurrent(scope) || !canWrite) return
        setEditingBuilding(null)
        setShowBuildingModal(true)
    }
    function openEditBuildingModal(building: Building) {
        if (!isCurrent(scope) || !canWrite) return
        setEditingBuilding(building)
        setShowBuildingModal(true)
    }
    function closeBuildingModal() {
        setShowBuildingModal(false)
        setEditingBuilding(null)
    }
    function afterBuildingChange(zevId: string | null) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.zev.buildings(zevId || '') })
        void queryClient.invalidateQueries({ queryKey: ['zev', 'partyRoles'] })
        void queryClient.invalidateQueries({ queryKey: queryKeys.metering.points(zevId || undefined) })
    }
    const saveBuildingMutation = useMutation({
        mutationFn: ({ id, input, scope: submittingScope }: { id?: string; input: BuildingInput; scope: typeof scope }) => {
            requireWriteAccess(submittingScope)
            return id ? updateBuilding(id, input) : createBuilding({ ...input, zev: submittingScope.selectedZevId || '' })
        },
        onMutate: (variables) => ({ selectedZevId: variables.scope.selectedZevId, scope: variables.scope }),
        onSuccess: (_, _variables, submittedScope) => {
            if (!ownsCurrentSession(submittedScope)) return
            afterBuildingChange(submittedScope.selectedZevId)
            if (!isCurrent(submittedScope.scope)) return
            closeBuildingModal()
            pushToast(t('pages.meteringPoints.buildings.saved'), 'success')
        },
        onError: (error, variables) => {
            if (isCurrent(variables.scope) && variables.scope.canWrite) pushToast(formatApiError(error, t('pages.meteringPoints.buildings.saveFailed')), 'error')
        },
    })
    function submitBuilding(input: BuildingInput) {
        saveBuildingMutation.mutate({ id: editingBuilding?.id, input, scope })
    }
    const deleteBuildingMutation = useMutation({
        mutationFn: ({ id, scope: submittingScope }: { id: string; scope: typeof scope }) => {
            requireWriteAccess(submittingScope)
            return deleteBuilding(id)
        },
        onMutate: (variables) => ({ selectedZevId: variables.scope.selectedZevId, scope: variables.scope }),
        onSuccess: (_, _variables, submittedScope) => {
            if (!ownsCurrentSession(submittedScope)) return
            afterBuildingChange(submittedScope.selectedZevId)
            if (!isCurrent(submittedScope.scope)) return
            pushToast(t('pages.meteringPoints.buildings.deleted'), 'success')
        },
        onError: (error, variables) => {
            if (isCurrent(variables.scope) && variables.scope.canWrite) pushToast(formatApiError(error, t('pages.meteringPoints.buildings.saveFailed')), 'error')
        },
    })
    function confirmDeleteBuilding(building: Building) {
        const submittingScope = scope
        confirm({
            title: t('pages.meteringPoints.buildings.deleteTitle'),
            message: t('pages.meteringPoints.buildings.deleteMessage', { name: building.name }),
            confirmText: t('common.delete'),
            isDangerous: true,
            onConfirm: () => consumeReportedError(deleteBuildingMutation.mutateAsync({ id: building.id, scope: submittingScope })),
        })
    }
    const meteringPointsQuery = useQuery({
        queryKey: queryKeys.metering.points(selectedZevId || undefined),
        queryFn: () => fetchMeteringPoints(selectedZevId || undefined),
        enabled: !isManagedScope || !!selectedZevId,
    })
    const assignmentsKey = queryKeys.metering.pointAssignments({ zev_id: selectedZevId || '' })
    const assignmentsQuery = useQuery({
        queryKey: assignmentsKey,
        queryFn: () => fetchMeteringPointAssignments({ zev_id: selectedZevId || '' }),
        enabled: isManagedScope && !!selectedZevId,
    })
    const assignmentsAvailable = assignmentsQuery.data !== undefined
    // Not role-gated: the endpoint scopes readings to what the caller may
    // see (a participant's own assigned meters), so the health indicator
    // stays accurate for every role instead of being hidden for some (#623).
    const healthWindow = getMeteringPointHealthWindow(todayIso)
    const dataQualityQuery = useQuery({
        queryKey: queryKeys.metering.qualityStatus(
            healthWindow.from,
            healthWindow.to,
            isManagedScope ? (selectedZevId || undefined) : undefined,
            undefined,
        ),
        queryFn: () =>
            fetchMeteringDataQualityStatus({
                dateFrom: healthWindow.from,
                dateTo: healthWindow.to,
                zevId: isManagedScope ? (selectedZevId || undefined) : undefined,
            }),
        enabled: !isManagedScope || !!selectedZevId,
    })

    const saveMpMutation = useMutation({
        mutationFn: ({ id, payload, scope: submittingScope }: { id?: string; payload: MeteringPointInput; scope: typeof scope }) => {
            requireWriteAccess(submittingScope)
            return id ? updateMeteringPoint(id, payload) : createMeteringPoint(payload)
        },
        onMutate: (variables) => ({ selectedZevId: variables.scope.selectedZevId, scope: variables.scope, generation: mpFormGeneration.current }),
        onSuccess: (_, variables, submittedScope) => {
            if (!ownsCurrentSession(submittedScope)) return
            void queryClient.invalidateQueries({ queryKey: queryKeys.metering.points(submittedScope.selectedZevId || undefined) })
            if (submittedScope.selectedZevId) {
                void queryClient.invalidateQueries({ queryKey: queryKeys.metering.gridBalance(submittedScope.selectedZevId) })
            }
            // A building's metering-point count (and whether it can be deleted) follows its points.
            void queryClient.invalidateQueries({ queryKey: queryKeys.zev.buildings(submittedScope.selectedZevId || '') })
            if (!isCurrent(submittedScope.scope) || submittedScope.generation !== mpFormGeneration.current) return
            closeMpModal()
            pushToast(
                variables.id ? t('pages.meteringPoints.messages.updated') : t('pages.meteringPoints.messages.created'),
                'success',
            )
        },
        onError: (error, variables, submittedScope) => {
            if (isCurrent(variables.scope) && variables.scope.canWrite && submittedScope?.generation === mpFormGeneration.current) {
                const fields = meteringPointFieldErrors(error)
                if (apiErrorPayload(error)?.code === 'boundary_reset_profile') {
                    fields.gridBalance = t('pages.gridBalance.resetProfile')
                }
                setMpFieldErrors(fields)
                // Field-keyed collisions already render under their field;
                // only toast when there is nothing field-specific to show.
                if (Object.keys(fields).length === 0) pushToast(formatApiError(error, t('pages.meteringPoints.messages.saveFailed')), 'error')
            }
        },
    })

    const deleteMpMutation = useMutation({
        mutationFn: ({ id, scope: submittingScope }: { id: string; scope: typeof scope }) => {
            requireWriteAccess(submittingScope)
            return deleteMeteringPoint(id)
        },
        onMutate: (variables) => ({ selectedZevId: variables.scope.selectedZevId, scope: variables.scope }),
        onSuccess: (_, _variables, submittedScope) => {
            if (!ownsCurrentSession(submittedScope)) return
            // Deleting a metering point cascades to its readings and assignment
            // history (MeterReading/MeteringPointAssignment both CASCADE on
            // metering_point), so every reading-derived view is stale too —
            // invalidate the whole metering namespace rather than enumerating keys.
            void queryClient.invalidateQueries({ queryKey: ['metering'] })
            void queryClient.invalidateQueries({ queryKey: queryKeys.zev.buildings(submittedScope.selectedZevId || '') })
            if (!isCurrent(submittedScope.scope)) return
            pushToast(t('pages.meteringPoints.messages.deleted'), 'success')
        },
        onError: (error, variables) => {
            if (isCurrent(variables.scope) && variables.scope.canWrite) pushToast(formatApiError(error, t('pages.meteringPoints.messages.deleteFailed')), 'error')
        },
    })

    function refreshAfterAssignmentWrite(zevId: string | null) {
        // The community's list and the one of the metering point's own page.
        void queryClient.invalidateQueries({ queryKey: queryKeys.metering.pointAssignmentsRoot })
        void queryClient.invalidateQueries({ queryKey: queryKeys.metering.points(zevId || undefined) })
        // Participants derive has_metering_point_assignment / metering_points
        // from these rows, so their readiness state changes too.
        void queryClient.invalidateQueries({ queryKey: queryKeys.zev.participants(zevId || undefined) })
        // The map lists each building's current participants.
        void queryClient.invalidateQueries({ queryKey: queryKeys.zev.buildings(zevId || '') })
    }

    const saveAssignMutation = useMutation({
        mutationFn: ({ original, payload, scope: submittingScope }: {
            original?: MeteringPointAssignment
            payload: MeteringPointAssignmentInput
            scope: typeof scope
        }) => {
            requireWriteAccess(submittingScope)
            return original
                ? updateMeteringPointAssignment(original.id, assignmentChanges(original, payload))
                : createMeteringPointAssignment(payload)
        },
        onMutate: (variables) => ({ selectedZevId: variables.scope.selectedZevId, scope: variables.scope }),
        onSuccess: (saved, variables, submittedScope) => {
            if (!ownsCurrentSession(submittedScope)) return
            // A successor can be opened before the list refetch finishes.
            queryClient.setQueryData<MeteringPointAssignment[]>(
                queryKeys.metering.pointAssignments({ zev_id: submittedScope.selectedZevId || '' }),
                rows => rows && [...rows.filter(row => row.id !== saved.id), saved],
            )
            refreshAfterAssignmentWrite(submittedScope.selectedZevId)
            if (!isCurrent(submittedScope.scope)) return
            closeAssignModal()
            pushToast(
                variables.original
                    ? t('pages.meteringPoints.messages.assignmentUpdated')
                    : t('pages.meteringPoints.messages.assignmentCreated'),
                'success',
            )
        },
        onError: (error, variables) => {
            if (isCurrent(variables.scope) && variables.scope.canWrite) setAssignError(formatApiError(error, t('pages.meteringPoints.messages.assignmentSaveFailed')))
        },
    })

    const deleteAssignMutation = useMutation({
        mutationFn: ({ id, scope: submittingScope }: { id: string; scope: typeof scope }) => {
            requireWriteAccess(submittingScope)
            return deleteMeteringPointAssignment(id)
        },
        onMutate: (variables) => ({ selectedZevId: variables.scope.selectedZevId, scope: variables.scope }),
        onSuccess: (_, _variables, submittedScope) => {
            if (!ownsCurrentSession(submittedScope)) return
            refreshAfterAssignmentWrite(submittedScope.selectedZevId)
            if (!isCurrent(submittedScope.scope)) return
            pushToast(t('pages.meteringPoints.messages.assignmentRemoved'), 'success')
        },
        onError: (error, variables) => {
            if (isCurrent(variables.scope) && variables.scope.canWrite) pushToast(formatApiError(error, t('pages.meteringPoints.messages.assignmentRemoveFailed')), 'error')
        },
    })

    const deleteMeteringDataMutation = useMutation({
        mutationFn: ({
            meteringPointId,
            payload,
            scope: submittingScope,
        }: {
            meteringPointId: string
            scope: typeof scope
            payload: { delete_all: boolean; date_from?: string; date_to?: string }
        }) => {
            requireWriteAccess(submittingScope)
            if (!canDeleteData) throw new Error(t('common.error'))
            return deleteMeteringPointReadings(meteringPointId, payload)
        },
        onMutate: (variables) => ({ selectedZevId: variables.scope.selectedZevId, scope: variables.scope }),
        onSuccess: (result, _variables, submittedScope) => {
            if (!ownsCurrentSession(submittedScope)) return
            // Deleted readings affect every reading-derived view (chart, raw
            // data, dashboard summary, data-quality status).
            invalidateReadingQueries(queryClient)
            if (!isCurrent(submittedScope.scope)) return
            pushToast(t('pages.meteringPoints.deleteData.success', { count: result.deleted_readings, held: result.deleted_quarantined_readings }), 'success')
            closeDeleteDataModal()
        },
        onError: (error, variables) => {
            if (isCurrent(variables.scope) && variables.scope.canWrite) pushToast(formatApiError(error, t('pages.meteringPoints.deleteData.failed')), 'error')
        },
    })

    const assignmentsByMeteringPoint = useMemo(() => {
        const map = new Map<string, MeteringPointAssignment[]>()
        for (const a of assignmentsQuery.data ?? []) {
            const list = map.get(a.metering_point) ?? []
            list.push(a)
            map.set(a.metering_point, list)
        }
        return map
    }, [assignmentsQuery.data])

    function openCreateMpModal() {
        if (!isCurrent(scope) || !canWrite) return
        setEditingMpId(null)
        setMpForm((previous) => ({
            ...defaultMeteringPointForm(),
            zev: isManagedScope ? (selectedZevId || '') : previous.zev,
        }))
        setShowMpModal(true)
    }

    /** "Add metering point" from a building's header: that building is preselected. */
    function openCreateMpModalInBuilding(buildingId: string) {
        if (!isCurrent(scope) || !canWrite) return
        setEditingMpId(null)
        setMpForm({ ...defaultMeteringPointForm(), zev: selectedZevId || '', building: buildingId })
        setShowMpModal(true)
    }

    function openEditMpModal(point: MeteringPoint) {
        if (!isCurrent(scope) || !canWrite) return
        mpFormGeneration.current += 1
        setEditingMpId(point.id)
        setMpFormState({
            zev: point.zev,
            meter_id: point.meter_id,
            secondary_meter_id: point.secondary_meter_id ?? '',
            meter_type: point.meter_type,
            is_active: point.is_active,
            location_description: point.location_description ?? '',
            has_behind_meter_generation: point.has_behind_meter_generation,
            building: point.building,
        })
        setMpFieldErrors({})
        setShowMpModal(true)
    }

    function closeMpModal() {
        mpFormGeneration.current += 1
        setShowMpModal(false)
        setEditingMpId(null)
        setMpFormState(defaultMeteringPointForm())
        setMpFieldErrors({})
    }

    function submitMpForm(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (!isCurrent(scope) || !canWrite) return
        const zevForSubmit = mpForm.zev
        if (!zevForSubmit || (isManagedScope && zevForSubmit !== selectedZevId)) {
            pushToast(t('pages.meteringPoints.messages.selectZev'), 'error')
            return
        }
        const payload = toMeteringPointPayload(mpForm)
        saveMpMutation.mutate({ id: editingMpId ?? undefined, payload, scope })
    }

    function openCreateAssignModal(meteringPointId: string) {
        if (!isCurrent(scope) || !canWrite) return
        const existing = assignmentsByMeteringPoint.get(meteringPointId) ?? []
        const initial = { ...defaultAssignmentForm(meteringPointId), valid_from: nextAssignmentStart(existing, todayIso) }
        setAssignDraft({ initial })
        setAssignForm(initial)
        setAssignError('')
    }

    function assignmentIsCurrent(assignment: MeteringPointAssignment) {
        // A discard confirmation can outlive the row that opened it.
        const latest = queryClient.getQueryData<MeteringPointAssignment[]>(assignmentsKey)?.find(row => row.id === assignment.id)
        return latest && !latest.participant_anonymized_at && latest.updated_at === assignment.updated_at
    }

    function openEditAssignModal(assignment: MeteringPointAssignment) {
        if (!isCurrent(scope) || !canWrite) return
        if (!assignmentIsCurrent(assignment)) {
            const message = t('pages.meteringPoints.assignForm.changed')
            if (assignDraft) setAssignError(message)
            else pushToast(message, 'error')
            return
        }
        const initial = {
            metering_point: assignment.metering_point,
            participant: assignment.participant,
            valid_from: assignment.valid_from,
            valid_to: assignment.valid_to ?? null,
            allocation_mode: assignment.allocation_mode,
        }
        setAssignDraft({ initial, original: assignment })
        setAssignForm(initial)
        setAssignError('')
    }

    function closeAssignModal() {
        setAssignDraft(null)
        setAssignError('')
        setAssignForm(defaultAssignmentForm())
    }

    function submitAssignForm(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (!isCurrent(scope) || !canWrite || !assignDraft) return
        if (!assignForm.participant) {
            setAssignError(t('pages.meteringPoints.messages.selectParticipant'))
            return
        }
        if (!assignForm.valid_from) {
            setAssignError(t('pages.meteringPoints.messages.missingValidFrom'))
            return
        }
        if (!onlineManager.isOnline()) {
            setAssignError(t('common.offlineSave'))
            return
        }
        if (assignDraft.original && !assignmentIsCurrent(assignDraft.original)) {
            setAssignError(t('pages.meteringPoints.assignForm.changed'))
            return
        }
        setAssignError('')
        const payload = { ...assignForm, valid_to: assignForm.valid_to || null }
        saveAssignMutation.mutate({ original: assignDraft.original, payload, scope })
    }

    function openDeleteDataModal(point: MeteringPoint) {
        if (!isCurrent(scope) || !canWrite || !canDeleteData) return
        setDeleteDataTarget(point)
        setDeleteDataMode('all')
        setDeleteDataFrom('')
        setDeleteDataTo('')
        setShowDeleteDataModal(true)
    }

    function closeDeleteDataModal() {
        setShowDeleteDataModal(false)
        setDeleteDataTarget(null)
        setDeleteDataMode('all')
        setDeleteDataFrom('')
        setDeleteDataTo('')
    }

    function submitDeleteData() {
        if (!isCurrent(scope) || !canWrite || !canDeleteData || !deleteDataTarget) return

        let payload: { delete_all: boolean; date_from?: string; date_to?: string }
        let confirmMessage: string

        if (deleteDataMode === 'range') {
            if (!deleteDataFrom || !deleteDataTo) {
                pushToast(t('pages.meteringPoints.deleteData.validationDatesRequired'), 'error')
                return
            }
            if (deleteDataTo < deleteDataFrom) {
                pushToast(t('pages.meteringPoints.deleteData.validationDateOrder'), 'error')
                return
            }
            payload = {
                delete_all: false,
                date_from: deleteDataFrom,
                date_to: deleteDataTo,
            }
            confirmMessage = t('pages.meteringPoints.deleteData.confirmMessageRange', {
                meterId: deleteDataTarget.meter_id,
                from: formatShortDate(deleteDataFrom, settings),
                to: formatShortDate(deleteDataTo, settings),
            })
        } else {
            payload = { delete_all: true }
            confirmMessage = t('pages.meteringPoints.deleteData.confirmMessageAll', {
                meterId: deleteDataTarget.meter_id,
            })
        }

        confirm({
            title: t('pages.meteringPoints.deleteData.confirmTitle'),
            message: confirmMessage,
            confirmText: t('pages.meteringPoints.deleteData.confirm'),
            isDangerous: true,
            onConfirm: async () => {
                try {
                    await deleteMeteringDataMutation.mutateAsync({
                        scope,
                        meteringPointId: deleteDataTarget.id,
                        payload,
                    })
                } catch (error) {
                    if (isCurrent(scope)) throw error
                }
            },
        })
    }

    const participantNameById = useMemo(
        () =>
            new Map(
                (participantsQuery.data ?? []).map(p => [p.id, formatParticipantName(p).trim()]),
            ),
        [participantsQuery.data],
    )

    const assignParticipants = useMemo(() =>
        (participantsQuery.data ?? []).filter(p => p.zev === selectedZevId && !p.anonymized_at),
    [participantsQuery.data, selectedZevId])
    const openEndedAssignment = assignDraft && !editingAssignId
        ? assignmentsByMeteringPoint.get(assignForm.metering_point)?.find(assignment =>
            !assignment.valid_to && !assignment.participant_anonymized_at
            && (!assignForm.valid_to || assignForm.valid_to >= assignment.valid_from))
        : undefined

    const qualityByMeteringPoint = useMemo(() => {
        const map = new Map<string, MeteringPointDataQuality>()
        for (const dq of dataQualityQuery.data?.metering_points ?? []) {
            map.set(dq.id, dq)
        }
        return map
    }, [dataQualityQuery.data])

    const meteringPointHealthById = useMemo(() => {
        const map = new Map<string, MeteringPointHealth>()
        for (const point of meteringPointsQuery.data ?? []) {
            map.set(point.id, getMeteringPointHealth(point, qualityByMeteringPoint.get(point.id)))
        }
        return map
    }, [meteringPointsQuery.data, qualityByMeteringPoint])

    // An unavailable response cannot establish an absent assignment.
    const meteringPointHolderLessById = new Map<string, boolean>()
    const isAssignedByMeteringPoint = new Map<string, boolean>()
    if (isManagedScope && assignmentsAvailable) {
        for (const point of meteringPointsQuery.data ?? []) {
            const assignments = assignmentsByMeteringPoint.get(point.id) ?? []
            meteringPointHolderLessById.set(point.id, isMeteringPointHolderLess(point, assignments, todayIso))
            isAssignedByMeteringPoint.set(point.id, assignments.some((assignment) => isAssignmentCurrent(assignment, todayIso)))
        }
    }

    const needsAttentionByMeteringPoint = new Map(
        (meteringPointsQuery.data ?? []).map((point) => [point.id, meteringPointNeedsAttention(
            point,
            meteringPointHealthById.get(point.id) ?? 'unknown',
            meteringPointHolderLessById.get(point.id) ?? false,
        )]),
    )

    // Every participant ever assigned, not just the current holder — a
    // search for a former tenant's name should still find their old meter.
    const participantNamesByMeteringPoint = useMemo(() => {
        const map = new Map<string, string>()
        for (const [meteringPointId, assignments] of assignmentsByMeteringPoint.entries()) {
            const names = assignments
                .map((assignment) => participantNameById.get(assignment.participant))
                .filter((name): name is string => !!name)
                .join(' ')
            map.set(meteringPointId, names)
        }
        return map
    }, [assignmentsByMeteringPoint, participantNameById])

    const { scopedMeteringPoints, meteringPoints: filteredMeteringPoints, hasHiddenMatches, hasSearch } = getScopedAndFilteredMeteringPoints(meteringPointsQuery.data ?? [], {
        selectedZevId,
        isManagedScope,
        searchTerm,
        view,
        needsAttentionByMeteringPoint,
        typeFilter,
        buildingFilter,
        isAssignedByMeteringPoint,
        participantNamesByMeteringPoint,
    })

    // The same latest-starting current assignment supplies the sort key and the CSV.
    const currentByPoint = new Map<string, MeteringPointAssignment>()
    const holderNames = new Map<string, string>()
    for (const { id } of filteredMeteringPoints) {
        const current = assignmentsByMeteringPoint.get(id)
            ?.filter(assignment => isAssignmentCurrent(assignment, todayIso))
            .sort((a, b) => b.valid_from.localeCompare(a.valid_from))[0]
        if (!current) continue
        currentByPoint.set(id, current)
        holderNames.set(id, participantNameById.get(current.participant) ?? current.participant)
    }
    const sorted = sortMeteringPoints(filteredMeteringPoints, sort, holderNames, i18n?.language)

    const filteredAssignmentsByMeteringPoint = new Map(
        Array.from(assignmentsByMeteringPoint.entries()).filter(([meteringPointId]) =>
            scopedMeteringPoints.some((point) => point.id === meteringPointId),
        ),
    )

    const { activeCount, inactiveCount, unassignedCount, needsAttentionCount } = getMeteringPointCounts(
        scopedMeteringPoints,
        assignmentsQuery.data === undefined ? undefined : filteredAssignmentsByMeteringPoint,
        todayIso,
        needsAttentionByMeteringPoint,
    )

    const hasFilters = hasSearch
        || view !== 'all'
        || typeFilter !== 'all'
        || buildingFilter !== 'all'

    const groups = isManagedScope && buildings.length > 0
        ? groupMeteringPointsByBuilding(buildings, sorted, { filtersActive: hasFilters })
        : null
    const meteringPoints = groups?.flatMap(group => group.points) ?? sorted
    const canManageInventory = isManagedScope && canWrite && !!selectedZevId
    const bulk = useMeteringPointBulk(canManageInventory ? meteringPoints : [], writeScope, ownsCurrentSession, confirm)

    const inventoryExport = useMeteringPointExport({
        points: canManageInventory ? meteringPoints : [],
        currentByPoint,
        participantNameById,
        assignmentsQuery,
        participantsQuery,
        listError: meteringPointsQuery.isError,
        canDownload: () => isCurrent(scope) && !bulk.isPending,
        todayIso,
    })

    return {
        participantsQuery,
        meteringPointsQuery,
        assignmentsQuery,
        dataQualityQuery,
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
        initialAssignForm: assignDraft?.initial,
        assignError,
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
        showSearchMatches: hasHiddenMatches ? showSearchMatches : undefined,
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
        assignmentsByMeteringPoint,
        assignParticipants,
        scopedMeteringPoints,
        filteredAssignmentsByMeteringPoint,
        meteringPoints,
        groups,
        bulk: canManageInventory ? {
            ...bulk,
            startSelection: () => {
                // Selection hides the history pane. Do not let it reopen on Cancel.
                if (searchParams.has('history')) updateParams(params => params.delete('history'))
                bulk.startSelection()
            },
        } : undefined,
        inventoryExport,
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
    }
}
