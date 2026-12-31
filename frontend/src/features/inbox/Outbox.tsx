import { SortableHeader, useTableSorting } from '../../components/tableSorting'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faDownload, faEllipsis, faFileArrowUp, faPaperPlane } from '@fortawesome/free-solid-svg-icons'
import { type QueryFilters, useIsFetching, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ActionMenu } from '../../components/ActionMenu'
import { Badge } from '../../components/Badge'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { Disclosure } from '../../components/Disclosure'
import { EmptyState } from '../../components/EmptyState'
import { NoMatches } from '../../components/ListFilterFeedback'
import { Notice, QueryErrorNotice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'
import { Toolbar } from '../../components/Toolbar'
import { isAccessLost } from '../../lib/api/errors'
import { listInboxDocuments, withdrawInboxDocument } from '../../lib/api/inbox'
import { queryKeys } from '../../lib/api/queryKeys'
import { fetchParticipants } from '../../lib/api/zev'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { useAuth } from '../../lib/auth'
import { useCommunityAccess } from '../../lib/communityAccess'
import { useBusinessDate } from '../../lib/useBusinessDate'
import { useManagedZev } from '../../lib/managedZev'
import { useToast } from '../../lib/toast'
import { useWriteScope } from '../../lib/useWriteScope'
import type { DeliveredDocument, DocumentKind } from '../../types/api'
import { participantLabel, type Recipients } from './AudienceFields'
import { DOCUMENT_KINDS, documentCaption, documentStanding, groupOutbox, KIND_ICON, type OutboxEntry } from './documentPresentation'
import { StandingBadge, useDownloadDocument } from './DocumentsList'
import { IssueReportsDialog, issueYears } from './IssueReportsDialog'
import { UploadDocumentDialog } from './UploadDocumentDialog'
import './inbox.css'
import './DocumentCards.css'

type OutboxList = { rows: DeliveredDocument[]; unconfirmed?: string[] } | null

/**
 * The manager's *Participant documents* page body (spec §7.2): what the community delivered to
 * whom and when, so "did Anna get her statement?" has an answer, and where documents are issued or
 * uploaded. Withdrawn rows stay visible here and are marked; participants no longer see them.
 */
export function Outbox() {
  const { t } = useTranslation()
  const { settings } = useAppSettings()
  const { pushToast } = useToast()
  const queryClient = useQueryClient()
  const { selectedZevId, selectedZev } = useManagedZev()
  const { canWriteSelectedCommunity } = useCommunityAccess()
  const { user } = useAuth()
  const { scope, isCurrent, assertWritable } = useWriteScope(
    { selectedZevId, canWrite: canWriteSelectedCommunity, accountId: user?.id }, t('common.error'),
  )
  const download = useDownloadDocument()

  const [participantId, setParticipantId] = useState('')
  const [kind, setKind] = useState<'' | DocumentKind>('')
  const [year, setYear] = useState('')
  const [dialogOpen, setDialogOpen] = useState<{ kind: 'upload' | 'issue'; date: string } | null>(null)

  const filters = {
    zevId: selectedZevId ?? undefined,
    participantId: participantId || undefined,
    kinds: kind ? [kind] : undefined,
    year: year ? Number(year) : undefined,
    includeWithdrawn: true,
  }
  const listKey = queryKeys.inbox.list('outbox', { ...filters, accountId: user?.id })
  const documentsQuery = useQuery<OutboxList>({
    queryKey: listKey,
    queryFn: async context => {
      try {
        return { rows: await listInboxDocuments(filters) }
      } catch (error) {
        if (!isAccessLost(error) || context.signal.aborted) throw error
        // Access applies to the whole outbox. Stop older reads before
        // clearing the other filters so they cannot restore denied rows.
        const otherFilters: QueryFilters = {
          queryKey: queryKeys.inbox.list('outbox', { zevId: filters.zevId, accountId: user?.id }),
          predicate: query => query.queryKey !== context.queryKey,
        }
        await queryClient.cancelQueries(otherFilters)
        queryClient.setQueriesData<OutboxList>(otherFilters, null)
        return null
      }
    },
    enabled: !!selectedZevId,
  })
  // Waits for the selection like the documents query: a fetch under the empty key was repeated under the selected one.
  const participantsQuery = useQuery({ queryKey: queryKeys.zev.participants(selectedZevId ?? undefined), queryFn: () => fetchParticipants(selectedZevId), enabled: !!selectedZevId })
  const participants = useMemo(() => participantsQuery.data ?? [], [participantsQuery.data])
  const today = useBusinessDate()
  // Named recipients remain selectable for the lifetime of the open form.
  const asOf = dialogOpen?.date ?? today
  const current = participants.filter((participant) => !participant.anonymized_at && (!participant.valid_to || participant.valid_to >= asOf))
  const recipients: Recipients = participantsQuery.isPaused
    ? { status: 'paused' }
    : participantsQuery.isError
      ? { status: 'error', retry: () => void participantsQuery.refetch(), retrying: participantsQuery.isFetching }
      : participantsQuery.isPending
        ? { status: 'loading' }
        : { status: 'ready', participants: current, refreshing: participantsQuery.isFetching }
  const byId = useMemo(() => new Map(participants.map((participant) => [participant.id, participant])), [participants])

  type Withdrawal = { rows: DeliveredDocument[]; submitted: typeof scope; list: OutboxList }
  const [selection, setSelection] = useState<Withdrawal | null>(null)
  const withdraw = useMutation({
    mutationFn: async ({ rows, submitted }: Withdrawal) => {
      assertWritable(submitted)
      const results = await Promise.allSettled(rows.map(row => withdrawInboxDocument(row.id)))
      const confirmed = new Map<string, string>()
      for (const result of results) {
        if (result.status === 'fulfilled' && result.value.withdrawn_at) {
          confirmed.set(result.value.id, result.value.withdrawn_at)
        }
      }
      return confirmed
    },
    onSuccess: async (confirmed, { rows, submitted }) => {
      const matching = { queryKey: queryKeys.inbox.list('outbox', { zevId: submitted.selectedZevId, accountId: submitted.accountId }) }
      // A read started before the write could overwrite its result, even
      // in a filter the user has already left.
      await queryClient.cancelQueries(matching)
      const attempted = new Set(rows.map(row => row.id))
      queryClient.setQueriesData<OutboxList>(matching, list => {
        if (!list) return list
        const unknown = new Set(list.unconfirmed)
        const updated = list.rows.map(row => {
          if (!attempted.has(row.id)) return row
          const withdrawn_at = confirmed.get(row.id)
          if (!withdrawn_at && !row.withdrawn_at) unknown.add(row.id)
          else unknown.delete(row.id)
          return withdrawn_at ? { ...row, withdrawn_at } : row
        })
        return { rows: updated, unconfirmed: [...unknown] }
      })
      if (!isCurrent(submitted)) return
      if (confirmed.size === rows.length) {
        pushToast(t('inbox.outbox.withdrawn'), 'success')
      } else {
        pushToast(t('inbox.outbox.withdrawUnconfirmed', { confirmed: confirmed.size, total: rows.length }), 'error')
      }
    },
    onSettled: () => {
      setSelection(null)
      return queryClient.invalidateQueries({ queryKey: queryKeys.inbox.all })
    },
  })

  const list = documentsQuery.data
  const stale = !!list && (documentsQuery.isRefetchError || documentsQuery.isPaused)
  const blocked = withdraw.isPending || stale || !!list?.unconfirmed?.length
  const entries = useMemo(() => {
    const unknown = new Set(list?.unconfirmed)
    return groupOutbox(list?.rows ?? []).map(entry => {
      const recipients = entry.documents.map(document => {
        const participant = document.participant ? byId.get(document.participant) : undefined
        return {
          document, standing: documentStanding(document), unconfirmed: unknown.has(document.id),
          withoutAccount: participant != null && participant.user == null,
        }
      })
      const withdrawn = recipients.filter(row => row.standing === 'withdrawn').length
      const partiallyWithdrawn = withdrawn > 0 && withdrawn < recipients.length ? withdrawn : 0
      const unconfirmed = recipients.some(row => row.unconfirmed)
      return {
        ...entry,
        recipients,
        standing: recipients.every(row => row.standing === recipients[0].standing) ? recipients[0].standing : null,
        partiallyWithdrawn,
        unconfirmed,
        inline: recipients.length > 1 && recipients.length <= 3,
        withoutAccount: recipients.filter(row => row.withoutAccount).length,
        withdrawable: entry.documents.filter(row => row.kind === 'operator' && !row.withdrawn_at && !row.superseded_at),
      }
    })
  }, [list, byId])
  type Entry = typeof entries[number]
  const showStatus = entries.some(row => row.standing || row.partiallyWithdrawn || (row.unconfirmed && !row.inline) || row.withoutAccount)
  const sorting = useTableSorting(entries, {
    document: row => row.documents[0].title,
    participant: row => row.documents[0].participant_name,
    delivered: row => row.documents[0].delivered_at,
    status: row => {
      if (row.unconfirmed) return 'unconfirmed'
      if (row.partiallyWithdrawn) return 'partially_withdrawn'
      return row.standing ?? (row.withoutAccount > 0 ? 'no_account' : null)
    },
  })
  const isGroup = (entry: OutboxEntry) => entry.documents.length > 1
  const years = issueYears(today, filters.year)
  const filtered = !!(participantId || kind || year)
  // A normal focus refetch can keep showing the current list. After a
  // write, the cached list could wrongly suggest nothing was delivered.
  const refreshingAfterWrite = useIsFetching({ queryKey: listKey, exact: true, predicate: query => query.state.isInvalidated })
  const refreshing = documentsQuery.isPaused || (documentsQuery.isRefetching && refreshingAfterWrite > 0)

  const participantCell = (entry: Entry) => {
    if (!isGroup(entry)) return entry.documents[0].participant_name ?? '—'
    const mixed = entry.partiallyWithdrawn > 0 || entry.unconfirmed
    const names = (
      <ul>
        {entry.recipients.map(({ document, standing, unconfirmed, withoutAccount }) => (
          <li key={document.id}>
            {document.participant_name ?? '—'}
            {mixed && <> · {standing
              ? t(`inbox.standing.${standing}`)
              : t(unconfirmed ? 'inbox.outbox.withdrawUnknown' : 'inbox.outbox.notWithdrawn')}</>}
            {withoutAccount && <small className="muted"> · {t('inbox.outbox.noAccount')}</small>}
          </li>
        ))}
      </ul>
    )
    if (entry.inline) return <div className="doc-recipients">{names}</div>
    return (
      <Disclosure summary={t('inbox.outbox.recipients', { count: entry.documents.length })} className="doc-recipients">
        {names}
      </Disclosure>
    )
  }
  const statusBadges = (entry: Entry) => (
    <>
      {entry.standing && <StandingBadge document={entry.documents[0]} />}
      {entry.unconfirmed && !entry.inline && (
        <Badge tone="neutral">{t('inbox.outbox.withdrawUnknown')}</Badge>
      )}
      {entry.partiallyWithdrawn > 0 && (
        <Badge tone="neutral">
          {t('inbox.outbox.partiallyWithdrawn', { withdrawn: entry.partiallyWithdrawn, total: entry.documents.length })}
        </Badge>
      )}
      {entry.withoutAccount > 0 && (
        <Badge tone="neutral">
          {isGroup(entry) ? t('inbox.outbox.noAccountCount', { count: entry.withoutAccount }) : t('inbox.outbox.noAccount')}
        </Badge>
      )}
    </>
  )
  const downloadButton = (entry: OutboxEntry, compact: boolean) => {
    const document = entry.documents[0]
    return (
      <button
        type="button"
        className={`button button-secondary${compact ? ' button-compact' : ''}`}
        aria-label={t('inbox.downloadLabel', { title: document.title })}
        onClick={() => void download(document)}
      >
        <FontAwesomeIcon icon={faDownload} fixedWidth />
        {t('inbox.download')}
      </button>
    )
  }
  const moreActions = (entry: Entry) =>
    canWriteSelectedCommunity && list && entry.withdrawable.length > 0 ? (
      <ActionMenu
        label={t('inbox.outbox.moreActions')}
        icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
        iconOnly
        items={[{
          key: 'withdraw', label: t('inbox.outbox.withdraw'), danger: true,
          disabled: blocked, onClick: () => setSelection({ rows: entry.withdrawable, submitted: scope, list }),
        }]}
      />
    ) : null

  return (
    <div className="page-stack">
      <Toolbar
        actions={canWriteSelectedCommunity && selectedZevId ? (
          <>
            <button type="button" className="button button-secondary" onClick={() => setDialogOpen({ kind: 'issue', date: today })}>
              <FontAwesomeIcon icon={faPaperPlane} fixedWidth />
              {t('inbox.outbox.issue')}
            </button>
            <button type="button" className="button button-primary" onClick={() => setDialogOpen({ kind: 'upload', date: today })}>
              <FontAwesomeIcon icon={faFileArrowUp} fixedWidth />
              {t('inbox.outbox.upload')}
            </button>
          </>
        ) : undefined}
      >
        {(participants.length > 0 || participantId) && (
          <label>
            <span>{t('inbox.outbox.participant')}</span>
            <select value={participantId} onChange={(event) => setParticipantId(event.target.value)}>
              <option value="">{t('inbox.outbox.allParticipants')}</option>
              {participants.map((participant) => <option key={participant.id} value={participant.id}>{participantLabel(participant)}</option>)}
            </select>
          </label>
        )}
        <label>
          <span>{t('inbox.filter.kind')}</span>
          <select value={kind} onChange={(event) => setKind(event.target.value as '' | DocumentKind)}>
            <option value="">{t('inbox.filter.all')}</option>
            {DOCUMENT_KINDS.map((value) => <option key={value} value={value}>{t(`inbox.kind.${value}`)}</option>)}
          </select>
        </label>
        <label>
          <span>{t('inbox.outbox.year')}</span>
          <select value={year} onChange={(event) => setYear(event.target.value)}>
            <option value="">{t('inbox.outbox.allYears')}</option>
            {years.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </label>
      </Toolbar>

      {participantsQuery.isError && (
        <QueryErrorNotice query={participantsQuery} messageKey="common.participantsLoadFailed" />
      )}

      {stale && <QueryErrorNotice query={documentsQuery} messageKey="inbox.failed" />}
      {refreshing && !documentsQuery.isError && (
        <p className="muted m-0" role="status">
          {t(documentsQuery.isPending ? 'inbox.outbox.offline' : 'inbox.outbox.refreshing')}
        </p>
      )}
      {documentsQuery.isLoading ? (
        <PageSkeleton variant="tableRows" />
      ) : documentsQuery.data === null || (documentsQuery.isError && !stale) ? (
        <Notice tone="error" onRetry={() => void documentsQuery.refetch()} isRetrying={documentsQuery.isFetching}>{t('inbox.failed')}</Notice>
      ) : entries.length === 0 && refreshing ? null : entries.length === 0 ? (
        filtered ? (
          <NoMatches
            titleKey="inbox.outbox.noMatch"
            clearLabelKey="pages.participants.filters.clear"
            onClear={() => {
              setParticipantId('')
              setKind('')
              setYear('')
            }}
          />
        ) : (
          <EmptyState
            titleKey="inbox.outbox.empty.title"
            descriptionKey={canWriteSelectedCommunity ? 'inbox.outbox.empty.description' : 'inbox.outbox.empty.descriptionReadOnly'}
          />
        )
      ) : (
        <section className="table-card">
          <div className="table-scroll doc-wide">
            <table className="billing-workflow-table">
              <thead>
                <tr>
                  <SortableHeader {...sorting.header('document')} scope="col">{t('inbox.outbox.col.document')}</SortableHeader>
                  <SortableHeader {...sorting.header('participant')} scope="col">{t('inbox.outbox.col.participant')}</SortableHeader>
                  <SortableHeader {...sorting.header('delivered')} scope="col">{t('inbox.outbox.col.delivered')}</SortableHeader>
                  {showStatus && <SortableHeader {...sorting.header('status')} scope="col">{t('inbox.outbox.col.status')}</SortableHeader>}
                  <th scope="col" className="doc-actions-col">{t('inbox.outbox.col.actions')}</th>
                </tr>
              </thead>
              <tbody>
                {sorting.rows.map((entry) => {
                  const document = entry.documents[0]
                  const caption = documentCaption(document, t(`inbox.kind.${document.kind}`))
                  return (
                    <tr key={entry.key}>
                      <td>
                        <FontAwesomeIcon icon={KIND_ICON[document.kind]} fixedWidth aria-hidden="true" />{' '}
                        {document.title}
                        {caption && <small className="muted doc-note">{caption}</small>}
                      </td>
                      <td className="doc-participant-cell">{participantCell(entry)}</td>
                      <td>
                        {formatShortDate(document.delivered_at.slice(0, 10), settings)}
                        {document.delivered_by_name && (
                          <small className="muted doc-note">{document.delivered_by_name}</small>
                        )}
                      </td>
                      {showStatus && <td>{statusBadges(entry)}</td>}
                      <td className="doc-actions-col">
                        <div className="actions-row">
                          {downloadButton(entry, true)}
                          {moreActions(entry)}
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <ul className="doc-cards">
            {sorting.rows.map((entry) => {
              const document = entry.documents[0]
              const caption = documentCaption(document, t(`inbox.kind.${document.kind}`))
              return (
                <li key={entry.key} className="doc-card">
                  <div className="doc-card-head">
                    <strong><FontAwesomeIcon icon={KIND_ICON[document.kind]} fixedWidth aria-hidden="true" /> {document.title}</strong>
                    <span>{statusBadges(entry)}</span>
                  </div>
                  <div className="doc-participant-cell">{participantCell(entry)}</div>
                  {caption && <p className="muted doc-card-meta">{caption}</p>}
                  <p className="muted doc-card-meta">
                    {formatShortDate(document.delivered_at.slice(0, 10), settings)}
                    {document.delivered_by_name ? ` · ${document.delivered_by_name}` : ''}
                  </p>
                  <div className="doc-card-actions">
                    {downloadButton(entry, false)}
                    {moreActions(entry)}
                  </div>
                </li>
              )
            })}
          </ul>
        </section>
      )}

      {canWriteSelectedCommunity && selectedZevId && dialogOpen?.kind === 'upload' && (
        <UploadDocumentDialog onClose={() => setDialogOpen(null)} zevId={selectedZevId} recipients={recipients} />
      )}
      {canWriteSelectedCommunity && selectedZevId && dialogOpen?.kind === 'issue' && (
        <IssueReportsDialog savedNote={selectedZev?.tariff_overview_note ?? ''} onClose={() => setDialogOpen(null)} zevId={selectedZevId} recipients={recipients} />
      )}
      {selection && selection.submitted === scope && selection.list === list && (
        <ConfirmDialog
          title={t('inbox.outbox.withdrawTitle')}
          message={selection.rows.length > 1
            ? t('inbox.outbox.withdrawGroupMessage', { title: selection.rows[0].title, count: selection.rows.length })
            : t('inbox.outbox.withdrawMessage', { title: selection.rows[0].title, name: selection.rows[0].participant_name ?? '' })}
          confirmText={t('inbox.outbox.withdraw')}
          isDangerous
          isLoading={withdraw.isPending}
          confirmDisabled={blocked}
          onConfirm={() => {
            if (!blocked && isCurrent(selection.submitted) && queryClient.getQueryData(listKey) === selection.list) {
              withdraw.mutate(selection)
            }
          }}
          onCancel={() => setSelection(null)}
        />
      )}
    </div>
  )
}
