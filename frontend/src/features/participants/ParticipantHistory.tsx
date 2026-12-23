import { faDownload, faSpinner } from '@fortawesome/free-solid-svg-icons'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { useMutation, useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { IconActionButton } from '../../components/IconActionButton'
import { MeterAssignmentDetails } from '../../components/MeterAssignmentDetails'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { queryKeys } from '../../lib/api/queryKeys'
import { fetchContractVersion, fetchParticipantHistory } from '../../lib/api/zev'
import { formatShortDate } from '../../lib/appSettings'
import { todayBusinessIso } from '../../lib/dates'
import { downloadBlob } from '../../lib/downloadBlob'
import { getAssignmentState, METERING_POINT_FILTER_KEYS } from '../../lib/meteringPoints'
import type { AppSettings, Participant, ParticipantHistory as HistoryData } from '../../types/api'

export function ParticipantHistory({ participant, settings }: { participant: Participant; settings: AppSettings }) {
    const { t } = useTranslation()
    const { zev, id } = participant
    const query = useQuery<HistoryData | null>({
        queryKey: queryKeys.zev.participantHistory(zev, id),
        queryFn: async ({ client, queryKey, signal }) => {
            try {
                return await fetchParticipantHistory(zev, id, signal)
            } catch (error) {
                // Clear revoked or missing data so a failed retry cannot show it again.
                const status = axios.isAxiosError(error) && error.response?.status
                if (!signal.aborted && (status === 401 || status === 403 || status === 404)) {
                    client.setQueryData(queryKey, null)
                }
                throw error
            }
        },
        retry: false,
        gcTime: 0,
    })
    const download = useMutation({
        mutationFn: (version: number) => fetchContractVersion(zev, id, version),
        gcTime: 0,
        // Report offline failures immediately instead of queuing a download.
        networkMode: 'always',
    })

    if (query.isPending) return <PageSkeleton variant="lines" />

    const history = query.data
    const notice = query.isError && (
        <Notice tone={history ? 'warning' : 'error'} onRetry={() => void query.refetch()} isRetrying={query.isFetching}>
            {t(history ? 'common.refreshError' : 'pages.participants.history.loadFailed')}
        </Notice>
    )
    if (!history) return notice

    const today = todayBusinessIso()

    return (
        <>
            {notice}
            <div className="participant-history">
                <section>
                    <h3>{t('pages.participants.history.assignments')}</h3>
                    {history.assignments.length === 0 ? (
                        <span className="muted">{t('pages.participants.history.noAssignments')}</span>
                    ) : (
                        <ul>
                            {history.assignments.map(assignment => {
                                const search = new URLSearchParams({ [METERING_POINT_FILTER_KEYS.search]: assignment.meter_id })
                                return (
                                    <li key={assignment.id}>
                                        <MeterAssignmentDetails assignment={assignment} state={getAssignmentState(assignment, today)} settings={settings}>
                                            <span>
                                                <Link to={`/metering/points?${search}`}>{assignment.meter_id}</Link>
                                                {assignment.location_description && ` · ${assignment.location_description}`}
                                            </span>
                                        </MeterAssignmentDetails>
                                    </li>
                                )
                            })}
                        </ul>
                    )}
                    {history.assignments.some(item => getAssignmentState(item, today) === 'ended') && (
                        <p className="muted">{t('pages.participants.history.currentDetails')}</p>
                    )}
                </section>
                <section>
                    <h3>{t('pages.participants.history.contracts')}</h3>
                    {history.contracts.length === 0 ? (
                        <span className="muted">{t('pages.participants.history.noContracts')}</span>
                    ) : (
                        <ul>
                            {history.contracts.map(({ version, document_number, rendered_on }) => {
                                const pending = download.isPending && download.variables === version
                                const save = () => download.mutate(version, {
                                    // This per-call handler skips the save if the row closes before the response.
                                    onSuccess: blob => downloadBlob(blob, `${document_number}_v${version}.pdf`),
                                })
                                return (
                                    <li className="participant-history-contract" key={version}>
                                        <div>
                                            <strong>{document_number}</strong>
                                            <div className="muted">
                                                {t('pages.participants.history.version', { version })} · {formatShortDate(rendered_on, settings)}
                                            </div>
                                        </div>
                                        <IconActionButton
                                            label={t('pages.participants.history.download', { number: document_number, version })}
                                            disabled={download.isPending}
                                            aria-busy={pending}
                                            onClick={save}
                                        >
                                            <FontAwesomeIcon icon={pending ? faSpinner : faDownload} spin={pending} fixedWidth />
                                        </IconActionButton>
                                        {download.isError && download.variables === version && (
                                            <Notice tone="error" onRetry={save}>{t('pages.participants.contractDownloadError')}</Notice>
                                        )}
                                    </li>
                                )
                            })}
                        </ul>
                    )}
                </section>
            </div>
        </>
    )
}
