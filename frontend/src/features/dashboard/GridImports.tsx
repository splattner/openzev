import { useState, type ReactNode } from 'react'
import axios from 'axios'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faPen, faTrash } from '@fortawesome/free-solid-svg-icons'
import { CivilDateInput } from '../../components/CivilDateInput'
import { ConfirmDialog, useConfirmDialog } from '../../components/ConfirmDialog'
import { Disclosure } from '../../components/Disclosure'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { IconActionButton } from '../../components/IconActionButton'
import { Notice } from '../../components/Notice'
import { PageState } from '../../components/PageState'
import { TablePaginationFooter } from '../../components/TablePaginationFooter'
import { Toolbar } from '../../components/Toolbar'
import { fetchBoundaryInventory, updateReconciliationProfile, uploadBoundaryReadings, withdrawBoundaryReadings } from '../../lib/api/boundary'
import { requestFailureMessage } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatDateTime, formatShortDate, useAppSettings } from '../../lib/appSettings'
import { useAuth } from '../../lib/auth'
import { downloadBlob } from '../../lib/downloadBlob'
import { useManagedZev } from '../../lib/managedZev'
import { formatMeteringTimestamp } from '../../lib/meteringLabels'
import { formatBytes } from '../../lib/numbers'
import { useToast } from '../../lib/toast'
import type { WriteScopeGuard } from '../../lib/useWriteScope'
import type { BoundaryImport, BoundaryInventory } from '../../types/api'

// Mirrors MAX_GRID_BYTES in backend/metering/boundary.py.
const MAX_GRID_BYTES = 8 * 1024 * 1024
const CSV_SAMPLE = 'meter_id,start,import_kwh,export_kwh,quality\nCH123,2026-01-01T00:00:00+01:00,1.25,0,W'

type Guard = WriteScopeGuard<string>
type Meter = BoundaryInventory['meters'][number]

function useBoundaryWrite<T, R extends BoundaryImport | void>(
    guard: Guard, send: (zevId: string, input: T) => Promise<R>, onSaved?: () => void,
) {
    const client = useQueryClient()
    const { isCurrentSession } = useAuth()
    return useMutation({
        onMutate: () => isCurrentSession,
        mutationFn: ({ scope, input }: { scope: Guard['scope']; input: T }) => {
            guard.assertWritable(scope)
            return send(scope.selectedZevId, input)
        },
        onError: (error, { scope }, sameSession) => {
            if (sameSession?.() && axios.isAxiosError(error) && error.response?.status === 409) {
                void client.invalidateQueries({ queryKey: queryKeys.metering.gridBalance(scope.selectedZevId) })
            }
        },
        onSuccess: (result, { scope }, sameSession) => {
            if (!sameSession?.() || (result && result.preview_token)) return
            void client.invalidateQueries({ queryKey: queryKeys.metering.gridBalance(scope.selectedZevId) })
            if (guard.isCurrent(scope)) onSaved?.()
        },
    })
}

export function ProfileDialog({ meter, guard, close }: { meter: Meter; guard: Guard; close: () => void }) {
    const { t } = useTranslation()
    const [from, setFrom] = useState(meter.valid_from)
    const [to, setTo] = useState(meter.valid_to)
    const [signed, setSigned] = useState(meter.signed)
    const dirty = from !== meter.valid_from || to !== meter.valid_to || signed !== meter.signed
    const save = useBoundaryWrite(guard, updateReconciliationProfile, close)
    return (
        <FormModal isOpen title={t('pages.gridBalance.settings', { meter: meter.meter_id })}
            onClose={close} dirty={dirty} saving={save.isPending}>
            <form className="form-grid" onSubmit={event => {
                event.preventDefault()
                if (dirty && !save.isPending) save.mutate({
                    scope: guard.scope, input: { id: meter.id, valid_from: from, valid_to: to, signed },
                })
            }}>
                <p className="form-section-note grid-span-full">{t('pages.gridBalance.service')}</p>
                <label>
                    <span>{t('pages.gridBalance.from')}</span>
                    <CivilDateInput value={from} onChange={setFrom} maxDate={to ?? undefined} disabled={save.isPending} />
                </label>
                <label>
                    <span>{t('pages.gridBalance.to')}</span>
                    <CivilDateInput value={to} onChange={setTo} minDate={from ?? undefined} disabled={save.isPending} />
                </label>
                {meter.meter_type === 'bidirectional' && <label className="grid-span-full">
                    <span>{t('pages.gridBalance.streams')}</span>
                    <select value={signed ? 'signed' : 'paired'} disabled={save.isPending} onChange={event => setSigned(event.target.value === 'signed')}>
                        <option value="paired">{t('pages.gridBalance.paired')}</option>
                        <option value="signed">{t('pages.gridBalance.signed')}</option>
                    </select>
                </label>}
                {save.isError && <div className="grid-span-full"><Notice tone="error">
                    {requestFailureMessage(save.error, t) ?? t('pages.gridBalance.profileError')}
                </Notice></div>}
                {(from || to || signed) && <button type="button" className="button button-secondary button-compact boundary-reset"
                    disabled={save.isPending} onClick={() => { setFrom(null); setTo(null); setSigned(false) }}>
                    {t('pages.gridBalance.reset')}
                </button>}
                <FormModalFooter onCancel={close} disabled={!dirty} isPending={save.isPending} />
            </form>
        </FormModal>
    )
}

