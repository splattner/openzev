import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useEffectEvent, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ConfirmDialog, consumeReportedError, useConfirmDialog } from '../components/ConfirmDialog'
import { FilterSummary } from '../components/ListFilterFeedback'
import { ParticipantCardsSection } from '../features/participants/ParticipantCardsSection'
import { ParticipantDataExportModal } from '../features/participants/ParticipantDataExportModal'
import { ContractPreview, hasElcomSite } from '../features/tariffs/ElcomComparison'
import { participantIssues } from '../features/participants/participantIssues'
import type { ParticipantValidityState } from '../features/participants/types'
import {
    ParticipantOnboardingNotice,
    type ParticipantOnboardingNoticeData,
} from '../features/participants/ParticipantOnboardingNotice'
import { ParticipantImportModal } from '../features/participants/ParticipantImportModal'
import { ParticipantFormModal } from '../features/participants/ParticipantFormModal'
import { useParticipantAccountLinking } from '../features/participants/useParticipantAccountLinking'
import { BuildingsMap } from '../features/participants/BuildingsMap'
import { ParticipantToolbar, type ParticipantReadinessFilter } from '../features/participants/ParticipantToolbar'
import {
    anonymizeParticipant,
    createParticipant,
    deleteParticipant,
    downloadIssuedParticipantContractPdf,
    downloadParticipantContractPdf,
    fetchBuildings,
    fetchBuildingMapTiles,
    fetchParticipants,
    getOnboardingLink,
    revokeOnboardingLink,
    sendOnboardingLink,
    updateParticipant,
} from '../lib/api/zev'
import axios from 'axios'
import { apiErrorPayload, formatApiError } from '../lib/api/errors'
import { useAppSettings } from '../lib/appSettings'
import { useAuth } from '../lib/auth'
import { markListForRefresh, useManagementList } from '../lib/useManagementList'
import { useWriteScope } from '../lib/useWriteScope'
import { useManagedZev } from '../lib/managedZev'
import { useCommunityAccess, useScopeNote } from '../lib/communityAccess'
import { queryKeys } from '../lib/api/queryKeys'
import { createSearch } from '../lib/search'
import { invalidateParticipantWrite } from '../lib/api/invalidateParticipantWrite'
import { PageState } from '../components/PageState'
import { useTranslation } from 'react-i18next'
import { deliverContract } from '../lib/api/inbox'
import { useToast } from '../lib/toast'
import { compareTimestamps, todayBusinessIso } from '../lib/dates'
import { formatParticipantName, repeatedParties } from '../lib/participantFormat'
import { getTitleLabelMap } from '../lib/participantTitle'
import type { Participant, ParticipantInput } from '../types/api'
import { PageHeader } from '../components/PageHeader'
import { Notice } from '../components/Notice'
import { ScopeGuard } from '../components/ScopeGuard'

function getParticipantValidityState(participant: Participant, todayIso: string): ParticipantValidityState {
    if (participant.valid_from > todayIso) return 'upcoming'
    if (participant.valid_to && participant.valid_to < todayIso) return 'ended'
    return 'current'
}

type LinkNotice = ParticipantOnboardingNoticeData & { participantId: string; revision: number }

function linkIsStale(notice: LinkNotice, rows: Participant[]) {
    const row = rows.find(participant => participant.id === notice.participantId)
    if (!row || row.anonymized_at || row.onboarding_status === 'revoked' || row.onboarding_status === 'expired'
        || row.onboarding_status === 'not_sent') return true
    const expiry = row.onboarding_link_expires_at
    return expiry === null || (!!expiry && !!notice.onboardingExpiresAt && compareTimestamps(expiry, notice.onboardingExpiresAt) !== 0)
}

