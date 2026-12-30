import { useQuery } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { AppTabs } from '../../components/AppTabs'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faDownload } from '@fortawesome/free-solid-svg-icons'
import { Notice } from '../../components/Notice'
import { PdfPreview } from '../../components/PdfPreview'
import { YearPicker } from '../../components/YearPicker'
import { PageSkeleton } from '../../components/PageSkeleton'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { downloadBlob } from '../../lib/downloadBlob'
import { downloadInboxDocument, listInboxDocuments } from '../../lib/api/inbox'
import { queryKeys } from '../../lib/api/queryKeys'
import { useAuth } from '../../lib/auth'
import { ownParticipantIds } from '../../lib/membership'
import { usePdfObjectUrl } from '../../lib/usePdfObjectUrl'
import type { DeliveredDocument } from '../../types/api'

type ParticipantYearDocumentsProps = {
  userId: number
  /** The community to read from; omitted, every community the account takes part in. */
  zevId?: string
  year: number
  onYearChange: (year: number) => void
}

type DocumentKind = 'annual-statement' | 'tax-overview'

type DocumentDescriptor = {
  kind: DocumentKind
  titleKey: 'pages.reports.annualStatement.title' | 'pages.reports.financialSummary.title'
  descriptionKey:
    | 'pages.reports.annualStatement.description'
    | 'pages.reports.financialSummary.description'
  filenamePrefix: string
  /** The inbox kind this tab reads: what the operator issued, not a live render. */
  inboxKind: 'annual_statement' | 'financial_summary'
}

const DESCRIPTORS: DocumentDescriptor[] = [
  {
    kind: 'annual-statement',
    titleKey: 'pages.reports.annualStatement.title',
    descriptionKey: 'pages.reports.annualStatement.description',
    filenamePrefix: 'annual-statement',
    inboxKind: 'annual_statement',
  },
  {
    kind: 'tax-overview',
    titleKey: 'pages.reports.financialSummary.title',
    descriptionKey: 'pages.reports.financialSummary.description',
    filenamePrefix: 'financial-summary',
    inboxKind: 'financial_summary',
  },
]

const YEAR_FILTER = { kinds: DESCRIPTORS.map(({ inboxKind }) => inboxKind) }

