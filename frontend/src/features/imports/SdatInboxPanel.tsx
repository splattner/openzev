import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { CivilDateInput } from '../../components/CivilDateInput'
import { ConfirmDialog, useConfirmDialog } from '../../components/ConfirmDialog'
import { Disclosure } from '../../components/Disclosure'
import { Notice } from '../../components/Notice'
import { apiErrorPayload, requestFailureMessage } from '../../lib/api/errors'
import { invalidateReadingQueries } from '../../lib/api/invalidateReadingQueries'
import { queryKeys } from '../../lib/api/queryKeys'
import { fetchSdatInbox, sdatAction } from '../../lib/api/sdatIntakes'
import { createNonImportedMeterId, fetchMeteringPoints } from '../../lib/api/zev'
import { formatDateTime, useAppSettings } from '../../lib/appSettings'
import { formatBytes } from '../../lib/numbers'
import type { ImportLog, SdatIntake } from '../../types/api'
import { uploadSdat, UploadMismatch, UploadSizeError } from './sdatUpload'

type Props = {
    accountId: number
    zevId: string
    canWrite: boolean
    importLogs: ImportLog[]
    onOpenProtocol: (log: ImportLog) => void
}

// Codes from the API that tell people what to do next. Anything else stays with the operator.
const reasons: Record<string, string> = {
    checksum: 'checksum',
    invalid_envelope: 'invalidFile', invalid_gzip: 'invalidFile', invalid_schema: 'invalidFile', invalid_xml: 'invalidFile',
    exchange_point: 'exchangePoint',
    file_too_large: 'tooLarge', projection_too_large: 'tooLarge', xml_limit: 'tooLarge',
    future_document: 'futureDocument',
    wrong_edition: 'wrongEdition',
    wrong_period: 'wrongPeriod',
    wrong_route: 'wrongRoute',
    routing: 'notCovered',
    not_authorised: 'waitsForApproval',
    uploader_access: 'uploaderAccess',
    mapping_changed: 'mappingChanged',
    original_expired: 'originalExpired',
}