export function ParticipantsPage() {
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()
    const { user, isCurrentSession } = useAuth()
    const { settings } = useAppSettings()
    const { selectedZevId, selectedZev, isLoading: scopeLoading } = useManagedZev()
    const { t } = useTranslation()
    const scopeNote = useScopeNote()
    const [searchParams, setSearchParams] = useSearchParams()
    const focusId = searchParams.get('focus')
    const focusField = searchParams.get('field')
    const [highlightedId, setHighlightedId] = useState<string | null>(null)
    const { isZevScope, canWriteSelectedCommunity, shellRole } = useCommunityAccess()
    const [onboardingNotice, setOnboardingNotice] = useState<LinkNotice | null>(null)
    const linkRevision = useRef(0)
    const { data, accessDenied, needsRefresh, isPostWriteError, isLoading, isLoadingError, isRefetchError, isFetching, refetch } = useManagementList({
        queryKey: queryKeys.zev.participants(selectedZevId || undefined),
        queryFn: async ({ signal }) => {
            // Only an uncancelled server read started after issuance can retire a link.
            const revision = linkRevision.current
            const rows = await fetchParticipants(selectedZevId)
            if (revision && !signal.aborted) {
                setOnboardingNotice(notice => notice?.revision === revision && linkIsStale(notice, rows) ? null : notice)
            }
            return rows
        },
        enabled: !!selectedZevId && selectedZev?.id === selectedZevId,
    })
    const { scope, isCurrent, assertWritable } = useWriteScope({
        selectedZevId, canWrite: canWriteSelectedCommunity && !accessDenied, accountId: user?.id, scopeKey: shellRole,
    }, t('common.error'))
    const cancelConfirmation = useEffectEvent(handleCancel)
    const isManagedScope = isZevScope
    const participants = data ?? []
    // A refetch can disable the map or change providers. Suspend the old layer while it runs.
    const mapQuery = useQuery({
        queryKey: queryKeys.zev.buildingMapTiles(),
        queryFn: fetchBuildingMapTiles,
        enabled: isManagedScope,
    })
    const tiles = isManagedScope && mapQuery.isFetchedAfterMount && mapQuery.isSuccess && mapQuery.fetchStatus === 'idle'
        ? mapQuery.data : null
    // The map draws the community's buildings, not billing addresses (#890).
    const buildingsQuery = useQuery({
        queryKey: queryKeys.zev.buildings(selectedZevId || ''),
        queryFn: () => fetchBuildings(selectedZevId || ''),
        enabled: !!tiles && !!selectedZevId,
    })
    const [editingId, setEditingId] = useState<string | null>(null)
    const [showModal, setShowModal] = useState(false)
    const [importScope, setImportScope] = useState<typeof scope | null>(null)
    const canImport = canWriteSelectedCommunity && selectedZev?.id === selectedZevId && !selectedZev?.disabled_at
    const openImport = canImport ? () => setImportScope(scope) : undefined
    const [preview, setPreview] = useState<{ id: string, scope: typeof scope } | null>(null)
    const [exportId, setExportId] = useState<string | null>(null)
    const [searchTerm, setSearchTerm] = useState('')
    const searchRef = useRef<HTMLInputElement>(null)
    const [readinessFilter, setReadinessFilter] = useState<ParticipantReadinessFilter>('active')
    const [modalFocusField, setModalFocusField] = useState<'valid_to' | null>(null)

    const titleLabelByValue = useMemo(() => getTitleLabelMap(t), [t])

    const submission = { scope, sessionActive: isCurrentSession }
    type Submission = typeof submission
    type LinkRequest = Submission & { participantId: string; action: 'copy' | 'send' }
    const latestLinkRequest = useRef<LinkRequest | null>(null)

    function forgetLink(participantId: string) {
        // An earlier send/copy response must not restore a revoked link.
        if (latestLinkRequest.current?.participantId === participantId) latestLinkRequest.current = null
        setOnboardingNotice(notice => notice?.participantId === participantId ? null : notice)
    }

    const accountLinking = useParticipantAccountLinking({
        isAdmin: shellRole === 'admin' && !accessDenied, participants, confirm,
        isCurrent: () => isCurrent(scope) && isCurrentSession(),
        sessionActive: isCurrentSession,
        onUnlinked: forgetLink,
    })

    function assertParticipantWritable({ scope: submittingScope, sessionActive }: Submission) {
        assertWritable(submittingScope)
        if (!sessionActive()) throw new Error(t('common.error'))
    }

    function refreshAfterWrite(zevId: string, removal?: { id: string; action: 'delete' | 'anonymize' }) {
        const keep = removal && ((row: Participant) => row.id !== removal.id)
        markListForRefresh(queryClient, queryKeys.zev.participants(zevId), keep)
        invalidateParticipantWrite(queryClient, zevId, {
            deleted: removal?.action === 'delete', anonymized: removal?.action === 'anonymize',
        })
    }

    const createMutation = useMutation({
        mutationFn: (variables: Submission & { payload: ParticipantInput }) => {
            assertParticipantWritable(variables)
            return createParticipant(variables.payload)
        },
        onSuccess: (participant, variables) => {
            if (!variables.sessionActive()) return
            refreshAfterWrite(participant.zev)
            if (!isCurrent(variables.scope)) return
            setShowModal(false)
            pushToast(t('pages.participants.messages.created'), 'success')
        },
        onError: (error, variables) => {
            if (!variables.sessionActive() || !isCurrent(variables.scope)) return
            if (variables.payload.party) void queryClient.invalidateQueries({ queryKey: queryKeys.zev.parties(variables.payload.zev) })
            const accountError = variables.payload.party_email_if_missing && apiErrorPayload(error)?.user
            pushToast(accountError ? t('pages.participants.form.checkLogin')
                : formatApiError(error, t('pages.participants.messages.createFailed')), 'error')
        },
    })

    const updateMutation = useMutation({
        mutationFn: (variables: Submission & { id: string; payload: Partial<ParticipantInput> }) => {
            assertParticipantWritable(variables)
            return updateParticipant(variables.id, variables.payload)
        },
        onSuccess: (participant, variables) => {
            if (!variables.sessionActive()) return
            refreshAfterWrite(participant.zev)
            if (!isCurrent(variables.scope)) return
            setEditingId(null)
            setShowModal(false)
            pushToast(t('pages.participants.messages.updated'), 'success')
        },
        onError: (error, variables) => {
            if (variables.sessionActive() && isCurrent(variables.scope)) pushToast(formatApiError(error, t('pages.participants.messages.updateFailed')), 'error')
        },
    })

    type Removal = Submission & { id: string; zevId: string } & (
        { action: 'delete' } | { action: 'anonymize'; confirmName: string }
    )
    const removalMutation = useMutation({
        mutationFn: async (variables: Removal) => {
            assertParticipantWritable(variables)
            if (variables.action === 'anonymize') return anonymizeParticipant(variables.id, variables.confirmName)
            await deleteParticipant(variables.id)
        },
        onSuccess: (result, variables) => {
            if (!variables.sessionActive()) return
            refreshAfterWrite(variables.zevId, variables)
            if (!isCurrent(variables.scope)) return
            forgetLink(variables.id)
            if (variables.action === 'anonymize') {
                pushToast(t(result?.shared_party_preserved ? 'pages.participants.anonymize.shared' : 'pages.participants.anonymize.done'), 'success')
            } else {
                pushToast(t('pages.participants.messages.deleted'), 'success')
            }
        },
        onError: (error, variables) => {
            if (!variables.sessionActive() || !isCurrent(variables.scope)) return
            const code = apiErrorPayload(error)?.code
            const fallback = formatApiError(error, t('common.error'))
            pushToast(typeof code === 'string' ? t(`pages.participants.blockers.${code}`, { defaultValue: fallback }) : fallback, 'error')
            void refetch()
        },
    })

    function onboardingLinkError(error: unknown): string {
        const code = apiErrorPayload(error)?.code
        if (code === 'login_setup_required') return t('pages.participants.messages.loginSetupRequired')
        if (code === 'own_login_required') return t('pages.participants.messages.ownLoginRequired')
        return formatApiError(error, t('pages.participants.messages.onboardingLinkFailed'))
    }

    function refreshOnboardingStatus(submitted: typeof scope) {
        const prefix = queryKeys.zev.participants(submitted.selectedZevId)
        // Refresh both list consumers without refetching open participant history.
        void queryClient.invalidateQueries({ queryKey: prefix, exact: true })
        const { accountId, canWrite, scopeKey: role } = submitted
        const listKey = queryKeys.managementList(prefix, { accountId, canWrite, role })
        void queryClient.invalidateQueries({ queryKey: listKey, exact: true })
    }

    const linkMutation = useMutation({
        mutationFn: async (request: LinkRequest) => {
            assertParticipantWritable(request)
            return request.action === 'send' ? sendOnboardingLink(request.participantId) : getOnboardingLink(request.participantId)
        },
        onSuccess: (result, variables) => {
            if (!variables.sessionActive()) return
            if (!isCurrent(variables.scope) || latestLinkRequest.current !== variables) {
                refreshOnboardingStatus(variables.scope)
                return
            }
            const { participantId, action } = variables
            const participant = data?.find(entry => entry.id === participantId)
            if (action === 'send') {
                pushToast(t('pages.participants.messages.onboardingLinkSent', { email: participant?.email || '' }), 'success')
            }
            setOnboardingNotice({
                revision: ++linkRevision.current,
                participantId,
                participantName: participant ? formatParticipantNameWithTitle(participant) : t('pages.participants.fallbackName'),
                onboardingUrl: result.onboarding_url,
                onboardingExpiresAt: result.onboarding_expires_at,
                message: t(action === 'send' ? 'pages.participants.messages.onboardingLinkSentDetail' : 'pages.participants.messages.onboardingLinkCopiedDetail'),
            })
            refreshOnboardingStatus(variables.scope)
        },
        onError: (error, variables) => {
            if (!variables.sessionActive()) return
            // Delivery can fail after the server has already issued a link.
            if (variables.action === 'send') refreshOnboardingStatus(variables.scope)
            if (isCurrent(variables.scope) && latestLinkRequest.current === variables) pushToast(onboardingLinkError(error), 'error')
        },
        onSettled: (_result, _error, variables) => {
            if (latestLinkRequest.current === variables) latestLinkRequest.current = null
        },
    })

    function requestLink(participantId: string, action: LinkRequest['action']) {
        if (participantActionPending || latestLinkRequest.current || !isCurrent(scope)) return
        const request = { ...submission, participantId, action }
        latestLinkRequest.current = request
        linkMutation.mutate(request)
    }

    const revokeLinkMutation = useMutation({
        mutationFn: (request: Submission & { participantId: string }) => {
            assertParticipantWritable(request)
            return revokeOnboardingLink(request.participantId)
        },
        onSuccess: (_, variables) => {
            if (!variables.sessionActive()) return
            refreshOnboardingStatus(variables.scope)
            if (!isCurrent(variables.scope)) return
            forgetLink(variables.participantId)
            pushToast(t('pages.participants.messages.onboardingLinkRevoked'), 'success')
        },
        onError: (error, variables) => {
            if (variables.sessionActive() && isCurrent(variables.scope)) pushToast(formatApiError(error, t('pages.participants.messages.onboardingLinkFailed')), 'error')
        },
    })

    const participantActionPending = linkMutation.isPending || revokeLinkMutation.isPending
        || accountLinking.pending || removalMutation.isPending || dialogLoading

    function formatParticipantNameWithTitle(participant: Participant): string {
        const titleLabel = participant.title ? (titleLabelByValue[participant.title as keyof typeof titleLabelByValue] ?? '') : ''
        return formatParticipantName(participant, titleLabel)
    }

    function startEdit(participant: Participant) {
        setEditingId(participant.id)
        setModalFocusField(null)
        setShowModal(true)
    }

    function openCreateModal() {
        if (!selectedZevId) {
            pushToast(t('pages.participants.messages.selectZev'), 'error')
            return
        }
        setEditingId(null)
        setModalFocusField(null)
        setShowModal(true)
    }

    function closeModal() {
        setShowModal(false)
        setEditingId(null)
        setModalFocusField(null)
    }

    useLayoutEffect(() => {
        setShowModal(false)
        setExportId(null)
        setImportScope(null)
        setEditingId(null)
        setModalFocusField(null)
        setOnboardingNotice(null)
    }, [scope])

    useEffect(() => {
        cancelConfirmation()
    }, [scope])

    // Destination contract (spec §7) for participant-validity links
    // (`?focus=<id>&field=valid_to`). Consuming the URL params (below) must
    // not tear down the highlight timers, so consumption and the scroll/
    // flash lifecycle are separate effects.
    useEffect(() => {
        if (!focusId || isLoading || needsRefresh) return
        if (focusField === 'valid_to' && (scopeLoading || (!!selectedZevId && !selectedZev))) return
        const target = (data ?? []).find((participant) => participant.id === focusId)
        if (!target) return
        // A stale search/readiness filter may keep the row off the page.
        setSearchTerm('')
        setReadinessFilter(getParticipantValidityState(target, todayBusinessIso()) === 'ended' ? 'ended' : 'active')
        setHighlightedId(focusId)
        if (focusField === 'valid_to' && canWriteSelectedCommunity && !target.anonymized_at) {
            setEditingId(target.id)
            setModalFocusField('valid_to')
            setShowModal(true)
        }
        // Drop the params so the deep link is consumed (and re-linking works):
        // the focusId dependency goes null and this effect stops re-running.
        const params = new URLSearchParams(searchParams)
        params.delete('focus')
        params.delete('field')
        setSearchParams(params, { replace: true })
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [focusId, focusField, isLoading, needsRefresh, data, selectedZevId, selectedZev, scopeLoading, canWriteSelectedCommunity])

    useEffect(() => {
        if (!highlightedId) return
        const timers = [
            window.setTimeout(() => {
                document
                    .getElementById(`participant-row-${highlightedId}`)
                    ?.scrollIntoView({ behavior: 'smooth', block: 'center' })
            }, 0),
            window.setTimeout(() => setHighlightedId(null), 4000),
        ]
        return () => timers.forEach((timer) => window.clearTimeout(timer))
    }, [highlightedId])

    function submit(payload: ParticipantInput) {
        if (!isCurrent(scope)) return
        if (!selectedZevId || !canWriteSelectedCommunity) {
            pushToast(t('pages.participants.messages.selectZev'), 'error')
            return
        }

        if (editingId) {
            updateMutation.mutate({ ...submission, id: editingId, payload: { ...payload, zev: selectedZevId } })
            return
        }

        createMutation.mutate({ ...submission, payload: { ...payload, zev: selectedZevId } })
    }

    function formatParticipantAddress(participant: Participant): string {
        return [
            participant.address_line1,
            participant.address_line2,
            [participant.postal_code, participant.city].filter(Boolean).join(' '),
        ].filter(Boolean).join(', ')
    }

    const header = (
        <PageHeader
            eyebrow={selectedZev?.name}
            communitySwitch
            scopeNote={scopeNote}
            title={t('pages.participants.title')}
            description={t('pages.participants.description')}
        />
    )

    const editingParticipant = participants.find((participant) => participant.id === editingId && !participant.anonymized_at)
    useLayoutEffect(() => {
        if (editingId && !editingParticipant) closeModal()
    }, [editingId, editingParticipant])
    // A refresh can reveal an archive while a ZIP is open. Unmounting aborts the download.
    const exportParticipant = participants.find((participant) => participant.id === exportId && !participant.anonymized_at)
    const contract = preview?.scope === scope && scope.canWrite && participants.find(
        p => p.id === preview.id && p.zev === selectedZevId && !p.anonymized_at,
    )
    const todayIso = todayBusinessIso()
    const repeatedPartyIds = repeatedParties(participants.map(participant => participant.party))
    const participantCards = [...participants]
        .map((participant) => {
            const issues = participantIssues(participant)
            // The party's roles held today (#761): issuer, representative, landowner.
            const roles = [...new Set((participant.roles ?? [])
                .filter((role) => role.valid_from <= todayIso)
                .map((role) => role.role))]
            const validityState = getParticipantValidityState(participant, todayIso)
            // The list includes past and future meters, so never pick the first of several.
            const meter = participant.party && repeatedPartyIds.has(participant.party) && participant.metering_points?.length === 1
                ? participant.metering_points[0] : undefined

            return {
                participant,
                issues,
                roles,
                validityState,
                displayName: formatParticipantNameWithTitle(participant),
                meterLabel: meter?.location_description?.trim() || meter?.meter_id,
                address: formatParticipantAddress(participant),
            }
        })
        .sort((left, right) => {
            const leftIssuer = left.roles.includes('issuer')
            if (leftIssuer !== right.roles.includes('issuer')) {
                return leftIssuer ? -1 : 1
            }
            return left.displayName.localeCompare(right.displayName)
        })
    const search = createSearch(searchTerm)
    // Ended participations stay out of every view but their own.
    const activeCards = participantCards.filter((entry) => entry.validityState !== 'ended')
    const endedCards = participantCards.filter((entry) => entry.validityState === 'ended')
    const views = {
        active: activeCards,
        ended: endedCards,
        attention: activeCards.filter((entry) => entry.issues.length > 0),
        noMetering: activeCards.filter((entry) => !entry.participant.has_metering_point_assignment),
    }
    const matchesSearch = (entry: typeof participantCards[number]) =>
        search.matches(entry.displayName, entry.participant.email, entry.address, entry.meterLabel)
    const visibleCards = views[readinessFilter]
    const filteredParticipants = search.text ? visibleCards.filter(matchesSearch) : visibleCards

    function showView(view: 'active' | 'ended') {
        setReadinessFilter(view)
        searchRef.current?.focus()
    }

    function findMatchingView() {
        if (!search.text || filteredParticipants.length) return
        if (activeCards.some(matchesSearch)) return 'active'
        if (endedCards.some(matchesSearch)) return 'ended'
    }
    const matchingView = findMatchingView()

    function clearFilters() {
        setSearchTerm('')
        showView(activeCards.length ? 'active' : 'ended')
    }

    function downloadContract(participant: Participant) {
        const canIssue = scope.canWrite && !participant.anonymized_at
        const download = canIssue ? downloadParticipantContractPdf : downloadIssuedParticipantContractPdf
        void download(
            participant.id,
            `contract_${participant.last_name}_${participant.first_name}.pdf`,
        ).then(() => {
            if (!canIssue || !isCurrentSession()) return
            const queryKey = queryKeys.zev.participantHistory(participant.zev, participant.id)
            // Invalidation alone reuses a pending first read, which can hide the new version.
            void queryClient.cancelQueries({ queryKey })
            void queryClient.invalidateQueries({ queryKey })
        }).catch(() => {
            if (isCurrent(scope)) pushToast(t('pages.participants.contractDownloadError'), 'error')
        })
    }

    function deliverContractToInbox(participant: Participant) {
        // Delivered on purpose, never when the contract is issued: issuing also happens to preview it.
        deliverContract(participant.id)
            .then((result) => pushToast(
                t(result.delivered > 0 ? 'inbox.deliverContract.delivered' : 'inbox.deliverContract.alreadyDelivered'),
                'success',
            ))
            .catch((error: unknown) => pushToast(
                axios.isAxiosError(error) && error.response?.status === 404
                    ? t('inbox.deliverContract.notIssued')
                    : formatApiError(error, t('common.error')),
                'error',
            ))
    }

    function confirmAnonymizeParticipant(participant: Participant) {
        if (!isCurrent(scope) || !scope.canWrite || participant.anonymized_at || participant.anonymization_blocker) return
        // Use the exact server name, including the original title and organisation.
        const name = participant.full_name?.trim()
        if (!name) return
        confirm({
            title: t('pages.participants.anonymize.title', { name }),
            message: t('pages.participants.anonymize.message'),
            confirmText: t('pages.participants.anonymize.action'),
            isDangerous: true,
            confirmation: { expected: name, label: t('pages.participants.anonymize.typeName', { name }) },
            children: <p className="grid-span-full m-0">{t('pages.participants.anonymize.retained')}</p>,
            onConfirm: (confirmName: string) => {
                if (!scope.canWrite || !isCurrent(scope)) return
                return consumeReportedError(removalMutation.mutateAsync({
                    ...submission, action: 'anonymize', id: participant.id, zevId: participant.zev, confirmName,
                }))
            },
        })
    }

    function confirmDeleteParticipant(participant: Participant, displayName: string) {
        if (participant.deletion_blocker || participant.anonymized_at) return
        confirm({
            title: t('pages.participants.deleteTitle'),
            message: t('pages.participants.deleteMessage', { name: displayName }),
            confirmText: t('pages.participants.deleteConfirm'),
            isDangerous: true,
            onConfirm: () => {
                if (!scope.canWrite || !isCurrent(scope)) return
                return consumeReportedError(removalMutation.mutateAsync({
                    ...submission, action: 'delete', id: participant.id, zevId: participant.zev,
                }))
            },
        })
    }

    function confirmRevokeOnboardingLink(participantId: string, displayName: string) {
        confirm({
            title: t('pages.participants.revokeOnboardingTitle'),
            message: t('pages.participants.revokeOnboardingMessage', { name: displayName }),
            confirmText: t('pages.participants.revokeOnboardingConfirm'),
            isDangerous: true,
            onConfirm: () => {
                if (scope.canWrite && isCurrent(scope)) revokeLinkMutation.mutate({ ...submission, participantId })
            },
        })
    }

    const retry = { onRetry: () => void refetch(), isRetrying: isFetching }
    const refreshWarning = isRefetchError && (
        <Notice tone="warning" {...retry} focusRetryIfLost={isPostWriteError}>
            {t(isPostWriteError ? 'common.refreshAfterSaveError' : 'common.refreshError')}
        </Notice>
    )

    return (
        <div className="page-stack">
            {header}
            <ScopeGuard>
            <PageState isLoading={isLoading} isError={isLoadingError} skeleton="tableRows" {...retry}>
            {!showModal && refreshWarning}
            {onboardingNotice && <ParticipantOnboardingNotice notice={onboardingNotice} onDismiss={() => setOnboardingNotice(null)} />}

            {participantCards.length > 0 && (
                <ParticipantToolbar
                    activeCount={activeCards.length}
                    endedCount={endedCards.length}
                    warningCount={views.attention.length}
                    noMeteringCount={views.noMetering.length}
                    searchTerm={searchTerm}
                    searchRef={searchRef}
                    readinessFilter={readinessFilter}
                    onSearchTermChange={setSearchTerm}
                    onReadinessFilterChange={setReadinessFilter}
                    onOpenCreateModal={openCreateModal}
                    onOpenImport={openImport}
                    readOnly={!canWriteSelectedCommunity}
                />
            )}

            {canImport && importScope === scope && selectedZev && (
                <ParticipantImportModal
                    zev={selectedZev}
                    isCurrent={() => isCurrent(scope) && isCurrentSession()}
                    sessionActive={isCurrentSession}
                    onClose={() => setImportScope(null)}
                />
            )}

            <ParticipantFormModal
                key={editingId ?? 'new'}
                isOpen={showModal}
                refreshWarning={refreshWarning}
                title={editingId ? t('pages.participants.editTitle') : t('pages.participants.createTitle')}
                onClose={closeModal}
                onSubmit={submit}
                initialParticipant={editingParticipant}
                selectedZevId={selectedZevId || ''}
                isPending={createMutation.isPending || updateMutation.isPending}
                focusField={modalFocusField}
            />

            {tiles && !buildingsQuery.isPending && (
                <section className="card">
                    <h3 className="mt-0">{t('pages.participants.map.title')}</h3>
                    {buildingsQuery.isError && (
                        <Notice
                            tone={buildingsQuery.data ? 'warning' : 'error'}
                            onRetry={() => void buildingsQuery.refetch()}
                            isRetrying={buildingsQuery.isFetching}
                        >
                            {t(buildingsQuery.data ? 'common.refreshError' : 'pages.participants.map.loadFailed')}
                        </Notice>
                    )}
                    {buildingsQuery.data && <BuildingsMap key={selectedZevId} buildings={buildingsQuery.data} tiles={tiles} />}
                </section>
            )}

            {participantCards.length > 0 && (
                <FilterSummary
                    countKey="pages.participants.filteredCount"
                    shown={search.text ? filteredParticipants.length : null}
                    total={visibleCards.length}
                    clearLabelKey="pages.participants.filters.clear"
                    onClear={clearFilters}
                />
            )}
            <ParticipantCardsSection
                key={`${user?.id}:${selectedZevId}:${canWriteSelectedCommunity}:${shellRole}`}
                participantCards={participantCards}
                filteredParticipants={filteredParticipants}
                settings={settings}
                onOpenCreateModal={openCreateModal}
                onOpenImport={openImport}
                onClearFilters={clearFilters}
                showMatches={matchingView && {
                    labelKey: matchingView === 'active' ? 'pages.participants.noResults.showActive' : 'pages.participants.noCurrent.showEnded',
                    onClick: () => showView(matchingView),
                }}
                onShowEnded={!search.text && readinessFilter === 'active' && activeCards.length === 0 && endedCards.length > 0
                    ? () => showView('ended')
                    : undefined}
                onStartEdit={startEdit}
                onDownloadContract={(participant) => {
                    if (!isCurrent(scope) || !isCurrentSession() || participant.zev !== selectedZevId) return
                    if (scope.canWrite && !participant.anonymized_at && hasElcomSite(selectedZev)) {
                        setPreview({ id: participant.id, scope })
                    } else {
                        downloadContract(participant)
                    }
                }}
                onExportData={(participant) => {
                    if (isCurrent(scope) && isCurrentSession()) {
                        setExportId(participant.id)
                    }
                }}
                onDeliverContract={deliverContractToInbox}
                onSendOnboardingLink={(participantId) => requestLink(participantId, 'send')}
                onCopyOnboardingLink={(participantId) => requestLink(participantId, 'copy')}
                onRevokeOnboardingLink={confirmRevokeOnboardingLink}
                onConfirmAnonymize={confirmAnonymizeParticipant}
                onConfirmDelete={confirmDeleteParticipant}
                canLinkAccount={accountLinking.canLink}
                canUnlinkAccount={accountLinking.canUnlink}
                onLinkAccount={accountLinking.openLink}
                onUnlinkAccount={(participant, name) =>
                    accountLinking.confirmUnlink(participant, name, participant.account_username ?? '')}
                accountActionPending={participantActionPending}
                onboardingLinkPending={participantActionPending}
                removalPending={participantActionPending}
                focusParticipantId={highlightedId}
                readOnly={!canWriteSelectedCommunity || isPostWriteError}
            />

            {contract && (
                <ContractPreview
                    zevId={contract.zev}
                    title={t('elcom.contract', { name: formatParticipantNameWithTitle(contract) })}
                    onClose={() => setPreview(null)}
                    onDownload={() => {
                        if (isCurrent(scope) && isCurrentSession()) downloadContract(contract)
                    }}
                />
            )}

            {exportParticipant && user && canWriteSelectedCommunity && exportParticipant.zev === selectedZevId && (
                <ParticipantDataExportModal
                    key={exportParticipant.id}
                    participant={exportParticipant}
                    displayName={formatParticipantNameWithTitle(exportParticipant)}
                    accountId={user.id}
                    isCurrent={() => isCurrent(scope) && isCurrentSession()}
                    onClose={() => setExportId(null)}
                />
            )}

            {accountLinking.linkModal}

            {dialog && (
                <ConfirmDialog
                    {...dialog}
                    isLoading={dialogLoading}
                    onConfirm={handleConfirm}
                    onCancel={handleCancel}
                />
            )}
            </PageState>
            </ScopeGuard>
        </div>
    )
}
