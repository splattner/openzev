import { IconActionButton } from '../../components/IconActionButton'
import { createContext, useContext, useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Switch } from '@mantine/core'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faCheck, faPen, faPlug, faPlus, faTrash, faXmark } from '@fortawesome/free-solid-svg-icons'
import { useTranslation } from 'react-i18next'
import {
    createBackupDestination,
    deleteBackupDestination,
    fetchBackupDestinations,
    testBackupDestination,
    updateBackupDestination,
} from '../../lib/api/backups'
import { formatApiError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { useToast } from '../../lib/toast'
import { Badge } from '../../components/Badge'
import { ConfirmDialog, consumeReportedError, useConfirmDialog } from '../../components/ConfirmDialog'
import { DataTable, type CellContext, type ColumnDef } from '../../components/DataTable'
import { FormModal } from '../../components/FormModal'
import type { BackupDestination, BackupStatus } from '../../types/api'
import {
    EMPTY_DESTINATION_FORM,
    buildDestinationPayload,
    destinationTarget,
    destinationToForm,
    type DestinationFormState,
} from './backupHelpers'
import { FormModalCancelButton } from '../../components/FormModalFooter'
import { EmptyState } from '../../components/EmptyState'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'

const DestinationActionsContext = createContext<{
    testingId: string | null
    deleting: boolean
    test: (destination: BackupDestination) => void
    edit: (destination: BackupDestination) => void
    delete: (destination: BackupDestination) => void
} | null>(null)

function DestinationActionsCell({ row }: CellContext<BackupDestination, unknown>) {
    const { t } = useTranslation()
    const actions = useContext(DestinationActionsContext)
    if (!actions) throw new Error('DestinationActionsCell requires DestinationActionsContext')
    const destination = row.original
    return (
        <div className="actions-cell-content">
            <IconActionButton
                label={t('common.editNamed', { name: destination.name })}
                onClick={() => actions.edit(destination)}
            >
                <FontAwesomeIcon icon={faPen} fixedWidth />
            </IconActionButton>
            <button
                type="button"
                className="button button-secondary button-compact"
                disabled={actions.testingId === destination.id}
                onClick={() => actions.test(destination)}
            >
                <FontAwesomeIcon icon={faPlug} fixedWidth />
                {t('pages.backups.destinations.test')}
            </button>
            <IconActionButton
                label={t('common.deleteNamed', { name: destination.name })} danger
                disabled={actions.deleting}
                onClick={() => actions.delete(destination)}
            >
                <FontAwesomeIcon icon={faTrash} fixedWidth />
            </IconActionButton>
        </div>
    )
}

export function BackupDestinationsSection({ status }: { status: BackupStatus | undefined }) {
    const { t, i18n } = useTranslation()
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()

    const [modalOpen, setModalOpen] = useState(false)
    const [editing, setEditing] = useState<BackupDestination | null>(null)
    const [form, setForm] = useState<DestinationFormState>(EMPTY_DESTINATION_FORM)
    const [formError, setFormError] = useState<string | null>(null)
    const [testingId, setTestingId] = useState<string | null>(null)

    const destinationsQuery = useQuery({
        queryKey: queryKeys.backups.destinations(),
        queryFn: fetchBackupDestinations,
    })
    const destinations = destinationsQuery.data ?? []

    const encryptionAvailable = status?.encrypted ?? false
    const environmentCredentials = status?.environment_credentials ?? false

    function refresh() {
        void queryClient.invalidateQueries({ queryKey: queryKeys.backups.destinations() })
        void queryClient.invalidateQueries({ queryKey: queryKeys.backups.status() })
    }

    function closeModal() {
        setModalOpen(false)
        setEditing(null)
        setFormError(null)
    }

    const saveMutation = useMutation({
        mutationFn: () => {
            const payload = buildDestinationPayload(form, editing ?? undefined)
            return editing ? updateBackupDestination(editing.id, payload) : createBackupDestination(payload)
        },
        onSuccess: () => {
            refresh()
            pushToast(t('pages.backups.destinations.saved'), 'success')
            closeModal()
        },
        onError: (error) => setFormError(formatApiError(error)),
    })

    const deleteMutation = useMutation({
        mutationFn: (id: string) => deleteBackupDestination(id),
        onSuccess: () => {
            refresh()
            pushToast(t('pages.backups.destinations.deleted'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error), 'error'),
    })

    async function runTest(destination: BackupDestination) {
        setTestingId(destination.id)
        try {
            await testBackupDestination(destination.id)
            pushToast(t('pages.backups.destinations.testOk', { name: destination.name }), 'success')
        } catch (error) {
            pushToast(
                t('pages.backups.destinations.testFailed', { name: destination.name, reason: formatApiError(error) }),
                'error',
            )
        } finally {
            setTestingId(null)
        }
    }

    function openCreate() {
        setEditing(null)
        setForm(EMPTY_DESTINATION_FORM)
        setFormError(null)
        setModalOpen(true)
    }

    function openEdit(destination: BackupDestination) {
        setEditing(destination)
        setForm(destinationToForm(destination))
        setFormError(null)
        setModalOpen(true)
    }

    function confirmDelete(destination: BackupDestination) {
        confirm({
            title: t('pages.backups.destinations.deleteTitle'),
            message: t('pages.backups.destinations.deleteMessage', { name: destination.name }),
            confirmText: t('common.delete'),
            isDangerous: true,
            onConfirm: () => consumeReportedError(deleteMutation.mutateAsync(destination.id)),
        })
    }

    function update<K extends keyof DestinationFormState>(key: K, value: DestinationFormState[K]) {
        setForm((previous) => ({ ...previous, [key]: value }))
    }

    function submit(event: FormEvent) {
        event.preventDefault()
        setFormError(null)
        saveMutation.mutate()
    }

    const isS3 = form.kind === 's3'
    // The server refuses to store a secret it cannot encrypt, so say so up front
    // rather than letting the admin find out from a rejected save.
    const secretDisabled = !encryptionAvailable

    const collator = new Intl.Collator(i18n?.language, { numeric: true })
    const compareText: ColumnDef<BackupDestination>['sortFn'] = (left, right, id) =>
        collator.compare(left.getValue<string>(id) ?? '', right.getValue<string>(id) ?? '')

    const columns: ColumnDef<BackupDestination, unknown>[] = [
        {
            accessorKey: 'name',
            sortFn: compareText,
            header: t('pages.backups.destinations.columns.name'),
            cell: ({ row }) => <strong>{row.original.name}</strong>,
        },
        {
            accessorKey: 'kind',
            sortFn: compareText,
            header: t('pages.backups.destinations.columns.type'),
            cell: ({ row }) => t(`pages.backups.destinations.kind.${row.original.kind}`),
        },
        {
            id: 'target',
            accessorFn: destinationTarget,
            sortFn: compareText,
            header: t('pages.backups.destinations.columns.target'),
            cell: ({ row }) => (
                <span style={{ display: 'inline-block', minWidth: '12rem', overflowWrap: 'anywhere' }}>
                    {destinationTarget(row.original)}
                </span>
            ),
        },
        {
            id: 'credentials',
            accessorKey: 'credential_mode',
            sortFn: compareText,
            header: t('pages.backups.destinations.columns.credentials'),
            cell: ({ row }) => row.original.kind === 's3'
                ? t(`pages.backups.destinations.credentialMode.${row.original.credential_mode}`)
                : '—',
        },
        {
            id: 'keeps',
            accessorFn: (destination) => destination.retention_count > 0 ? destination.retention_count : Number.MAX_SAFE_INTEGER,
            header: t('pages.backups.destinations.columns.keeps'),
            meta: { numeric: true },
            cell: ({ row }) => row.original.retention_count > 0
                ? t('pages.backups.destinations.keepsN', { count: row.original.retention_count })
                : t('pages.backups.destinations.keepsAll'),
        },
        {
            id: 'status',
            accessorFn: (destination) => destination.enabled ? 1 : 0,
            header: t('pages.backups.destinations.columns.status'),
            cell: ({ row }) => (
                <Badge tone={row.original.enabled ? 'success' : 'neutral'}>
                    {row.original.enabled
                        ? t('pages.backups.destinations.enabled')
                        : t('pages.backups.destinations.disabled')}
                </Badge>
            ),
        },
        {
            id: 'actions',
            header: () => <span className="visually-hidden">{t('common.actions')}</span>,
            enableSorting: false,
            cell: DestinationActionsCell,
        },
    ]

    return (
        <section className="card page-stack">
            <div className="actions-row actions-row-wrap" style={{ justifyContent: 'space-between' }}>
                <div style={{ flex: '1 1 22rem', minWidth: 0 }}>
                    <h3 className="m-0">{t('pages.backups.destinations.title')}</h3>
                    <p className="muted" style={{ margin: '0.25rem 0 0' }}>{t('pages.backups.destinations.description')}</p>
                </div>
                {destinationsQuery.data && destinations.length === 0 ? null : (
                    <button type="button" className="button button-primary" onClick={openCreate}>
                        <FontAwesomeIcon icon={faPlus} fixedWidth />
                        {t('pages.backups.destinations.add')}
                    </button>
                )}
            </div>

            {destinationsQuery.isError && destinationsQuery.data && (
                <Notice tone="warning" onRetry={() => void destinationsQuery.refetch()} isRetrying={destinationsQuery.isFetching}>
                    {t('common.refreshError')}
                </Notice>
            )}
            {destinationsQuery.isLoading ? (
                <PageSkeleton variant="tableRows" />
            ) : destinationsQuery.isError && !destinationsQuery.data ? (
                <Notice tone="error" onRetry={() => void destinationsQuery.refetch()} isRetrying={destinationsQuery.isFetching}>
                    {t('pages.backups.destinations.loadError')}
                </Notice>
            ) : destinations.length === 0 ? (
                <EmptyState
                    titleKey="pages.backups.destinations.emptyTitle"
                    descriptionKey="pages.backups.destinations.emptyDescription"
                    actions={[{ labelKey: 'pages.backups.destinations.add', variant: 'primary', icon: faPlus, onClick: openCreate }]}
                />
            ) : (
                <div className="table-card">
                    <DestinationActionsContext.Provider value={{
                        testingId,
                        deleting: deleteMutation.isPending,
                        test: (destination) => { void runTest(destination) },
                        edit: openEdit,
                        delete: confirmDelete,
                    }}>
                        <DataTable
                            data={destinations}
                            columns={columns}
                            getRowId={(destination) => destination.id}
                            initialSorting={[{ id: 'name', desc: false }]}
                        />
                    </DestinationActionsContext.Provider>
                </div>
            )}

            <FormModal
                isOpen={modalOpen}
                title={editing ? t('pages.backups.form.editTitle') : t('pages.backups.form.createTitle')}
                onClose={closeModal}
            >
                <form onSubmit={submit} className="page-stack">
                    <label>
                        <span>{t('pages.backups.form.name')}</span>
                        <input
                            type="text"
                            value={form.name}
                            onChange={(event) => update('name', event.target.value)}
                            required
                            maxLength={100}
                        />
                    </label>

                    <label>
                        <span>{t('pages.backups.form.kind')}</span>
                        <select
                            value={form.kind}
                            onChange={(event) => update('kind', event.target.value as DestinationFormState['kind'])}
                            disabled={editing !== null}
                        >
                            <option value="local">{t('pages.backups.destinations.kind.local')}</option>
                            <option value="s3">{t('pages.backups.destinations.kind.s3')}</option>
                        </select>
                    </label>

                    {!isS3 && (
                        <label>
                            <span>{t('pages.backups.form.path')}</span>
                            <input
                                type="text"
                                value={form.path}
                                onChange={(event) => update('path', event.target.value)}
                                placeholder="/var/backups/openzev"
                                required
                            />
                            <small className="muted">{t('pages.backups.form.pathHint')}</small>
                        </label>
                    )}

                    {isS3 && (
                        <>
                            <label>
                                <span>{t('pages.backups.form.bucket')}</span>
                                <input
                                    type="text"
                                    value={form.bucket}
                                    onChange={(event) => update('bucket', event.target.value)}
                                    required
                                />
                            </label>
                            <label>
                                <span>{t('pages.backups.form.prefix')}</span>
                                <input
                                    type="text"
                                    value={form.prefix}
                                    onChange={(event) => update('prefix', event.target.value)}
                                    placeholder="openzev/prod"
                                />
                                <small className="muted">{t('pages.backups.form.prefixHint')}</small>
                            </label>
                            <label>
                                <span>{t('pages.backups.form.region')}</span>
                                <input
                                    type="text"
                                    value={form.region}
                                    onChange={(event) => update('region', event.target.value)}
                                    placeholder="eu-central-1"
                                />
                            </label>
                            <label>
                                <span>{t('pages.backups.form.endpointUrl')}</span>
                                <input
                                    type="url"
                                    value={form.endpoint_url}
                                    onChange={(event) => update('endpoint_url', event.target.value)}
                                    placeholder="https://minio.example.com:9000"
                                />
                                <small className="muted">{t('pages.backups.form.endpointHint')}</small>
                            </label>

                            {environmentCredentials && (
                                <div className="info-banner">{t('pages.backups.form.environmentCredentials')}</div>
                            )}

                            <label>
                                <span>{t('pages.backups.form.accessKeyId')}</span>
                                <input
                                    type="text"
                                    value={form.access_key_id}
                                    onChange={(event) => update('access_key_id', event.target.value)}
                                    autoComplete="off"
                                />
                            </label>
                            <label>
                                <span>{t('pages.backups.form.secretAccessKey')}</span>
                                <input
                                    type="password"
                                    value={form.secret_access_key}
                                    onChange={(event) => update('secret_access_key', event.target.value)}
                                    autoComplete="new-password"
                                    disabled={secretDisabled || form.remove_secret}
                                />
                                {secretDisabled ? (
                                    <small className="muted">{t('pages.backups.form.secretNeedsKey')}</small>
                                ) : editing?.has_secret_access_key ? (
                                    <small className="muted">{t('pages.backups.form.secretStoredHint')}</small>
                                ) : (
                                    <small className="muted">{t('pages.backups.form.credentialsHint')}</small>
                                )}
                            </label>
                            {editing?.has_secret_access_key && (
                                <Switch
                                    checked={form.remove_secret}
                                    onChange={(event) => {
                                        const checked = event.currentTarget.checked
                                        setForm((previous) => ({
                                            ...previous,
                                            remove_secret: checked,
                                            secret_access_key: checked ? '' : previous.secret_access_key,
                                        }))
                                    }}
                                    label={t('pages.backups.form.removeSecret')}
                                />
                            )}

                            <label>
                                <span>{t('pages.backups.form.serverSideEncryption')}</span>
                                <select
                                    value={form.server_side_encryption}
                                    onChange={(event) => update('server_side_encryption', event.target.value)}
                                >
                                    <option value="AES256">{t('pages.backups.form.sseAes256')}</option>
                                    <option value="aws:kms">{t('pages.backups.form.sseKms')}</option>
                                    <option value="">{t('pages.backups.form.sseNone')}</option>
                                </select>
                            </label>
                        </>
                    )}

                    <label>
                        <span>{t('pages.backups.form.retention')}</span>
                        <input
                            type="number"
                            min={0}
                            step={1}
                            inputMode="numeric"
                            value={form.retention_count}
                            onChange={(event) => update('retention_count', event.target.value)}
                        />
                        <small className="muted">{t('pages.backups.form.retentionHint')}</small>
                    </label>

                    <Switch
                        checked={form.enabled}
                        onChange={(event) => update('enabled', event.currentTarget.checked)}
                        label={t('pages.backups.form.enabled')}
                    />

                    {formError && <Notice tone="error">{formError}</Notice>}

                    <div className="actions-row actions-row-end actions-row-wrap">
                        <FormModalCancelButton onCancel={closeModal} disabled={saveMutation.isPending} icon={<FontAwesomeIcon icon={faXmark} fixedWidth />} />
                        <button type="submit" className="button button-primary" disabled={saveMutation.isPending}>
                            <FontAwesomeIcon icon={faCheck} fixedWidth />
                            {saveMutation.isPending ? t('common.saving') : editing ? t('common.save') : t('common.create')}
                        </button>
                    </div>
                </form>
            </FormModal>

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
