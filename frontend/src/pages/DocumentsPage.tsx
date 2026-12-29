import { useQuery } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { EmptyState } from '../components/EmptyState'
import { IssueLegend } from '../components/IssueText'
import { FilterTabs, hasFilterTabControls, type FilterTab } from '../components/FilterTabs'
import { Notice } from '../components/Notice'
import { PageHeader } from '../components/PageHeader'
import { CommunitySwitcher } from '../components/CommunitySwitcher'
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
import { useOptionalManagedZev } from '../lib/managedZev'
import { ownParticipantIds } from '../lib/membership'
import type { DocumentKind } from '../types/api'

type KindFilter = 'all' | DocumentKind

/**
 * Group personal deliveries by year. Documents follow the participant record, so linking an
 * account reveals earlier deliveries and leaving a community preserves access. Managers see only
 * their own copies here.
 */
export function DocumentsPage() {
  const { t } = useTranslation()
  const { user } = useAuth()
  const managed = useOptionalManagedZev()
  const canSwitch = managed?.relation === 'former' && managed.entries.length > 1
  const wasSwitchable = useRef(canSwitch)
  useEffect(() => {
    // The former-only trigger disappears when a selection restores normal navigation.
    if (wasSwitchable.current && !canSwitch && document.activeElement === document.body) {
      document.querySelector<HTMLElement>('main h1')?.focus()
    }
    wasSwitchable.current = canSwitch
  }, [canSwitch])
  const [kind, setKind] = useState<KindFilter>('all')
  const [zevId, setZevId] = useState('')
  const [year, setYear] = useState('')

  const query = useQuery({ queryKey: queryKeys.inbox.list('mine'), queryFn: () => listInboxDocuments() })
  const own = useMemo(() => ownParticipantIds(user), [user])
  const documents = useMemo(
    () => (query.data ?? []).filter((document) => document.participant != null && own.has(document.participant)),
    [query.data, own],
  )

  const memberships = (user?.memberships ?? []).filter((membership) => membership.participants.length > 0)
  const showCommunity = memberships.length > 1
  const selectedCommunity = showCommunity ? memberships.find((membership) => membership.zev === zevId) : undefined
  const inCommunity = selectedCommunity ? documents.filter((document) => document.zev === selectedCommunity.zev) : documents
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
        eyebrow={showCommunity ? selectedCommunity?.zev_name ?? t('inbox.allCommunities') : memberships[0]?.zev_name}
        actions={canSwitch && <CommunitySwitcher name={t('nav.switchCommunity')} label={t('nav.switchCommunity')} />}
        title={t('inbox.title')}
        description={t('inbox.description')}
      />

      {query.isError && query.data && (
        <Notice tone="warning" onRetry={() => void query.refetch()} isRetrying={query.isFetching}>{t('inbox.failed')}</Notice>
      )}
      {query.isPending && query.isPaused ? (
        <Notice tone="warning">{t('inbox.offline')}</Notice>
      ) : query.isLoading ? (
        <PageSkeleton variant="tableRows" />
      ) : query.isError && !query.data ? (
        <Notice tone="error" onRetry={() => void query.refetch()} isRetrying={query.isFetching}>{t('inbox.failed')}</Notice>
      ) : documents.length === 0 && kind === 'all' && !selectedCommunity ? (
        <EmptyState titleKey="inbox.empty.title" descriptionKey="inbox.empty.description" />
      ) : (
        <>
          {(hasFilterTabControls(tabs, kind) || years.length > 1 || showCommunity) && (
            <section className="page-toolbar">
              <Toolbar>
                <div className="list-filters">
                  {showCommunity && (
                    <select value={selectedCommunity?.zev ?? ''} onChange={(event) => changeCommunity(event.target.value)} aria-label={t('inbox.filter.community')}>
                      <option value="">{t('inbox.allCommunities')}</option>
                      {memberships.map((membership) => (
                        <option key={membership.zev} value={membership.zev}>{membership.zev_name}</option>
                      ))}
                    </select>
                  )}
                  {years.length > 1 && (
                    <select value={selectedYear} onChange={(event) => setYear(event.target.value)} aria-label={t('inbox.outbox.year')}>
                      <option value="">{t('inbox.outbox.allYears')}</option>
                      {years.map((value) => <option key={value} value={value}>{value}</option>)}
                    </select>
                  )}
                  <FilterTabs<KindFilter>
                    label={t('inbox.filter.kind')}
                    value={kind}
                    onChange={setKind}
                    tabs={tabs}
                  />
                </div>
              </Toolbar>
            </section>
          )}
          {visible.length === 0 ? (
            <p className="muted" role="status">{t('inbox.filter.none')}</p>
          ) : (
            <DocumentsList documents={visible} showCommunity={showCommunity && !selectedCommunity} />
          )}
          <IssueLegend />
        </>
      )}
    </div>
  )
}
