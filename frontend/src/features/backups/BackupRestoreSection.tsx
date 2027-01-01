import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import { Stack, Switch } from '@mantine/core'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faEye, faRotateLeft } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import {
    createRestoreJob,
    fetchBackupDestinations,
    fetchBackupJobs,
    fetchRestoreJob,
    fetchRestoreJobs,
} from '../../lib/api/backups'
import { apiErrorPayload, formatApiError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatDateTime, useAppSettings } from '../../lib/appSettings'
import { Badge } from '../../components/Badge'
import { DataTable, type ColumnDef } from '../../components/DataTable'
import { useToast } from '../../lib/toast'
import type { BackupDestination, BackupStatus, RestoreJob, RestoreJobInput, RestorePlan } from '../../types/api'
import {
    BACKUP_JOB_STATUS_RANK,
    canStartRestore,
    communitiesIn,
    confirmationName,
    forceableConflicts,
    hardConflicts,
    hasActiveRestore,
    isBackupCreationBlocked,
    readPlan,
    restorableBackups,
} from './backupHelpers'
import { RestorePlanView } from './RestorePlanView'
import { EmptyState } from '../../components/EmptyState'
import { Notice, QueryErrorNotice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'

const POLL_MS = 3000

function matchesRequest(job: RestoreJob, request: RestoreJobInput) {
    return job.source_backup_id === request.source_backup_id &&
        job.target_zev_id === request.target_zev_id && job.dry_run === request.dry_run
}

function uncertainSubmission(error: unknown) {
    if (apiErrorPayload(error)?.code === 'backup_restore_enqueue_failed') return false
    const status = isAxiosError(error) ? error.response?.status : undefined
    return !status || status >= 500 || status === 408
}

/**
 * Preview a single-community restore against live data. To proceed, type the community
 * name and confirm any losses flagged by the preview. Whole-instance restores use the CLI.
 */
export function BackupRestoreSection({ status, onTrackingRestore }: {
    status?: BackupStatus
    onTrackingRestore?: (active: boolean) => void
} = {}) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const queryClient = useQueryClient()
    const { pushToast } = useToast()

    const [backupId, setBackupId] = useState('')
    const [zevId, setZevId] = useState('')
    const backupsQuery = useQuery({ queryKey: queryKeys.backups.jobs(), queryFn: fetchBackupJobs })
    const destinationsQuery = useQuery({ queryKey: queryKeys.backups.destinations(), queryFn: fetchBackupDestinations })
    const historyQuery = useQuery({
        queryKey: queryKeys.backups.restores(),
        queryFn: fetchRestoreJobs,
        refetchInterval: (query) => (hasActiveRestore(query.state.data) ? POLL_MS : false),
    })

    const backups = restorableBackups(backupsQuery.data)
    const backup = backups.find((job) => job.id === backupId) ?? backups[0]
    const communities = communitiesIn(backup)
    const selectedZev = communities.some((c) => c.id === zevId) ? zevId : (communities[0]?.id ?? '')
    const enabledDestinations = (destinationsQuery.data ?? []).filter((d) => d.enabled)
    // Detached previews still refresh history, even after the settings tab unmounts.
    const start = {
        mutationFn: (request: RestoreJobInput) => createRestoreJob(request),
        onSettled: () => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.backups.restores(), exact: true })
        },
    }
    const preview = useMutation(start)
    const apply = useMutation({
        ...start,
        onError: (error) => {
            const uncertain = uncertainSubmission(error)
            if (uncertain || apiErrorPayload(error)?.code === 'backup_restore_preview_stale') preview.reset()
            if (!uncertain) pushToast(formatApiError(error), 'error')
        },
    })
    const { variables: request, data: created } = apply.isSuccess ? apply : preview
    const { reset: forgetPreview, variables: pendingPreview } = preview
    const selected = pendingPreview?.source_backup_id === backup?.id && pendingPreview?.target_zev_id === selectedZev
    useLayoutEffect(() => {
        if (pendingPreview && !selected) forgetPreview()
    }, [pendingPreview, selected, forgetPreview])

    const jobId = created && request && matchesRequest(created, request) ? created.id : ''
    const jobQuery = useQuery({
        queryKey: queryKeys.backups.restore(jobId),
        queryFn: () => fetchRestoreJob(jobId),
        enabled: !!jobId,
        initialData: jobId ? created : undefined,
        refetchInterval: (query) => (hasActiveRestore(query.state.data ? [query.state.data] : []) ? POLL_MS : false),
    })
    const result = jobQuery.data
    const tracked = result && result.id === jobId && request && matchesRequest(result, request) ? result : null
    // An applied restore owns its outcome even if its new safety backup
    // pushes the source out of the recent-backups list.
    const job = request?.dry_run && !selected ? null : tracked
    const plan = readPlan(job)
    const mismatched = (created && !jobId) || (result && !tracked) || (plan && plan.zev.id !== request?.target_zev_id)
    const previewReady = selected && !mismatched && job?.dry_run && job.status === 'completed' && !!plan
    // A finished restore changed data all over the app; nothing cached can be trusted.
    const finishedJob = useRef<string | null>(null)
    useEffect(() => {
        if (!tracked || hasActiveRestore([tracked]) || finishedJob.current === tracked.id) return
        finishedJob.current = tracked.id
        if (!tracked.dry_run && tracked.status === 'completed') {
            void queryClient.invalidateQueries()
        } else {
            void queryClient.invalidateQueries({ queryKey: queryKeys.backups.restores(), exact: true })
            if (tracked.safety_backup_id) void queryClient.invalidateQueries({ queryKey: queryKeys.backups.jobs() })
        }
    }, [tracked, queryClient])

    const active = tracked?.status === 'queued' || tracked?.status === 'running'
    const restoring = apply.isPending || (active && !tracked.dry_run)
    const running = preview.isPending || apply.isPending || active
    const uncertain = apply.isError && uncertainSubmission(apply.error)
    const waitingForHistory = uncertain && (historyQuery.isFetching || historyQuery.isError ||
        hasActiveRestore(historyQuery.data?.filter((entry) => entry.target_zev_id === selectedZev)))
    const canPreview = !!backup && !!selectedZev && !running && !waitingForHistory

    function submitPreview() {
        if (!canPreview) return
        // Pin implicit defaults so a newly completed backup cannot displace them.
        setBackupId(backup.id)
        setZevId(selectedZev)
        apply.reset()
        onTrackingRestore?.(false)
        preview.mutate({ source_backup_id: backup.id, target_zev_id: selectedZev, dry_run: true }, {
            onError: (error) => pushToast(formatApiError(error), 'error'),
        })
    }

    function submitRestore(force: boolean, safetyDestination: string) {
        if (!previewReady || !job || !plan || running || !canStartRestore(plan, force)) return
        // Preserve a submitted restore across tab changes until the next preview.
        onTrackingRestore?.(true)
        apply.mutate({
            source_backup_id: backup.id,
            target_zev_id: selectedZev,
            dry_run: false,
            preview_id: job.id,
            force,
            ...(plan.zev.exists_now ? { safety_destination_id: safetyDestination } : {}),
        })
    }

    return (
        <section className="card page-stack">
            <div>
                <h3 className="m-0">{t('pages.backups.restore.title')}</h3>
                <p className="muted" style={{ margin: '0.25rem 0 0' }}>
                    {t('pages.backups.restore.description', {
                        command: 'python manage.py openzev_restore --mode instance',
                    })}
                </p>
            </div>

            {backupsQuery.isLoading ? (
                <PageSkeleton variant="lines" />
            ) : backupsQuery.isError && !backupsQuery.data ? (
                <Notice tone="error" onRetry={() => void backupsQuery.refetch()} isRetrying={backupsQuery.isFetching}>
                    {t('pages.backups.jobs.loadError')}
                </Notice>
            ) : backups.length === 0 ? (
                <EmptyState titleKey="pages.backups.restore.noBackupsTitle" descriptionKey="pages.backups.restore.noBackupsDescription" />
            ) : (
                <form
                    className="page-stack"
                    onSubmit={(event) => {
                        event.preventDefault()
                        submitPreview()
                    }}
                >
                    <div className="form-grid form-grid--fit form-grid--fit-wide">
                        <label>
                            <span>{t('pages.backups.restore.backup')}</span>
                            <select value={backup?.id ?? ''} disabled={restoring} onChange={(event) => {
                                setBackupId(event.target.value)
                                setZevId('')
                            }}>
                                {backups.map((candidate) => (
                                    <option key={candidate.id} value={candidate.id}>
                                        {t('pages.backups.restore.backupOption', {
                                            date: formatDateTime(candidate.completed_at, settings),
                                            scope:
                                                candidate.scope === 'zev'
                                                    ? t('pages.backups.jobs.scopeZev')
                                                    : t('pages.backups.jobs.scopeInstance'),
                                            destination: candidate.destination_name || '—',
                                        })}
                                    </option>
                                ))}
                            </select>
                        </label>
                        <label>
                            <span>{t('pages.backups.restore.community')}</span>
                            <select value={selectedZev} disabled={restoring} onChange={(event) => setZevId(event.target.value)}>
                                {communities.map((community) => (
                                    <option key={community.id} value={community.id}>{community.name}</option>
                                ))}
                            </select>
                        </label>
                    </div>

                    <div className="actions-row">
                        <button type="submit" className="button button-secondary" disabled={!canPreview}>
                            <FontAwesomeIcon icon={faEye} fixedWidth />
                            {t('pages.backups.restore.preview')}
                        </button>
                    </div>
                </form>
            )}

            {running && (
                <div className="info-banner" role="status">
                    {restoring ? t('pages.backups.restore.restoreRunning') : t('pages.backups.restore.previewRunning')}
                </div>
            )}

            {uncertain && <Notice tone="warning">{t('pages.backups.restore.uncertain')}</Notice>}

            {mismatched && <Notice tone="error">{t('pages.backups.restore.mismatch')}</Notice>}

            {jobQuery.isError && (
                <Notice tone="warning" onRetry={() => void jobQuery.refetch()} isRetrying={jobQuery.isFetching}>
                    {t('common.refreshError')}
                </Notice>
            )}

            {job?.status === 'failed' && (
                <Notice tone="error">
                    <strong>{t('pages.backups.restore.failed')}</strong>
                    <div>{job.error_message}</div>
                    {'verification_failures' in job.plan_json && (job.plan_json.verification_failures ?? []).length > 0 && (
                        <ul role="list" className="response-list mt-05">
                            {(job.plan_json.verification_failures ?? []).map((failure) => (
                                <li key={failure} style={{ overflowWrap: 'anywhere' }}>{failure}</li>
                            ))}
                        </ul>
                    )}
                </Notice>
            )}

            {!mismatched && plan && job && job.status !== 'queued' && job.status !== 'running' && (
                <div className="page-stack">
                    <h4 className="m-0">
                        {!job.dry_run && job.status === 'completed'
                            ? t('pages.backups.restore.restoredTitle', { name: plan.zev.name })
                            : t('pages.backups.restore.previewTitle', { name: plan.zev.name })}
                    </h4>
                    {!job.dry_run && job.status === 'completed' && (
                        <div className="success-banner">
                            {t('pages.backups.restore.done', {
                                // A number, not a formatted string: i18next only picks a plural form for numbers.
                                count: Object.values(plan.restored ?? {}).reduce((sum, n) => sum + n, 0),
                            })}
                            {plan.safety_backup_id && <div>{t('pages.backups.restore.safetyTaken')}</div>}
                        </div>
                    )}
                    <RestorePlanView plan={plan} />
                </div>
            )}

            {previewReady && plan && (
                <RestoreConfirmation
                    key={jobId}
                    plan={plan}
                    enabledDestinations={enabledDestinations}
                    sourceDestinationId={backup.destination_id}
                    restoreBlockedByEncryption={plan.zev.exists_now && isBackupCreationBlocked(status)}
                    pending={apply.isPending}
                    onApply={submitRestore}
                />
            )}

            {historyQuery.isError && (
                <QueryErrorNotice query={historyQuery} messageKey="pages.backups.restore.historyLoadError" />
            )}
            <RestoreHistory jobs={historyQuery.data ?? []} loading={historyQuery.isLoading} />
        </section>
    )
}

