import type { Ref } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Badge } from '../../components/Badge'
import { fetchAuditEvent } from '../../lib/api/audit'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatDateTime, useAppSettings } from '../../lib/appSettings'
import { DetailPane } from '../../components/DetailPane'
import { Disclosure } from '../../components/Disclosure'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { auditActionLabel, auditActorLabel, auditTargetLabel } from './auditEventText'
import { ChangesDiff } from './ChangesDiff'

type AuditEventPaneProps = {
    eventId: string
    onClose: () => void
    /** The title is where focus lands when the pane is opened on purpose. */
    titleRef?: Ref<HTMLHeadingElement>
}

function Field({ label, children }: { label: string, children: React.ReactNode }) {
    return (
        <div className="audit-detail-field">
            <strong>{label}</strong>
            <div>{children}</div>
        </div>
    )
}

/**
 * One audit event in full, beside the log it was picked from. Picking another
 * row swaps the contents in place, which is the point when stepping through a
 * log (SPEC-2026-10-ui-patterns §5 rule C).
 */
export function AuditEventPane({ eventId, onClose, titleRef }: AuditEventPaneProps) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()

    const eventQuery = useQuery({
        queryKey: queryKeys.admin.auditEvent(eventId),
        queryFn: () => fetchAuditEvent(eventId),
    })

    const event = eventQuery.data
    const target = event ? auditTargetLabel(event, settings) : ''

    return (
        <DetailPane title={t('pages.auditLogs.detail.title')} onClose={onClose} titleRef={titleRef}>
            <div className="detail-pane-body page-stack">
                {eventQuery.isLoading && <PageSkeleton variant="lines" />}
                {eventQuery.isError && !event && (
                    <Notice tone="error" onRetry={() => void eventQuery.refetch()} isRetrying={eventQuery.isFetching}>
                        {t('pages.auditLogs.detail.loadError')}
                    </Notice>
                )}

                {event && (
                    <>
                        <p className="audit-pane-summary">{auditActionLabel(t, event)}</p>

                        <div className="audit-detail-grid">
                            <Field label={t('pages.auditLogs.detail.createdAt')}>
                                {formatDateTime(event.created_at, settings)}
                            </Field>
                            <Field label={t('pages.auditLogs.detail.status')}>
                                <Badge status={event.status} domain="audit">
                                    {t(`pages.auditLogs.statuses.${event.status}`)}
                                </Badge>
                            </Field>
                            <Field label={t('pages.auditLogs.detail.actor')}>
                                {auditActorLabel(t, event)}
                            </Field>
                            <Field label={t('pages.auditLogs.detail.source')}>
                                {t(`pages.auditLogs.sources.${event.source}`)}
                            </Field>
                            <Field label={t('pages.auditLogs.detail.category')}>
                                {t(`pages.auditLogs.categories.${event.action_category}`)}
                            </Field>
                            {target && <Field label={t('pages.auditLogs.detail.target')}>{target}</Field>}
                        </div>

                        {event.reason && (
                            <div>
                                <strong>{t('pages.auditLogs.detail.reason')}</strong>
                                <p className="mt-05">{event.reason}</p>
                            </div>
                        )}

                        <div>
                            <strong>{t('pages.auditLogs.detail.changes')}</strong>
                            <div className="mt-05">
                                <ChangesDiff changes={event.changes_json} />
                            </div>
                        </div>

                        {/* Codes and identifiers for support work; the event reads complete without them. */}
                        <Disclosure summary={t('pages.auditLogs.detail.technical')} lazy>
                            <div className="audit-detail-grid">
                                <Field label={t('pages.auditLogs.detail.action')}>
                                    <code>{event.action_type}</code>
                                </Field>
                                <Field label={t('pages.auditLogs.detail.id')}>
                                    <code>{event.id}</code>
                                </Field>
                                <Field label={t('pages.auditLogs.detail.requestId')}>
                                    <code>{event.request_id || '—'}</code>
                                </Field>
                                <Field label={t('pages.auditLogs.detail.correlationId')}>
                                    <code>{event.correlation_id || '—'}</code>
                                </Field>
                            </div>
                            <div className="mt-1">
                                <strong>{t('pages.auditLogs.detail.logText')}</strong>
                                <p className="mt-05">{event.summary}</p>
                            </div>
                            <div className="mt-1">
                                <strong>{t('pages.auditLogs.detail.metadata')}</strong>
                                <pre className="audit-pane-metadata">
                                    {event.metadata_json && Object.keys(event.metadata_json).length > 0
                                        ? JSON.stringify(event.metadata_json, null, 2)
                                        : '—'}
                                </pre>
                            </div>
                        </Disclosure>
                    </>
                )}
            </div>
        </DetailPane>
    )
}