function AnnualDocumentPanel({
  descriptor,
  year,
  document,
  active,
  tabbed,
}: {
  descriptor: DocumentDescriptor
  year: number
  document: DeliveredDocument
  active: boolean
  tabbed: boolean
}) {
  const { t } = useTranslation()
  const { settings } = useAppSettings()
  const [requested, setRequested] = useState(() => active)
  const [retryAttempt, setRetryAttempt] = useState(0)
  const statusRef = useRef<HTMLDivElement>(null)
  const retryFocusPending = useRef(false)

  useEffect(() => {
    if (active) setRequested(true)
  }, [active])

  const documentId = document.id
  const fetcher = useMemo(() => {
    return (signal: AbortSignal) => downloadInboxDocument(documentId, signal)
    // Retry changes the fetcher identity.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [documentId, retryAttempt])

  const { url, blob, loading, error } = usePdfObjectUrl(fetcher, requested)

  useEffect(() => {
    if (loading && retryFocusPending.current) {
      retryFocusPending.current = false
      statusRef.current?.focus()
    }
  }, [loading])

  const documentLabel = t(descriptor.titleKey) as string
  const frameTitle = t('pages.reports.documentTitle', { document: documentLabel, year }) as string
  const filename = document.file_name || `${descriptor.filenamePrefix}-${year}.pdf`

  const downloadButton = (
    <button
      type="button"
      className="button button-primary"
      disabled={!blob}
      onClick={() => {
        if (blob) downloadBlob(blob, filename)
      }}
    >
      <FontAwesomeIcon icon={faDownload} fixedWidth />
      {t('pdf.download')}
    </button>
  )

  // Preserve the viewer when a refresh adds the second type. A lone PDF has no tab.
  const standalone = tabbed ? {} : { role: 'group' as const, 'aria-labelledby': undefined, 'aria-label': frameTitle }
  return (
    <AppTabs.Panel value={descriptor.kind} aria-busy={loading} {...standalone}>
      <p className="muted m-0">{t(descriptor.descriptionKey)}</p>
      <p className="muted m-0">
        {t('pages.reports.issuedOn', { date: formatShortDate(document.delivered_at.slice(0, 10), settings) })}
      </p>
      {/* Keep focus here when Retry replaces the error with the viewer. */}
      <div
        ref={statusRef}
        tabIndex={-1}
        aria-busy={loading}
        aria-label={frameTitle}
        className="yearly-document-status"
      >
        {url && blob ? (
          <PdfPreview
            src={url}
            title={frameTitle}
            actions={downloadButton}
            openInNewTabFetcher={() => Promise.resolve(blob)}
          />
        ) : (
          <>
            <div className="actions-row actions-row-wrap">
              {downloadButton}
            </div>
            {loading ? (
              <>
                <p className="muted m-0" role="status" aria-live="polite">
                  {t('pages.reports.preparingDocument', { document: documentLabel, year })}
                </p>
                <div className="yearly-document-skeleton">
                  <PageSkeleton variant="card" />
                </div>
              </>
            ) : error ? (
              <div className="card error-banner page-stack" role="alert">
                <p className="m-0">{t('pages.reports.documentLoadFailed')}</p>
                <div className="actions-row">
                  <button
                    className="button button-secondary button-compact"
                    type="button"
                    onClick={() => {
                      retryFocusPending.current = true
                      setRetryAttempt((n) => n + 1)
                    }}
                  >
                    {t('common.retry')}
                  </button>
                </div>
              </div>
            ) : null}
          </>
        )}
      </div>
    </AppTabs.Panel>
  )
}

/**
 * The newest current document of ``kind`` for ``year`` that was issued to one of the account's own
 * participations (in ``zevId`` when given).
 */
export function issuedDocumentFor(
  documents: readonly DeliveredDocument[],
  kind: DocumentDescriptor['inboxKind'],
  year: number,
  ownIds: ReadonlySet<string>,
  zevId?: string,
): DeliveredDocument | undefined {
  return documents
    .filter((document) =>
      document.kind === kind
      && document.participant != null && ownIds.has(document.participant)
      && (!zevId || document.zev === zevId)
      && !document.superseded_at && !document.withdrawn_at
      && document.period_start?.slice(0, 4) === String(year))
    .sort((a, b) => b.delivered_at.localeCompare(a.delivered_at))[0]
}

/** The years for which the account has a current document of one of ``kinds``, newest first. */
export function issuedYears(
  documents: readonly DeliveredDocument[],
  kinds: ReadonlyArray<DocumentDescriptor['inboxKind']>,
  ownIds: ReadonlySet<string>,
  zevId?: string,
): number[] {
  const found = new Set<number>()
  for (const document of documents) {
    if (!(kinds as readonly string[]).includes(document.kind)) continue
    if (document.participant == null || !ownIds.has(document.participant)) continue
    if (zevId && document.zev !== zevId) continue
    if (document.superseded_at || document.withdrawn_at || !document.period_start) continue
    found.add(Number(document.period_start.slice(0, 4)))
  }
  return [...found].sort((a, b) => b - a)
}

export function ParticipantYearDocuments({ userId, zevId, year, onYearChange }: ParticipantYearDocumentsProps) {
  const { t } = useTranslation()
  const { user } = useAuth()
  const [preferred, setPreferred] = useState<DocumentKind>('annual-statement')
  // Its own cache entry: the filter makes it a different list from *My documents*.
  const query = useQuery({
    queryKey: queryKeys.inbox.list('mine', YEAR_FILTER),
    queryFn: () => listInboxDocuments(YEAR_FILTER),
  })
  const ownIds = useMemo(() => ownParticipantIds(user), [user])

  const documents = query.data
  const years = useMemo(
    () => (documents ? issuedYears(documents, YEAR_FILTER.kinds, ownIds, zevId) : []),
    [documents, ownIds, zevId],
  )
  const shownYear = years.includes(year) ? year : years[0]
  const available = DESCRIPTORS.flatMap((descriptor) => {
    if (!documents || !shownYear) return []
    const document = issuedDocumentFor(documents, descriptor.inboxKind, shownYear, ownIds, zevId)
    return document ? [{ descriptor, document }] : []
  })
  return (
    <div className="page-stack">
      {query.isError && (
        <Notice tone="error" onRetry={() => void query.refetch()} isRetrying={query.isFetching}>{t('inbox.failed')}</Notice>
      )}
      {query.isPending && query.isPaused && <Notice tone="warning">{t('inbox.offline')}</Notice>}
      {query.isLoading && <PageSkeleton variant="card" />}
      {query.isSuccess && !available.length && (
        <p className="card m-0">{t('pages.reports.notIssued')}</p>
      )}
      {years.length > 1 && (
        <YearPicker
          className="participant-document-year"
          id="participant-year-select"
          label={t('pages.reports.year')}
          years={years}
          value={shownYear}
          onChange={onYearChange}
        />
      )}
      {available.length > 0 && (
        <YearPreview
          key={`${userId}-${zevId ?? ''}-${shownYear}`}
          year={shownYear}
          singleYear={years.length === 1}
          available={available}
          preferred={preferred}
          onSelect={setPreferred}
        />
      )}
    </div>
  )
}

/** Keep the current PDF on refresh, but carry only an explicit tab choice to another year. */
function YearPreview({ year, singleYear, available, preferred, onSelect }: {
  year: number
  singleYear: boolean
  available: { descriptor: DocumentDescriptor; document: DeliveredDocument }[]
  preferred: DocumentKind
  onSelect: (kind: DocumentKind) => void
}) {
  const { t } = useTranslation()
  const [active, setActive] = useState(preferred)
  const first = available[0].descriptor
  const tabbed = available.length > 1
  if (!tabbed && active !== first.kind) setActive(first.kind)

  return (
    <section id="yearly-documents-preview" aria-label={t('pages.reports.participantDescription')}>
      {singleYear && tabbed && <p className="mt-0">{t('pages.reports.year')} {year}</p>}
      <AppTabs
        value={active}
        onChange={(value) => {
          if (value === 'annual-statement' || value === 'tax-overview') {
            setActive(value)
            onSelect(value)
          }
        }}
        keepMounted={false}
        activateTabWithKeyboard={false}
      >
        {tabbed ? (
          <AppTabs.List aria-label={t('pages.reports.documentTabs')}>
            {available.map(({ descriptor }) => (
              <AppTabs.Tab key={descriptor.kind} value={descriptor.kind}>
                {t(descriptor.titleKey)}
              </AppTabs.Tab>
            ))}
          </AppTabs.List>
        ) : (
          <h2 className="m-0">{singleYear
            ? t('pages.reports.documentTitle', { document: t(first.titleKey), year })
            : t(first.titleKey)}</h2>
        )}
        {available.map(({ descriptor, document }) => (
          <AnnualDocumentPanel
            key={descriptor.kind}
            descriptor={descriptor}
            year={year}
            document={document}
            active={active === descriptor.kind}
            tabbed={tabbed}
          />
        ))}
      </AppTabs>
    </section>
  )
}