export function GridImportDialog({ guard, close, saved }: { guard: Guard; close: () => void; saved: () => void }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { pushToast } = useToast()
    const { selectedZev } = useManagedZev()
    const connection = selectedZev?.id === guard.scope.selectedZevId && selectedZev.grid_connection_point
    const [file, setFile] = useState<File | null>(null)
    const { dialog, confirm, handleConfirm, handleCancel } = useConfirmDialog()
    const upload = useBoundaryWrite(guard,
        (zevId, { file, token }: { file: File; token?: string }) => uploadBoundaryReadings(zevId, file, token),
        () => {
            saved()
            pushToast(t('pages.gridBalance.imported'), 'success')
            close()
        },
    )
    const preview = upload.data
    const unchanged = preview && preview.added + preview.changed === 0
    const tooLarge = !!file && file.size > MAX_GRID_BYTES
    function submit() {
        if (!file || upload.isPending || tooLarge || unchanged) return
        const run = () => upload.mutate({ scope: guard.scope, input: { file, token: preview?.preview_token } })
        if (preview?.changed) {
            confirm({
                title: t('pages.gridBalance.replace'),
                message: t('pages.gridBalance.replaceMessage', { count: preview.changed, meter: preview.meter_id }),
                confirmText: t('pages.gridBalance.import'),
                isDangerous: true,
                onConfirm: run,
            })
        } else run()
    }
    return (
        <FormModal isOpen title={t('pages.gridBalance.import')} onClose={close} dirty={!!file} saving={upload.isPending}>
            <form className="form-section boundary-form" onSubmit={event => { event.preventDefault(); submit() }}>
                <label>
                    <span>{t('pages.gridBalance.file')}</span>
                    <input type="file" accept=".csv,text/csv" required disabled={upload.isPending} onChange={event => {
                        upload.reset()
                        const selected = event.target.files?.[0] ?? null
                        setFile(selected)
                        if (selected && selected.size <= MAX_GRID_BYTES) {
                            upload.mutate({ scope: guard.scope, input: { file: selected } })
                        }
                    }} />
                </label>
                {tooLarge && <Notice tone="error">{t('pages.imports.wizard.fileTooLarge', {
                    size: formatBytes(file.size), limit: formatBytes(MAX_GRID_BYTES),
                })}</Notice>}
                {upload.isError && <Notice tone="error">
                    {axios.isAxiosError(upload.error) && upload.error.response?.status === 413
                        ? t('pages.gridBalance.limit')
                        : requestFailureMessage(upload.error, t) ?? t('common.error')}
                </Notice>}
                {preview && <div role="status">
                    <strong>{preview.meter_id}</strong>
                    <p>{t('pages.gridBalance.times', {
                        range: [...new Set([preview.first, preview.last])]
                            .map(value => formatMeteringTimestamp(value, settings)).join(' – '),
                    })}</p>
                    <p>{t('pages.gridBalance.summary', {
                        added: preview.added, changed: preview.changed, unchanged: preview.unchanged, estimated: preview.estimated,
                    })}</p>
                    {unchanged && <p>{t('pages.gridBalance.unchanged')}</p>}
                </div>}
                {!preview && <>
                    <p className="form-section-note">{t('pages.gridBalance.format')}</p>
                    <code>{CSV_SAMPLE}</code>
                    <ul className="form-section-note boundary-format">
                        {['formatFile', 'formatTime', 'formatEnergy', 'formatQuality'].map(key =>
                            <li key={key}>{t(`pages.gridBalance.${key}`)}</li>)}
                        {connection && <li>{t('pages.gridBalance.connection', { id: connection })}</li>}
                    </ul>
                    <div><button type="button" className="button button-secondary button-compact"
                        onClick={() => downloadBlob(new Blob([CSV_SAMPLE.split('\n')[0] + '\n'], { type: 'text/csv' }), 'grid.csv')}>
                        {t('pages.gridBalance.template')}
                    </button></div>
                </>}
                <FormModalFooter onCancel={close} disabled={!file || tooLarge || unchanged || (!preview && !upload.isError)} isPending={upload.isPending}
                    pendingLabel={t('common.processing')} submitLabel={t(preview ? 'pages.gridBalance.import' : 'pages.gridBalance.preview')} />
            </form>
            {dialog && <ConfirmDialog {...dialog} onCancel={handleCancel} onConfirm={handleConfirm} />}
        </FormModal>
    )
}

function useInventory(zevId: string, page: number) {
    return useQuery({
        queryKey: queryKeys.metering.boundary(zevId, page),
        queryFn: () => fetchBoundaryInventory(zevId, page),
    })
}

