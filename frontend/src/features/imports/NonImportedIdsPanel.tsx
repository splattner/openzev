import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { ConfirmDialog, useConfirmDialog } from '../../components/ConfirmDialog'
import { Disclosure } from '../../components/Disclosure'
import { Notice } from '../../components/Notice'
import { apiErrorPayload, requestFailureMessage } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { createNonImportedMeterId, deleteNonImportedMeterId, fetchNonImportedMeterIds } from '../../lib/api/zev'

/** IDs that SDAT imports skip. ImportsContent remounts this panel when the community or write access changes. */
export function NonImportedIdsPanel({ zevId, canWrite }: { zevId: string; canWrite: boolean }) {
    const { t } = useTranslation()
    const label = (key: string) => t(`pages.imports.nonImported.${key}`)
    const client = useQueryClient()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading } = useConfirmDialog()
    const [busy, setBusy] = useState(false)
    const [error, setError] = useState('')
    const entries = useQuery({
        queryKey: queryKeys.metering.nonImportedIds(zevId),
        queryFn: () => fetchNonImportedMeterIds(zevId),
    })

    async function run(operation: () => Promise<unknown>) {
        if (busy) return false
        setBusy(true)
        setError('')
        try {
            await operation()
            return true
        } catch (err) {
            const payload = apiErrorPayload(err)
            setError(payload?.meter_id || payload?.non_field_errors || payload?.__all__
                ? label('conflict') : requestFailureMessage(err, t) ?? label('failed'))
            return false
        } finally {
            setBusy(false)
            void client.invalidateQueries({ queryKey: queryKeys.metering.nonImportedIds(zevId) })
            // Recording or removing an ID changes what waiting deliveries still need.
            void client.invalidateQueries({ queryKey: ['metering', 'sdat-inbox'] })
        }
    }

    async function add(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        const form = event.currentTarget
        const meterId = String(new FormData(form).get('meter_id')).trim()
        if (!/^\S{33}$/.test(meterId)) {
            setError(label('length'))
            return
        }
        if (await run(() => createNonImportedMeterId(zevId, meterId))) form.reset()
    }

    if (entries.isError) return <Notice tone="error" onRetry={() => void entries.refetch()} isRetrying={entries.isFetching}>
        {label('unavailable')}
    </Notice>
    if (!entries.data || (!canWrite && !entries.data.length)) return null
    return (
        <Disclosure summary={entries.data.length ? `${label('title')} (${entries.data.length})` : label('title')}>
            <div className="page-stack">
                <p className="muted">{label('hint')}</p>
                {entries.data.map(entry => (
                    <div className="actions-row actions-row-wrap" key={entry.id}>
                        <code style={{ overflowWrap: 'anywhere' }}>{entry.meter_id}</code>
                        {canWrite && <button type="button" className="button button-secondary button-compact button-destructive"
                            disabled={busy} aria-label={t('pages.imports.nonImported.removeId', { id: entry.meter_id })}
                            onClick={() => confirm({
                                title: label('removeTitle'),
                                message: t('pages.imports.nonImported.removeWarning', { id: entry.meter_id }),
                                confirmText: label('remove'),
                                isDangerous: true,
                                onConfirm: async () => { await run(() => deleteNonImportedMeterId(entry.id)) },
                            })}>{label('remove')}</button>}
                    </div>
                ))}
                {canWrite && <form className="actions-row actions-row-wrap" aria-busy={busy} onSubmit={event => void add(event)}>
                    <label style={{ minWidth: 0 }}>
                        <span>{label('id')}</span>
                        <input name="meter_id" required size={36} style={{ maxWidth: '100%' }} autoComplete="off" spellCheck={false}
                            disabled={busy} onChange={() => setError('')} />
                    </label>
                    <button type="submit" className="button button-secondary" disabled={busy}>{label('add')}</button>
                </form>}
                {error && <Notice tone="error">{error}</Notice>}
            </div>
            {dialog && <ConfirmDialog {...dialog} isLoading={isLoading} onConfirm={handleConfirm} onCancel={handleCancel} />}
        </Disclosure>
    )
}