function RestoreConfirmation({
    plan, enabledDestinations, sourceDestinationId, restoreBlockedByEncryption, pending, onApply,
}: {
    plan: RestorePlan
    enabledDestinations: BackupDestination[]
    sourceDestinationId: string | null
    restoreBlockedByEncryption: boolean
    pending: boolean
    onApply: (force: boolean, safetyId: string) => void
}) {
    const { t } = useTranslation()
    const defaultId = (enabledDestinations.find((d) => d.id === sourceDestinationId) ?? enabledDestinations[0])?.id ?? ''
    const [safetyId, setSafetyId] = useState(defaultId)
    const [force, setForce] = useState(false)
    const [confirmText, setConfirmText] = useState('')

    // An automatic fallback needs fresh consent. An explicit change does not.
    if (safetyId !== defaultId && !enabledDestinations.some((d) => d.id === safetyId)) {
        setSafetyId(defaultId)
        setConfirmText('')
        setForce(false)
    }
    const confirmWith = confirmationName(plan)
    const canApply = !pending && !restoreBlockedByEncryption && canStartRestore(plan, force) &&
        !!confirmWith && confirmText.trim() === confirmWith && (!plan.zev.exists_now || !!safetyId)

    return (
        <div className="page-stack" style={{ borderTop: '1px solid var(--border-default)', paddingTop: '1rem' }}>
            {hardConflicts(plan).length > 0 ? (
                <Notice tone="error">{t('pages.backups.restore.blocked')}</Notice>
            ) : (
                <>
                    {restoreBlockedByEncryption && (
                        <Notice tone="error">{t('pages.backups.restore.blockedByEncryption')}</Notice>
                    )}
                    <Stack gap="xs" className="warning-banner">
                        <div>
                            {plan.zev.exists_now
                                ? t('pages.backups.restore.warning', { name: plan.zev.current_name })
                                : t('pages.backups.restore.warningNew', { name: plan.zev.name })}
                        </div>
                        <div>{t('pages.backups.restore.managementWarning')}</div>
                        <div>{t('pages.backups.restore.linkWarning')}</div>
                    </Stack>

                    {forceableConflicts(plan).length > 0 && (
                        <Switch
                            disabled={pending}
                            checked={force}
                            onChange={(event) => setForce(event.currentTarget.checked)}
                            label={t('pages.backups.restore.force')}
                        />
                    )}

                    {plan.zev.exists_now && (
                        <label>
                            <span>{t('pages.backups.restore.safetyDestination')}</span>
                            <select disabled={pending} value={safetyId} onChange={(event) => setSafetyId(event.target.value)}>
                                {enabledDestinations.length === 0 && (
                                    <option value="">{t('pages.backups.jobs.noDestination')}</option>
                                )}
                                {enabledDestinations.map((destination) => (
                                    <option key={destination.id} value={destination.id}>{destination.name}</option>
                                ))}
                            </select>
                            <span className="muted">{t('pages.backups.restore.safetyHint')}</span>
                        </label>
                    )}

                    <label>
                        <span>{t('pages.backups.restore.confirm', { name: confirmWith })}</span>
                        <input
                            disabled={pending}
                            value={confirmText}
                            onChange={(event) => setConfirmText(event.target.value)}
                            autoComplete="off"
                            aria-label={t('pages.backups.restore.confirmLabel')}
                        />
                    </label>

                    <div className="actions-row">
                        <button
                            type="button"
                            className="button button-danger"
                            disabled={!canApply}
                            onClick={() => onApply(force, safetyId)}
                        >
                            <FontAwesomeIcon icon={faRotateLeft} fixedWidth />
                            {t('pages.backups.restore.apply')}
                        </button>
                    </div>
                </>
            )}
        </div>
    )
}