function InventoryState({ inventory, children }: { inventory: ReturnType<typeof useInventory>; children: ReactNode }) {
    const { t } = useTranslation()
    return <PageState isLoading={inventory.isLoading} isError={inventory.isLoadingError} skeleton="lines"
        isRetrying={inventory.isFetching} onRetry={() => void inventory.refetch()}>
        {inventory.isRefetchError && <Notice tone="warning" onRetry={() => void inventory.refetch()}
            isRetrying={inventory.isFetching}>{t('common.refreshError')}</Notice>}
        {children}
    </PageState>
}

function GridImportHistory({ guard, saved }: { guard: Guard; saved: () => void }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { selectedZevId, canWrite } = guard.scope
    const [upload, setUpload] = useState(false)
    const { dialog, confirm, handleConfirm, handleCancel, isLoading } = useConfirmDialog()
    const [page, setPage] = useState(1)
    const inventory = useInventory(selectedZevId, page)
    const withdraw = useBoundaryWrite(guard, withdrawBoundaryReadings)
    const { batches = [], batch_count = 0 } = inventory.data ?? {}
    return <InventoryState inventory={inventory}>
        {canWrite && <Toolbar actions={<button type="button" className="button button-secondary"
            onClick={() => setUpload(true)}>{t('pages.gridBalance.import')}</button>} />}
        {withdraw.isError && <Notice tone="error">{requestFailureMessage(withdraw.error, t) ?? t('common.error')}</Notice>}
        {batches.length ? <>
            {batches.map(batch => <div key={batch.batch_id} className="boundary-row">
                <div>
                    <strong>{batch.filename}</strong>
                    <div className="muted">
                        {batch.meter_id} · {formatDateTime(batch.created_at, settings)} · {batch.count
                            ? t('pages.gridBalance.active', { count: batch.count }) : t('pages.gridBalance.inactive')}
                    </div>
                </div>
                {canWrite && batch.count > 0 && <IconActionButton danger disabled={withdraw.isPending}
                    label={t('pages.gridBalance.withdrawNamed', { file: batch.filename })} onClick={() => confirm({
                        title: t('pages.gridBalance.withdraw'),
                        message: t('pages.gridBalance.withdrawMessage', {
                            file: batch.filename, meter: batch.meter_id, count: batch.count,
                        }),
                        confirmText: t('pages.gridBalance.remove'), isDangerous: true,
                        onConfirm: () => withdraw.mutate({ scope: guard.scope, input: batch }),
                    })}>
                    <FontAwesomeIcon icon={faTrash} fixedWidth />
                </IconActionButton>}
            </div>)}
            <TablePaginationFooter pageIndex={(inventory.data?.page ?? page) - 1} pageSize={10}
                rowCount={batch_count} loading={inventory.isFetching} onPageChange={index => setPage(index + 1)} />
        </> : <p className="muted">{t('pages.gridBalance.noImports')}</p>}
        {upload && <GridImportDialog guard={guard} close={() => setUpload(false)} saved={() => { setPage(1); saved() }} />}
        {dialog && <ConfirmDialog {...dialog} isLoading={isLoading} onCancel={handleCancel} onConfirm={handleConfirm} />}
    </InventoryState>
}

function InternalMeters({ guard }: { guard: Guard }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { selectedZevId, canWrite } = guard.scope
    const [edit, setEdit] = useState<Meter | null>(null)
    const inventory = useInventory(selectedZevId, 1)
    const { meters = [] } = inventory.data ?? {}
    return <InventoryState inventory={inventory}>
        {meters.length ? meters.map(meter => <div key={meter.id} className="boundary-row">
            <div>
                <strong>{meter.meter_id}</strong>
                <div className="muted">
                    {meter.valid_from || meter.valid_to
                        ? [meter.valid_from, meter.valid_to].map(date => date ? formatShortDate(date, settings) : '…').join(' – ')
                        : t('pages.gridBalance.allDates')}
                    {meter.meter_type === 'bidirectional' && ` · ${t(meter.signed ? 'pages.gridBalance.signed' : 'pages.gridBalance.paired')}`}
                </div>
            </div>
            {canWrite && <IconActionButton label={t('common.editNamed', { name: meter.meter_id })} onClick={() => setEdit(meter)}>
                <FontAwesomeIcon icon={faPen} fixedWidth />
            </IconActionButton>}
        </div>) : <p className="muted">{t('pages.gridBalance.noInternal')}</p>}
        {edit && <ProfileDialog meter={edit} guard={guard} close={() => setEdit(null)} />}
    </InventoryState>
}

/** What the check compares. It stays reachable while the report itself loads or fails. */
export function GridSources({ guard, onImported }: { guard: Guard; onImported: () => void }) {
    const { t } = useTranslation()
    return <section className="card grid-sources">
        <Disclosure lazy summary={t('pages.gridBalance.history')}>
            <GridImportHistory guard={guard} saved={onImported} />
        </Disclosure>
        <Disclosure lazy summary={t('pages.gridBalance.internal')}>
            <InternalMeters guard={guard} />
        </Disclosure>
    </section>
}