// ImportsContent remounts this panel when the account, community or write access changes.
export function SdatInboxPanel({ accountId, zevId, canWrite, importLogs, onOpenProtocol }: Props) {
    const { t } = useTranslation()
    const label = (key: string) => t(`pages.imports.inbox.${key}`)
    const progress = (item: SdatIntake) => t('pages.imports.inbox.progress', {
        offset: formatBytes(item.offset), total: formatBytes(item.length),
    })
    const reference = (item: SdatIntake) => item.id.slice(0, 8)
    const { settings } = useAppSettings()
    const client = useQueryClient()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading } = useConfirmDialog()
    const [start, setStart] = useState<string | null>(null)
    const [end, setEnd] = useState<string | null>(null)
    const [busy, setBusy] = useState<'upload' | 'action' | false>(false)
    const [error, setError] = useState('')
    const [invalidProof, setInvalidProof] = useState(false)
    const proof = useRef<HTMLInputElement>(null)
    useEffect(() => { if (invalidProof) proof.current?.focus() }, [invalidProof])
    const [uploading, setUploading] = useState<SdatIntake | null>(null)
    const active = useRef<AbortController | null>(null)
    useLayoutEffect(() => () => active.current?.abort(), [])

    const inbox = useQuery({
        queryKey: queryKeys.metering.sdatInbox(accountId, zevId, canWrite),
        queryFn: ({ signal }) => fetchSdatInbox(zevId, signal),
        gcTime: 0,
        refetchInterval: query => !query.state.error && query.state.data?.items.some(item =>
            item.state === 'queued' || item.state === 'inspecting' || item.processing) ? 3000 : false,
    })
    // Refresh once when the worker publishes a result, including a rejected import's protocol.
    const completed = useRef<Set<string> | null>(null)
    useEffect(() => {
        if (!inbox.data?.items || inbox.isError) return
        const results = inbox.data.items.flatMap(item => item.consumed_at && item.result_id ? [item.result_id] : [])
        const previous = completed.current
        completed.current = new Set(results)
        if (previous && results.some(id => !previous.has(id))) invalidateReadingQueries(client)
    }, [client, inbox.data, inbox.isError])
    const routes = inbox.data?.routes ?? []
    const items = inbox.data?.items ?? []
    const points = useQuery({
        queryKey: queryKeys.metering.points(zevId),
        queryFn: () => fetchMeteringPoints(zevId),
        enabled: canWrite && items.some(item => item.actions.includes('map')),
    })

    async function run(operation: (signal: AbortSignal) => Promise<unknown>, form?: HTMLFormElement) {
        if (!canWrite || active.current) return
        const controller = new AbortController()
        active.current = controller
        setBusy(form ? 'upload' : 'action')
        setError('')
        setInvalidProof(false)
        try {
            await operation(controller.signal)
            if (!controller.signal.aborted) form?.reset()
        } catch (err) {
            if (controller.signal.aborted) return
            const payload = apiErrorPayload(err)
            if (payload?.receipt_ref) setInvalidProof(true)
            else if (payload?.code === 'capacity') setError(label('capacity'))
            else if (err instanceof UploadMismatch) setError(label('mismatch'))
            else if (err instanceof UploadSizeError) setError(label('size'))
            else setError(requestFailureMessage(err, t) ?? label('problem'))
        } finally {
            active.current = null
            setBusy(false)
            setUploading(null)
            if (!controller.signal.aborted) void inbox.refetch()
        }
    }

    function submit(event: FormEvent<HTMLFormElement>, existing?: SdatIntake) {
        event.preventDefault()
        const form = event.currentTarget
        const data = new FormData(form)
        const file = data.get('file')
        if (!(file instanceof File)) return
        if (!existing && (!start || !end || start > end)) {
            setError(label('dates'))
            return
        }
        const target = existing ?? {
            zev_id: zevId, route_id: String(data.get('route')),
            period_start: start ?? '', period_end: end ?? '',
            receipt_ref: String(data.get('proof')).trim() || undefined,
        }
        void run(signal => uploadSdat(file, target, signal, setUploading), form)
    }

    function status(item: SdatIntake) {
        if (item.consumed_at) return item.consumer_error === 'readings_rejected'
            ? t('pages.imports.protocol.outcome.rejected') : label('processed')
        if (item.consumer_error === 'not_authorised') return label('waiting')
        if (['uploader_access', 'mapping_changed'].includes(item.consumer_error)) return label('onHold')
        if (item.consumer_error) return label('consumerFailed')
        return label(item.processing ? 'processing' : item.state)
    }

    function skipSource(source: string) {
        confirm({
            title: label('skipTitle'),
            message: t('pages.imports.inbox.skipWarning', { reference: source }),
            confirmText: label('skip'),
            onConfirm: () => run(async () => {
                await createNonImportedMeterId(zevId, source)
                void client.invalidateQueries({ queryKey: queryKeys.metering.nonImportedIds(zevId) })
            }),
        })
    }

    function cancel(item: SdatIntake) {
        confirm({
            title: t('pages.imports.inbox.cancelTitle', { reference: reference(item) }),
            message: label('cancelWarning'),
            confirmText: label('cancel'),
            cancelText: label('keep'),
            isDangerous: true,
            onConfirm: () => run(signal => sdatAction(item.id, 'cancel', signal)),
        })
    }

    if (inbox.isError) return <Notice tone="error" onRetry={() => void inbox.refetch()} isRetrying={inbox.isFetching}>
        {label('unavailable')}
    </Notice>
    if (!items.length && (!canWrite || !routes.length)) return null
    return (
        <Disclosure summary={label('title')} defaultOpen={items.some(item => item.state === 'needs_mapping')}>
            <div className="page-stack">
                <div className="actions-row">
                    <button type="button" className="button button-secondary" disabled={inbox.isFetching || !!busy}
                        onClick={() => {
                            void inbox.refetch()
                            void client.invalidateQueries({ queryKey: queryKeys.metering.importLogs() })
                        }}>{label('refresh')}</button>
                </div>
                {canWrite && routes.length > 0 && (
                    <form className="form-grid" aria-busy={!!busy} onSubmit={event => submit(event)}>
                        <label style={{ minWidth: 0 }}>
                            <span>{label('route')}</span>
                            <select required name="route" disabled={!!busy} defaultValue={routes.length === 1 ? routes[0].id : ''}>
                                <option value="">—</option>
                                {routes.map(route => <option key={route.id} value={route.id}>
                                    {route.sender} · {route.document_type} · {route.process} · {route.profile}
                                </option>)}
                            </select>
                        </label>
                        <label style={{ minWidth: 0 }}>
                            <span>{label('proof')}</span>
                            <input ref={proof} name="proof" disabled={!!busy} maxLength={36}
                                aria-invalid={invalidProof} onChange={() => setInvalidProof(false)} />
                            {invalidProof && <span className="field-error" role="alert">{label('invalidProof')}</span>}
                        </label>
                        <label style={{ minWidth: 0 }}>
                            <span>{t('pages.imports.delete.dateFrom')}</span>
                            <CivilDateInput value={start} onChange={setStart} disabled={!!busy} maxDate={end ?? undefined} />
                        </label>
                        <label style={{ minWidth: 0 }}>
                            <span>{t('pages.imports.delete.dateTo')}</span>
                            <CivilDateInput value={end} onChange={setEnd} disabled={!!busy} minDate={start ?? undefined} />
                        </label>
                        <label style={{ minWidth: 0 }}>
                            <span>{label('file')}</span>
                            <input style={{ maxWidth: '100%' }} name="file" type="file" accept=".xml,.gz" required disabled={!!busy} />
                        </label>
                        <div className="actions-row actions-row-wrap">
                            <button type="submit" className="button button-primary" disabled={!!busy}>{label('send')}</button>
                        </div>
                    </form>
                )}
                {busy && <div className="actions-row actions-row-wrap" role="status">
                    {uploading ? <><code>#{reference(uploading)}</code>{progress(uploading)}</> : t('common.loading')}
                    {busy === 'upload' && <button className="button button-secondary" type="button" onClick={() => {
                        active.current?.abort()
                        void inbox.refetch()
                    }}>{label('stop')}</button>}
                </div>}
                {error && <Notice tone="error">{error}</Notice>}
                {points.isError && <Notice tone="error" onRetry={() => void points.refetch()}>{label('pointsFailed')}</Notice>}
                {items.filter(item => item.id !== uploading?.id).map(item => {
                    const actions = canWrite ? item.actions : []
                    const reason = item.consumed_at ? undefined : reasons[item.consumer_error || item.error]
                        ?? (item.consumer_error && 'askOperator')
                    const protocol = item.consumed_at && item.result_id && importLogs.find(log => log.id === item.result_id)
                    return (
                        <div className="card page-stack" key={item.id}>
                            <div className="actions-row actions-row-wrap">
                                <strong>{status(item)}</strong>
                                <code>#{reference(item)}</code>
                                {item.received_at && <span>{formatDateTime(item.received_at, settings)}</span>}
                                {protocol && (
                                    <button type="button" className="button button-secondary button-compact" onClick={() => onOpenProtocol(protocol)}>
                                        {t('pages.imports.actions.openProtocol')}
                                    </button>
                                )}
                                {item.state === 'receiving' && <span>{progress(item)}</span>}
                                {(['complete', 'resume'] as const).map(action => actions.includes(action) && (
                                    <button key={action} type="button" className="button button-secondary button-compact" disabled={!!busy}
                                        onClick={() => void run(signal => sdatAction(item.id, action, signal))}>
                                        {label(action === 'resume' && item.state === 'stored' ? 'retryProcessing' : action)}
                                    </button>
                                ))}
                                {actions.includes('cancel') && (
                                    <button type="button" className="button button-secondary button-compact button-destructive" disabled={!!busy}
                                        onClick={() => cancel(item)}>{label('cancel')}</button>
                                )}
                            </div>
                            {reason && <span>{label(`reasons.${reason}`)}</span>}
                            {actions.includes('chunks') && item.upload_sha256 && (
                                <form className="actions-row actions-row-wrap" onSubmit={event => submit(event, item)}>
                                    <label style={{ minWidth: 0 }}>
                                        <span>{label('sameFile')}</span>
                                        <input style={{ maxWidth: '100%' }} name="file" type="file" accept=".xml,.gz" disabled={!!busy} required />
                                    </label>
                                    <button type="submit" className="button button-secondary" disabled={!!busy}>{label('continue')}</button>
                                </form>
                            )}
                            {actions.includes('map') && item.proposals.map(proposal => (
                                <form className="actions-row actions-row-wrap" key={proposal.id} onSubmit={event => {
                                    event.preventDefault()
                                    const pointId = String(new FormData(event.currentTarget).get('point'))
                                    const target = points.data?.find(point => point.id === pointId)
                                    if (!target) return
                                    confirm({
                                        title: label('reviewMapping'),
                                        message: t('pages.imports.inbox.mappingQuestion', {
                                            source: proposal.source, target: target.meter_id,
                                        }),
                                        confirmText: label('confirm'),
                                        onConfirm: () => run(signal => sdatAction(item.id, 'mappings', signal, {
                                            proposal_id: proposal.id, point_id: pointId,
                                        })),
                                    })
                                }}>
                                    <label style={{ maxWidth: '100%', overflowWrap: 'anywhere' }}>
                                        <span>{proposal.source} · {label(proposal.direction)}</span>
                                        <select style={{ maxWidth: '100%' }} name="point" required disabled={!!busy || points.isError} defaultValue="">
                                            <option value="">{label('point')}</option>
                                            {points.data?.filter(point => point.zev === zevId &&
                                                (point.meter_type === 'bidirectional' || point.meter_type === proposal.direction))
                                                .map(point => <option key={point.id} value={point.id}>{point.meter_id}</option>)}
                                        </select>
                                    </label>
                                    <button type="submit" className="button button-secondary" disabled={!!busy || points.isError}>
                                        {label('reviewMapping')}
                                    </button>
                                    <button type="button" className="button button-secondary" disabled={!!busy}
                                        onClick={() => skipSource(proposal.source)}>{label('skip')}</button>
                                </form>
                            ))}
                        </div>
                    )
                })}
            </div>
            {dialog && <ConfirmDialog {...dialog} isLoading={isLoading} onConfirm={handleConfirm} onCancel={handleCancel} />}
        </Disclosure>
    )
}
