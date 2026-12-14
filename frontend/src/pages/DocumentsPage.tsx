import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { EmptyState } from '../components/EmptyState'
import { IssueLegend } from '../components/IssueText'
import { FilterTabs, hasFilterTabControls, type FilterTab } from '../components/FilterTabs'
import { Notice } from '../components/Notice'
import { PageHeader } from '../components/PageHeader'
import { PageSkeleton } from '../components/PageSkeleton'
import { Toolbar } from '../components/Toolbar'
import {
  countByKind,
  DOCUMENT_KINDS,
  documentYear,
} from '../features/inbox/documentPresentation'
import { DocumentsList } from '../features/inbox/DocumentsList'
import { listInboxDocuments } from '../lib/api/inbox'
import { queryKeys } from '../lib/api/queryKeys'
import { useAuth } from '../lib/auth'
import { ownParticipantIds, soleCommunityName } from '../lib/membership'
import type { DocumentKind } from '../types/api'

type KindFilter = 'all' | DocumentKind

/**
 * What was delivered to the account (`/me/documents`, SPEC-2026-11-participant-document-inbox §7.1):
 * a read-only list over the inbox, grouped by year. Rows are addressed to the participant row, so
 * documents delivered before the account existed appear as soon as it is linked, and a former
 * participant still reads what it was sent. A manager who is also a participant sees only their own.
 */
export function DocumentsPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const [kind, setKind] = useState<KindFilter>('all')
  const [zevId, setZevId] = useState('')
  const [year, setYear] = useState('')

  const query = useQuery({ queryKey: queryKeys.inbox.list('mine'), queryFn: () => listInboxDocuments() })
  const own = useMemo(() => ownParticipantIds(user), [user])
  const documents = useMemo(
    () => (query.data ?? []).filter((document) => document.participant != null && own.has(document.participant)),
    [query.data, own],
  )

  const memberships = user?.memberships ?? []
  const showCommunity = memberships.length > 1
  const inCommunity = zevId ? documents.filter((document) => document.zev === zevId) : documents
  const years = [...new Set(inCommunity.map(documentYear))].sort((a, b) => b - a)
  const selectedYear = years.some((value) => String(value) === year) ? year : ''
  const inYear = selectedYear ? inCommunity.filter((document) => String(documentYear(document)) === selectedYear) : inCommunity
  const counts = countByKind(inYear)
  const tabs: FilterTab<KindFilter>[] = [
    { value: 'all', label: t('inbox.filter.all'), count: inYear.length },
    ...DOCUMENT_KINDS.map((value) => ({ value, label: t(`inbox.kind.${value}`), count: counts[value] })),
  ]
  const visible = kind === 'all' ? inYear : inYear.filter((document) => document.kind === kind)

  function changeCommunity(nextZevId: string) {
    setZevId(nextZevId)
    if (year && !documents.some((document) =>
      (!nextZevId || document.zev === nextZevId) && String(documentYear(document)) === year,
    )) setYear('')
  }

  return (
    <div className="page-stack issue-scope">
      <PageHeader
        eyebrow={showCommunity ? t('inbox.allCommunities') : soleCommunityName(user)}
        title={t('inbox.title')}
        description={t('inbox.description')}
      />

      {query.isError && query.data && (
        <Notice tone="warning" onRetry={() => void query.refetch()} isRetrying={query.isFetching}>{t('inbox.failed')}</Notice>
      )}
      {query.isLoading ? (
        <PageSkeleton variant="tableRows" />
      ) : query.isError && !query.data ? (
        <Notice tone="error" onRetry={() => void query.refetch()} isRetrying={query.isFetching}>{t('inbox.failed')}</Notice>
      ) : documents.length === 0 && kind === 'all' && !zevId ? (
        <EmptyState titleKey="inbox.empty.title" descriptionKey="inbox.empty.description" />
      ) : (
        <>
          {(hasFilterTabControls(tabs, kind) || years.length > 1 || showCommunity) && (
            <section className="page-toolbar">
              <Toolbar>
                <div className="list-filters">
                  <FilterTabs<KindFilter>
                    label={t('inbox.filter.kind')}
                    value={kind}
                    onChange={setKind}
                    tabs={tabs}
                  />
                  {years.length > 1 && (
                    <select value={selectedYear} onChange={(event) => setYear(event.target.value)} aria-label={t('inbox.outbox.year')}>
                      <option value="">{t('inbox.outbox.allYears')}</option>
                      {years.map((value) => <option key={value} value={value}>{value}</option>)}
                    </select>
                  )}
                  {showCommunity && (
                    <select value={zevId} onChange={(event) => changeCommunity(event.target.value)} aria-label={t('inbox.filter.community')}>
                      <option value="">{t('inbox.allCommunities')}</option>
                      {memberships.filter((membership) => membership.participants.length > 0).map((membership) => (
                        <option key={membership.zev} value={membership.zev}>{membership.zev_name}</option>
                      ))}
                    </select>
                  )}
                </div>
              </Toolbar>
            </section>
          )}
          {visible.length === 0 ? (
            <p className="muted" role="status">{t('inbox.filter.none')}</p>
          ) : (
            <DocumentsList documents={visible} showCommunity={showCommunity && !zevId} />
          )}
          <IssueLegend />
        </>
      )}
    </div>
  )
}