function RestoreHistory({ jobs, loading }: { jobs: RestoreJob[]; loading: boolean }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    if (loading || jobs.length === 0) return null

    const columns: ColumnDef<RestoreJob, unknown>[] = [
        {
            id: 'when',
            accessorFn: (row) => Date.parse(row.started_at ?? row.created_at),
            sortDescFirst: true,
            header: t('pages.backups.restore.columns.when'),
            cell: ({ row }) => formatDateTime(row.original.started_at ?? row.original.created_at, settings),
        },
        {
            id: 'community',
            accessorFn: (row) => row.target_zev_name || row.target_zev_id,
            header: t('pages.backups.restore.community'),
        },
        {
            id: 'backup',
            accessorFn: (row) => row.source_created_at ? Date.parse(row.source_created_at) : undefined,
            sortDescFirst: true,
            sortUndefined: 'last',
            header: t('pages.backups.restore.columns.backup'),
            cell: ({ row }) => row.original.source_created_at
                ? formatDateTime(row.original.source_created_at, settings)
                : row.original.source_description || '—',
        },
        {
            id: 'kind',
            accessorFn: (row) => Number(row.dry_run),
            header: t('pages.backups.restore.columns.kind'),
            cell: ({ row }) => (
                <>
                    {row.original.dry_run ? t('pages.backups.restore.kindPreview') : t('pages.backups.restore.kindRestore')}
                    {row.original.force && (
                        <Badge tone="warning" quiet style={{ marginLeft: '0.4rem' }}>
                            {t('pages.backups.restore.forced')}
                        </Badge>
                    )}
                </>
            ),
        },
        {
            id: 'status',
            accessorFn: (row) => BACKUP_JOB_STATUS_RANK[row.status],
            sortDescFirst: false,
            header: t('pages.backups.jobs.columns.status'),
            cell: ({ row }) => (
                <>
                    <Badge status={row.original.status} domain="backup">
                        {t(`pages.backups.jobs.status.${row.original.status}`)}
                    </Badge>
                    {row.original.status === 'failed' && row.original.error_message && (
                        <div className="muted" style={{ marginTop: '0.25rem', maxWidth: '28rem' }}>
                            {row.original.error_message}
                        </div>
                    )}
                </>
            ),
        },
    ]

    return (
        <div className="page-stack">
            <h4 className="m-0">{t('pages.backups.restore.history')}</h4>
            <div className="table-card">
                <DataTable
                    data={jobs}
                    columns={columns}
                    getRowId={(row) => row.id}
                    initialSorting={[{ id: 'when', desc: true }]}
                />
            </div>
        </div>
    )
}
