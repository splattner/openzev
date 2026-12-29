import { useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { FormModal } from '../../components/FormModal'
import { FormModalCancelButton } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { apiErrorPayload, isAccessLost } from '../../lib/api/errors'
import { createParticipantDataExport, downloadExportJob, fetchParticipantDataExport } from '../../lib/api/exports'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatDateTime, formatShortDate, useAppSettings } from '../../lib/appSettings'
import { downloadBlob } from '../../lib/downloadBlob'
import type { Participant, ParticipantDataExportJob } from '../../types/api'

interface Props {
    participant: Participant
    displayName: string
    accountId: number
    isCurrent: () => boolean
    onClose: () => void
}

function inProgress(job?: ParticipantDataExportJob | null) {
    return job?.status === 'queued' || job?.status === 'running'
}

type Action = 'prepare' | 'download'

export function ParticipantDataExportModal({ participant, displayName, accountId, isCurrent, onClose }: Props) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { zev, id } = participant
    const client = useQueryClient()
    const queryKey = queryKeys.zev.participantExport(accountId, zev, id)
    const request = useRef<AbortController | null>(null)
    const [busy, setBusy] = useState<Action | null>(null)
    const [failure, setFailure] = useState<Action | 'access' | null>(null)
    const [expiredId, setExpiredId] = useState<string | null>(null)

    // Restore this requester's latest job on open. Once queued, follow its
    // exact ID. Never leave the blob or job history in cache after closing.
    const query = useQuery({
        queryKey,
        queryFn: ({ signal }) => {
            const previous = client.getQueryData<ParticipantDataExportJob | null>(queryKey)
            return fetchParticipantDataExport(zev, id, signal, inProgress(previous) ? previous?.id : undefined)
        },
        refetchInterval: ({ state }) => state.status !== 'error' && inProgress(state.data) ? 2500 : false,
        retry: false,
        gcTime: 0,
        enabled: !busy && failure !== 'access',
    })
    const job = query.data
    const forbidden = failure === 'access' || isAccessLost(query.error)
    const expired = job?.status === 'completed' && (job.expired || !job.file_expires_at || expiredId === job.id)
    const ready = job?.status === 'completed' && !expired

    useLayoutEffect(() => () => request.current?.abort(), [])
    useEffect(() => {
        if (!job?.file_expires_at || job.expired) return
        const delay = Date.parse(job.file_expires_at) - Date.now()
        // For longer custom retention windows the server still enforces expiry.
        if (delay > 2_147_483_647) return
        const timer = window.setTimeout(() => setExpiredId(job.id), Math.max(0, delay))
        return () => window.clearTimeout(timer)
    }, [job])

    async function run(action: Action) {
        if (request.current || !isCurrent() || forbidden || inProgress(job)) return
        const controller = new AbortController()
        request.current = controller
        const current = () => !controller.signal.aborted && isCurrent()
        setFailure(null)
        setBusy(action)
        try {
            if (action === 'prepare') {
                await client.cancelQueries({ queryKey })
                if (!current()) return
                const created = await createParticipantDataExport(zev, id, controller.signal)
                if (current()) client.setQueryData(queryKey, created)
            } else if (ready && job) {
                const blob = await downloadExportJob(job.id, controller.signal)
                if (current()) downloadBlob(blob, `participant-data-${id}.zip`)
            }
        } catch (error) {
            if (!current()) return
            const gone = axios.isAxiosError(error) && error.response?.status === 410
            if (gone && action === 'download' && job) setExpiredId(job.id)
            else if (isAccessLost(error) || apiErrorPayload(error)?.code === 'participant_unavailable') setFailure('access')
            else setFailure(action)
        } finally {
            request.current = null
            if (current()) setBusy(null)
        }
    }

    function failureNotice(code: ParticipantDataExportJob['error_code']) {
        // A failed job identifies the kind of conflict but no specific meter or date.
        switch (code) {
            case 'overlap':
                return <Notice tone="error" actions={
                    <Link className="button button-secondary button-compact" to="/metering/points">{t('nav.meteringPoints')}</Link>
                }>{t('pages.participants.dataExport.overlap')}</Notice>
            case 'invalid_reading':
                return <Notice tone="error" actions={
                    <Link className="button button-secondary button-compact" to="/metering/chart">{t('nav.metering')}</Link>
                }>{t('pages.participants.dataExport.invalidReading')}</Notice>
            case 'size_limit': return <Notice tone="error">{t('pages.participants.dataExport.sizeLimit')}</Notice>
            case 'access_lost':
            case 'participant_unavailable': return <Notice tone="error">{t('pages.participants.dataExport.access')}</Notice>
            default: return <Notice tone="error">{t('pages.participants.dataExport.failed')}</Notice>
        }
    }

    return (
        <FormModal isOpen title={t('pages.participants.dataExport.action')} dirty={false} onClose={onClose}>
            <p className="confirm-dialog-message">
                <strong>{displayName}</strong><br />
                {formatShortDate(participant.valid_from, settings)} – {participant.valid_to
                    ? formatShortDate(participant.valid_to, settings) : t('pages.participants.openEnded')}
            </p>
            <p>{t('pages.participants.dataExport.description')}</p>
            {forbidden ? (
                <Notice tone="error">{t('pages.participants.dataExport.access')}</Notice>
            ) : query.isPending ? <PageSkeleton variant="lines" /> : query.isError ? (
                <Notice tone="error" isRetrying={query.isFetching} onRetry={() => void query.refetch()}>
                    {t('pages.participants.dataExport.statusFailed')}
                </Notice>
            ) : (
                <>
                    {failure && <Notice tone="error">
                        {failure === 'download' ? t('pages.participants.dataExport.downloadFailed') : t('pages.participants.dataExport.prepareFailed')}
                    </Notice>}
                    {busy === 'prepare' || inProgress(job) ? (
                        <p role="status">{t('pages.participants.dataExport.preparing')}</p>
                    ) : ready && job ? (
                        <>
                            <p role="status">{t('pages.participants.dataExport.ready', {
                                created: formatDateTime(job.completed_at, settings),
                                expires: formatDateTime(job.file_expires_at, settings),
                            })}</p>
                            {!!job.redacted_count && <Notice tone="warning">{t('pages.participants.dataExport.redactions')}</Notice>}
                            {!!job.omitted_count && <Notice tone="warning">{t('pages.participants.dataExport.omissions')}</Notice>}
                        </>
                    ) : expired ? (
                        <Notice tone="warning">{t('pages.participants.dataExport.expired')}</Notice>
                    ) : job?.status === 'failed' && !failure && failureNotice(job.error_code)}
                </>
            )}
            <div className="dialog-actions actions-row-wrap mt-1">
                <FormModalCancelButton onCancel={onClose} label={t('common.close')} />
                {!forbidden && query.isSuccess && !inProgress(job) && (
                    <>
                        <button type="button" className={ready ? 'button button-secondary' : 'button button-primary'}
                            disabled={!!busy} onClick={() => void run('prepare')}>
                            {job ? t('pages.participants.dataExport.prepareAgain') : t('pages.participants.dataExport.prepare')}
                        </button>
                        {ready && <button type="button" className="button button-primary"
                            disabled={!!busy} onClick={() => void run('download')}>
                            {busy === 'download' ? t('pages.participants.dataExport.downloading') : t('pages.participants.dataExport.download')}
                        </button>}
                    </>
                )}
            </div>
        </FormModal>
    )
}
