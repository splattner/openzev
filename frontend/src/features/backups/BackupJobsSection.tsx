import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faCircleInfo, faDownload, faPlay, faShieldHalved, faTrash } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import {
    createBackupJob,
    deleteBackupArtifact,
    downloadBackupArtifact,
    fetchBackupDestinations,
    fetchBackupJobs,
    verifyBackupJob,
} from '../../lib/api/backups'
import { formatApiError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { fetchZevs } from '../../lib/api/zev'
import { formatDateTime, useAppSettings } from '../../lib/appSettings'
import { downloadBlob } from '../../lib/downloadBlob'
import { formatBytes } from '../../lib/numbers'
import { useToast } from '../../lib/toast'
import { Badge } from '../../components/Badge'
import { ConfirmDialog, consumeReportedError, useConfirmDialog } from '../../components/ConfirmDialog'
import { FormFieldError } from '../../components/FormFieldError'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { useFormErrors } from '../../components/useFormErrors'
import { DataTable, type CellContext, type ColumnDef } from '../../components/DataTable'
import type { BackupJob, BackupJobScope, BackupStatus } from '../../types/api'
import { BackupJobDetailsModal } from './BackupJobDetailsModal'
import {
    BACKUP_JOB_STATUS_RANK,
    fileGone,
    hasActiveJob,
    hasFile,
    isBackupCreationBlocked,
    isDownloadable,
    verificationState,
} from './backupHelpers'
import { EmptyState } from '../../components/EmptyState'
import { PageSkeleton } from '../../components/PageSkeleton'

const POLL_MS = 3000
const VERIFICATION_RANK = { failed: 0, checking: 1, never: 2, ok: 3 }

const JobActionsContext = createContext<{
    verifying: boolean
    downloading: boolean
    deleting: boolean
    showDetails: (job: BackupJob) => void
    verify: (job: BackupJob) => void
    download: (job: BackupJob) => void
    deleteFile: (job: BackupJob) => void
} | null>(null)

function JobActionsCell({ row }: CellContext<BackupJob, unknown>) {
    const { t } = useTranslation()
    const actions = useContext(JobActionsContext)
    if (!actions) throw new Error('JobActionsCell requires JobActionsContext')
    const job = row.original
    return (
        <div className="actions-cell-content">
            {job.status === 'completed' && (
                <button
                    type="button"
                    className="button button-secondary button-compact"
                    onClick={() => actions.showDetails(job)}
                >
                    <FontAwesomeIcon icon={faCircleInfo} fixedWidth />
                    {t('pages.backups.jobs.details')}
                </button>
            )}
            {hasFile(job) && (
                <button
                    type="button"
                    className="button button-secondary button-compact"
                    disabled={job.verifying || actions.verifying}
                    onClick={() => actions.verify(job)}
                >
                    <FontAwesomeIcon icon={faShieldHalved} fixedWidth />
                    {t('pages.backups.jobs.check')}
                </button>
            )}
            {isDownloadable(job) && (
                <button
                    type="button"
                    className="button button-secondary button-compact"
                    disabled={actions.downloading}
                    onClick={() => actions.download(job)}
                >
                    <FontAwesomeIcon icon={faDownload} fixedWidth />
                    {t('pages.backups.jobs.download')}
                </button>
            )}
            {hasFile(job) && (
                <button
                    type="button"
                    className="button button-danger button-compact"
                    disabled={actions.deleting}
                    onClick={() => actions.deleteFile(job)}
                >
                    <FontAwesomeIcon icon={faTrash} fixedWidth />
                    {t('pages.backups.jobs.deleteFile')}
                </button>
            )}
        </div>
    )
}

export function BackupJobsSection({ status }: { status: BackupStatus | undefined }) {
    const { t, i18n } = useTranslation()
    const { settings } = useAppSettings()
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()

    const [showStart, setShowStart] = useState(false)
    const [scope, setScope] = useState<BackupJobScope>('instance')
    const [zevId, setZevId] = useState('')
    const [destinationId, setDestinationId] = useState('')
    const [detailJob, setDetailJob] = useState<BackupJob | null>(null)

    const destinationsQuery = useQuery({
        queryKey: queryKeys.backups.destinations(),
        queryFn: fetchBackupDestinations,
    })
    const zevsQuery = useQuery({ queryKey: queryKeys.zev.list(), queryFn: fetchZevs })
    const jobsQuery = useQuery({
        queryKey: queryKeys.backups.jobs(),
        queryFn: fetchBackupJobs,
        // Poll only while something is in flight, so an idle tab makes no requests.
        refetchInterval: (query) => (hasActiveJob(query.state.data) ? POLL_MS : false),
    })

    const enabledDestinations = (destinationsQuery.data ?? []).filter((destination) => destination.enabled)
    const zevs = zevsQuery.data ?? []
    const jobs = jobsQuery.data ?? []

    // The status card (last backup, encryption) reads different data than the
    // list, so refresh it once running work has finished.
    const wasActive = useRef(false)
    const active = hasActiveJob(jobsQuery.data)
    useEffect(() => {
        if (wasActive.current && !active) {
            void queryClient.invalidateQueries({ queryKey: queryKeys.backups.status() })
        }
        wasActive.current = active
    }, [active, queryClient])

    // Default to the first enabled destination, and recover if the chosen one is
    // deleted or disabled underneath the form.
    const selectedDestination = enabledDestinations.some((d) => d.id === destinationId)
        ? destinationId
        : (enabledDestinations[0]?.id ?? '')

    const errors = useFormErrors()
    const startMutation = useMutation({
        mutationFn: () =>
            createBackupJob({
                scope,
                destination_id: selectedDestination,
                ...(scope === 'zev' ? { zev_id: zevId } : {}),
            }),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.backups.jobs() })
            setShowStart(false)
            pushToast(t('pages.backups.jobs.queued'), 'success')
        },
        onError: (error) => {
            errors.showApiError(error, t('common.error'), ['scope', 'zev_id', 'destination_id'])
            void queryClient.invalidateQueries({ queryKey: queryKeys.backups.status() })
        },
    })


    const verifyMutation = useMutation({
        mutationFn: (job: BackupJob) => verifyBackupJob(job.id),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.backups.jobs() })
            pushToast(t('pages.backups.jobs.checkQueued'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error), 'error'),
    })

    const deleteFileMutation = useMutation({
        mutationFn: (job: BackupJob) => deleteBackupArtifact(job.id),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.backups.jobs() })
            pushToast(t('pages.backups.jobs.fileDeleted'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error), 'error'),
    })

    const askToDeleteFile = (job: BackupJob) =>
        confirm({
            title: t('pages.backups.jobs.deleteFileTitle'),
            message: t('pages.backups.jobs.deleteFileMessage', { name: job.archive_name }),
            confirmText: t('pages.backups.jobs.deleteFile'),
            isDangerous: true,
            onConfirm: () => consumeReportedError(deleteFileMutation.mutateAsync(job)),
        })

    const downloadMutation = useMutation({
        mutationFn: async (job: BackupJob) => downloadBlob(await downloadBackupArtifact(job.id), job.archive_name),
        onError: () => pushToast(t('pages.backups.jobs.downloadFailed'), 'error'),
    })

    const blocked = isBackupCreationBlocked(status)
    const blockedMessage = blocked && status
        ? status.encryption_key_problem
            ? t('pages.backups.jobs.blockedKeyProblem', { problem: status.encryption_key_problem })
            : t('pages.backups.jobs.blocked')
        : null
    // Arriving destinations can change the automatic default without editing the draft.
    const dirty = scope !== 'instance' || selectedDestination !== (enabledDestinations[0]?.id ?? '')
    const scopeField = errors.field('scope')
    const communityField = errors.field('zev_id')
    const destinationField = errors.field('destination_id')
    const canStart =
        !!selectedDestination && (scope === 'instance' || !!zevId) && !startMutation.isPending && !blocked

    const collator = new Intl.Collator(i18n?.language, { numeric: true })
    const compareText: ColumnDef<BackupJob>['sortFn'] = (left, right, id) =>
        collator.compare(left.getValue<string>(id) ?? '', right.getValue<string>(id) ?? '')

    const columns: ColumnDef<BackupJob, unknown>[] = [
        {
            id: 'created',
            accessorFn: (job) => Date.parse(job.started_at ?? job.created_at),
            sortDescFirst: true,
            header: t('pages.backups.jobs.columns.created'),
            cell: ({ row }) => formatDateTime(row.original.started_at ?? row.original.created_at, settings),
        },
        {
            id: 'scope',
            accessorFn: (job) => job.scope === 'zev' ? job.zev_name || 'zev' : 'instance',
            sortFn: compareText,
            header: t('pages.backups.jobs.columns.scope'),
            cell: ({ row }) => {
                const job = row.original
                return (
                    <>
                        {job.scope === 'zev'
                            ? job.zev_name || t('pages.backups.jobs.scopeZev')
                            : t('pages.backups.jobs.scopeInstance')}
                        {job.trigger !== 'manual' && (
                            <Badge tone="neutral" style={{ marginLeft: '0.4rem' }}>
                                {t(`pages.backups.jobs.trigger.${job.trigger}`)}
                            </Badge>
                        )}
                    </>
                )
            },
        },
        {
            id: 'destination',
            accessorFn: (job) => job.destination_name,
            sortFn: compareText,
            header: t('pages.backups.jobs.columns.destination'),
            cell: ({ row }) => row.original.destination_name || '—',
        },
        {
            id: 'status',
            accessorFn: (job) => BACKUP_JOB_STATUS_RANK[job.status],
            sortDescFirst: false,
            header: t('pages.backups.jobs.columns.status'),
            cell: ({ row }) => {
                const job = row.original
                return (
                    <>
                        <Badge status={job.status} domain="backup">
                            {t(`pages.backups.jobs.status.${job.status}`)}
                        </Badge>
                        {fileGone(job) && (
                            <div className="muted" style={{ marginTop: '0.25rem' }}>
                                {t(`pages.backups.jobs.fileGone.${job.artifact_deleted_reason || 'manual'}`)}
                            </div>
                        )}
                        {hasFile(job) && job.file_expires_at && (
                            <div className="muted" style={{ marginTop: '0.25rem' }}>
                                {t('pages.backups.jobs.expires', { date: formatDateTime(job.file_expires_at, settings) })}
                            </div>
                        )}
                        {job.status === 'failed' && job.error_message && (
                            <div className="muted" style={{ marginTop: '0.25rem', maxWidth: '28rem' }}>
                                {job.error_message}
                            </div>
                        )}
                    </>
                )
            },
        },
        {
            id: 'size',
            // Missing sizes follow known sizes on the first, descending sort.
            accessorFn: (job) => job.archive_bytes ?? -1,
            header: t('pages.backups.jobs.columns.size'),
            meta: { numeric: true },
            cell: ({ row }) => row.original.archive_bytes != null ? formatBytes(row.original.archive_bytes) : '—',
        },
        {
            id: 'encryption',
            accessorFn: (job) => job.status === 'completed' ? (job.encrypted ? 1 : 0) : -1,
            header: t('pages.backups.jobs.columns.encryption'),
            cell: ({ row }) => {
                const job = row.original
                if (job.status !== 'completed') return '—'
                return (
                    <Badge tone={job.encrypted ? 'success' : 'warning'} quiet={!job.encrypted}>
                        {job.encrypted
                            ? t('pages.backups.jobs.encrypted')
                            : t('pages.backups.jobs.notEncrypted')}
                    </Badge>
                )
            },
        },
        {
            id: 'integrity',
            accessorFn: (job) => job.status !== 'completed' || fileGone(job) ? 4 : VERIFICATION_RANK[verificationState(job)],
            sortDescFirst: false,
            header: t('pages.backups.jobs.columns.integrity'),
            cell: ({ row }) => {
                const job = row.original
                return job.status !== 'completed' || fileGone(job)
                    ? '—'
                    : <VerificationBadge job={job} />
            },
        },
        {
            id: 'actions',
            header: () => <span className="visually-hidden">{t('common.actions')}</span>,
            enableSorting: false,
            cell: JobActionsCell,
        },
    ]

    return (
        <section className="card page-stack">
            <div>
                <h3 className="m-0">{t('pages.backups.jobs.title')}</h3>
                <p className="muted" style={{ margin: '0.25rem 0 0' }}>
                    {t('pages.backups.jobs.description', { command: 'python manage.py openzev_backup' })}
                </p>
            </div>

            <div className="actions-row">
                <button className="button button-primary" type="button" disabled={blocked} onClick={() => {
                    errors.reset()
                    setScope('instance')
                    setZevId('')
                    setDestinationId('')
                    setShowStart(true)
                }}>
                    <FontAwesomeIcon icon={faPlay} fixedWidth />
                    {t('pages.backups.jobs.backUpNow')}
                </button>
            </div>
            {blockedMessage && <Notice tone="error" role="status">{blockedMessage}</Notice>}

            {jobsQuery.isError && jobsQuery.data && (
                <Notice tone="warning" onRetry={() => void jobsQuery.refetch()} isRetrying={jobsQuery.isFetching}>
                    {t('common.refreshError')}
                </Notice>
            )}
            {jobsQuery.isLoading ? (
                <PageSkeleton variant="tableRows" />
            ) : jobsQuery.isError && !jobsQuery.data ? (
                <Notice tone="error" onRetry={() => void jobsQuery.refetch()} isRetrying={jobsQuery.isFetching}>
                    {t('pages.backups.jobs.loadError')}
                </Notice>
            ) : jobs.length === 0 ? (
                <EmptyState titleKey="pages.backups.jobs.emptyTitle" />
            ) : (
                <div className="table-card">
                    <JobActionsContext.Provider value={{
                        verifying: verifyMutation.isPending,
                        downloading: downloadMutation.isPending,
                        deleting: deleteFileMutation.isPending,
                        showDetails: setDetailJob,
                        verify: (job) => verifyMutation.mutate(job),
                        download: (job) => downloadMutation.mutate(job),
                        deleteFile: (job) => { void askToDeleteFile(job) },
                    }}>
                        <DataTable
                            data={jobs}
                            columns={columns}
                            getRowId={(job) => job.id}
                            initialSorting={[{ id: 'created', desc: true }]}
                        />
                    </JobActionsContext.Provider>
                </div>
            )}

            <FormModal
                isOpen={showStart}
                title={t('pages.backups.jobs.backUpNow')}
                onClose={() => setShowStart(false)}
                size="xs"
                dirty={dirty}
                saving={startMutation.isPending}
            >
                <form id={errors.formId} className="page-stack" onSubmit={(event) => {
                    event.preventDefault()
                    if (!canStart) return
                    errors.reset()
                    startMutation.mutate()
                }}>
                    <fieldset className="form-grid" disabled={startMutation.isPending}>
                        <label className="grid-span-full">
                            <span>{t('pages.backups.jobs.scope')}</span>
                            <select
                                value={scope}
                                onChange={(event) => { setScope(event.target.value as BackupJobScope); errors.clearField('scope'); errors.clearField('zev_id') }}
                                {...scopeField.controlProps}
                            >
                                <option value="instance">{t('pages.backups.jobs.scopeInstance')}</option>
                                <option value="zev">{t('pages.backups.jobs.scopeZev')}</option>
                            </select>
                            <FormFieldError {...scopeField} />
                        </label>

                        {scope === 'zev' && (
                            <label className="grid-span-full">
                                <span>{t('pages.backups.jobs.zev')}</span>
                                <select
                                    value={zevId}
                                    onChange={(event) => { setZevId(event.target.value); errors.clearField('zev_id') }}
                                    {...communityField.controlProps}
                                >
                                    <option value="">{t('pages.backups.jobs.selectZev')}</option>
                                    {zevs.map((zev) => (
                                        <option key={zev.id} value={zev.id}>{zev.name}</option>
                                    ))}
                                </select>
                                <FormFieldError {...communityField} />
                            </label>
                        )}

                        <label className="grid-span-full">
                            <span>{t('pages.backups.jobs.destination')}</span>
                            <select
                                value={selectedDestination}
                                onChange={(event) => { setDestinationId(event.target.value); errors.clearField('destination_id') }}
                                disabled={enabledDestinations.length === 0}
                                {...destinationField.controlProps}
                            >
                                {enabledDestinations.length === 0 && (
                                    <option value="">{t('pages.backups.jobs.noDestination')}</option>
                                )}
                                {enabledDestinations.map((destination) => (
                                    <option key={destination.id} value={destination.id}>{destination.name}</option>
                                ))}
                            </select>
                            <FormFieldError {...destinationField} />
                        </label>
                    </fieldset>

                    {blockedMessage && <Notice tone="error">{blockedMessage}</Notice>}
                    {errors.message && <Notice tone="error">{errors.message}</Notice>}
                    <FormModalFooter
                        onCancel={() => setShowStart(false)}
                        isPending={startMutation.isPending}
                        disabled={!canStart}
                        submitLabel={t('pages.backups.jobs.backUpNow')}
                    />
                </form>
            </FormModal>
            <BackupJobDetailsModal job={detailJob} onClose={() => setDetailJob(null)} />

            {dialog && (
                <ConfirmDialog
                    title={dialog.title}
                    message={dialog.message}
                    confirmText={dialog.confirmText}
                    isDangerous={dialog.isDangerous}
                    isLoading={dialogLoading}
                    onConfirm={handleConfirm}
                    onCancel={handleCancel}
                />
            )}
        </section>
    )
}

/** The result of the last check of a backup's stored file. A failure names why. */
function VerificationBadge({ job }: { job: BackupJob }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const state = verificationState(job)

    const badge = <Badge status={state} domain="verification">{t(`pages.backups.jobs.verification.${state}`)}</Badge>
    if (state === 'checking' || state === 'never') return badge
    return (
        <>
            {badge}
            <div className="muted" style={{ marginTop: '0.25rem', maxWidth: '20rem', overflowWrap: 'anywhere' }}>
                {job.verified_at ? formatDateTime(job.verified_at, settings) : ''}
                {state === 'failed' && job.verification_message && <div>{job.verification_message}</div>}
            </div>
        </>
    )
}
