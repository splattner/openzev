import { SortableHeader, useTableSorting } from '../components/tableSorting'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faEnvelope } from '@fortawesome/free-solid-svg-icons'
import { skipToken, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { getLatestEmailLog } from '../features/invoices/emailLogs'
import { isDeliveryUnknown } from '../features/invoices/invoiceRowState'
import { formatApiError } from '../lib/api/errors'
import { useWriteScope } from '../lib/useWriteScope'
import { usePageNavigation } from '../lib/usePageNavigation'
import { useCommunityAccess } from '../lib/communityAccess'
import { Badge } from '../components/Badge'
import { EmailLogsModal } from '../components/EmailLogsModal'
import { ScopeGuard } from '../components/ScopeGuard'
import { Notice } from '../components/Notice'
import { PageState } from '../components/PageState'
import { formatShortDate, useAppSettings } from '../lib/appSettings'
import { fetchInvoice, fetchInvoices, retryFailedEmail } from '../lib/api/invoices'
import { queryKeys } from '../lib/api/queryKeys'
import { useManagedZev } from '../lib/managedZev'
import { useAuth } from '../lib/auth'
import { useToast } from '../lib/toast'
import type { Invoice, InvoiceListFilters } from '../types/api'
import { IssueLegend, IssueText } from '../components/IssueText'
import { EmptyState } from '../components/EmptyState'

type EmailFilter = 'all' | 'failed' | 'unknown' | 'pending' | 'sent'

const FILTERABLE: EmailFilter[] = ['all', 'failed', 'unknown', 'pending', 'sent']

function EmailStatus({ invoice, status }: { invoice: Invoice; status: Invoice['last_email_status'] }) {
    const { t } = useTranslation()
    if (!status) return <span className="muted">{t('pages.billingEmails.noEmailYet')}</span>
    const label = t(`pages.invoices.emailLogs.status.${status}`)
    if (status === 'failed') return <IssueText>{label}</IssueText>
    if (isDeliveryUnknown(invoice)) return <IssueText tone="warning">{label}</IssueText>
    if (status === 'pending') return <Badge status={status} domain="email">{label}</Badge>
    return <span>{label}</span>
}

const DELIVERY_STATUSES = ['approved', 'sent', 'paid']
// Each automatic retry gets its own log and starts a new polling window.
const ATTEMPT_TIMEOUT_MS = 90_000

function attemptKey(invoice: Invoice) {
    return `${invoice.last_email_log_id ?? invoice.id}:${invoice.last_email_status}`
}

function retryTarget(row: Invoice, detail: Invoice) {
    if (!row.last_email_log_id || row.last_email_log_id !== detail.last_email_log_id) return
    for (const invoice of [row, detail]) {
        if (!DELIVERY_STATUSES.includes(invoice.status) || invoice.participant_anonymized_at ||
            invoice.last_email_status !== 'failed') return
    }
    const latest = getLatestEmailLog(detail)
    if (latest?.status === 'failed' && latest.recipient) return latest.id
}

/** Until the list refreshes, an accepted retry still shows the old failed log. */
function useDeliveryList(zevId: string, filters: InvoiceListFilters) {
    // An expired attempt stays blocked until the server reports a change.
    const [deadlines, setDeadlines] = useState(new Map<string, number>())
    const nextDeadline = Math.min(...[...deadlines.values()].filter(Boolean))
    const query = useQuery({
        queryKey: queryKeys.invoices.list(zevId, filters),
        queryFn: () => fetchInvoices(zevId, filters),
        enabled: !!zevId,
        refetchInterval: Number.isFinite(nextDeadline) ? 3000 : false,
    })
    const track = (invoice: Invoice) => {
        const until = Date.now() + ATTEMPT_TIMEOUT_MS
        setDeadlines(previous => new Map(previous).set(attemptKey(invoice), until))
    }

    useEffect(() => {
        const rows = query.data
        if (!rows) return
        const until = Date.now() + ATTEMPT_TIMEOUT_MS
        setDeadlines(previous => {
            const next = new Map<string, number>()
            for (const invoice of rows) {
                const key = attemptKey(invoice)
                if (invoice.last_email_status === 'pending' || previous.has(key)) {
                    next.set(key, previous.get(key) ?? until)
                }
            }
            return next
        })
    }, [query.data])

    useEffect(() => {
        if (!Number.isFinite(nextDeadline)) return
        const timeout = window.setTimeout(() => {
            setDeadlines(previous => new Map([...previous].map(([key, end]) => [key, end <= nextDeadline ? 0 : end])))
        }, Math.max(0, nextDeadline - Date.now()))
        return () => window.clearTimeout(timeout)
    }, [nextDeadline])

    const deadlineFor = (invoice: Invoice) => deadlines.get(attemptKey(invoice))
    const statusFor = (invoice: Invoice) => deadlineFor(invoice) === undefined ? invoice.last_email_status : 'pending'
    return { query, deadlineFor, statusFor, track }
}

export function BillingEmailsPage() {
    const { user } = useAuth()
    const { selectedZevId } = useManagedZev()
    return <BillingEmailsContent key={`${user?.id}:${selectedZevId}`} />
}

function BillingEmailsContent() {
    const { canWriteSelectedCommunity } = useCommunityAccess()
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { selectedZevId } = useManagedZev()
    const { pushToast } = useToast()
    const queryClient = useQueryClient()
    const { searchParams, updateParams } = usePageNavigation()
    const invoiceId = searchParams.get('invoice_id')?.toLowerCase() ?? null
    const [filter, setFilter] = useState<EmailFilter>('all')
    const statusSelect = useRef<HTMLSelectElement>(null)
    const [historyId, setHistoryId] = useState<string | null>(null)
    const opener = useRef<HTMLButtonElement>(null)
    const { user } = useAuth()
    const { scope, isCurrent, assertWritable } = useWriteScope({
        selectedZevId, accountId: user?.id, canWrite: canWriteSelectedCommunity,
    }, t('common.error'))

    const filters = invoiceId === null ? { status: DELIVERY_STATUSES.join(',') } : { invoice_id: invoiceId }
    const { query: invoicesQuery, deadlineFor, statusFor, track } = useDeliveryList(selectedZevId, filters)
    const { data: deliveryInvoices = [], refetch } = invoicesQuery
    const invoices = deliveryInvoices.filter(
        invoice => invoiceId !== null || filter === 'all' || statusFor(invoice) === filter,
    )
    const sorting = useTableSorting(invoices, {
        invoice: row => row.invoice_number,
        period: row => row.period_start,
        participant: row => row.participant_name,
        emailStatus: statusFor,
    })

    const row = deliveryInvoices.find(invoice => invoice.id === historyId)
    useEffect(() => { setHistoryId(null) }, [invoiceId])
    useEffect(() => {
        if (!row || invoicesQuery.isError) setHistoryId(null)
    }, [row, invoicesQuery.isError])

    const history = useQuery({
        queryKey: queryKeys.invoices.emailHistory(row?.id, row?.last_email_log_id, row?.last_email_status),
        queryFn: row ? () => fetchInvoice(row.id) : skipToken,
        retry: false,
        gcTime: 0,
    })
    const deadline = row && deadlineFor(row)
    const retryLogId = row && deadline === undefined && canWriteSelectedCommunity && history.isSuccess && !history.isFetching
        ? retryTarget(row, history.data)
        : undefined

    const retry = useMutation({
        mutationFn: ({ invoice, logId, submitted }: { invoice: Invoice; logId: string; submitted: typeof scope }) => {
            assertWritable(submitted)
            return retryFailedEmail(invoice.id, logId)
        },
        onSuccess: (_data, { invoice, submitted }) => {
            if (!isCurrent(submitted)) return
            track(invoice)
            pushToast(t('pages.billingEmails.retryQueued'), 'success')
            void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.lists() })
            void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.periodOverviewsForZev(selectedZevId) })
            void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.mine() })
            void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.detail(invoice.id) })
        },
        onError: (error, { submitted, invoice }) => {
            if (!isCurrent(submitted)) return
            pushToast(formatApiError(error, t('pages.billingEmails.retryFailed')), 'error')
            void refetch()
            void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.detail(invoice.id) })
        },
    })

    const timeoutNotice = (
        <Notice tone="warning" actions={
            <button type="button" className="button button-secondary button-compact"
                disabled={invoicesQuery.isFetching} onClick={() => void refetch()}>
                {t('pages.billingEmails.checkStatus')}
            </button>
        }>
            {t('pages.invoices.messages.emailPollingTimeout')}
        </Notice>
    )
    let historyFeedback
    if (history.isLoading) {
        historyFeedback = <p role="status">{t('common.loading')}</p>
    } else if (history.isError) {
        historyFeedback = <Notice tone="error" onRetry={() => void history.refetch()}>{t('pages.billingEmails.historyFailed')}</Notice>
    } else if (deadline === 0) {
        historyFeedback = timeoutNotice
    } else if (deadline && row?.last_email_status === 'failed') {
        historyFeedback = <p role="status">{t('pages.billingEmails.retryQueued')}</p>
    }
    // A different status filter can hide every history link mentioned in a notice.
    function revealStatus(status: 'failed' | 'unknown') {
        if (invoiceId !== null || filter === 'all' || filter === status) return null
        return (
            <button type="button" className="button button-secondary button-compact" onClick={() => {
                // Commit the new value before keyboard focus moves to the selector.
                flushSync(() => setFilter(status))
                statusSelect.current?.focus()
            }}>
                {t(status === 'failed' ? 'pages.billingEmails.showFailed' : 'pages.billingEmails.showUnknown')}
            </button>
        )
    }

    const content = deliveryInvoices.length === 0 ? (
        invoiceId !== null
            ? <EmptyState titleKey="pages.billingEmails.invoiceUnavailable" />
            : <EmptyState titleKey="pages.billingEmails.emptyTitle" descriptionKey="pages.billingEmails.emptyDescription" />
    ) : (
        <div className="page-stack issue-scope">
            {deliveryInvoices.some(invoice => deadlineFor(invoice) === 0) && timeoutNotice}
            {invoiceId === null && deliveryInvoices.some(invoice => statusFor(invoice) === 'failed') && (
                <Notice tone="error" role="status" actions={revealStatus('failed')}>{t('pages.billingEmails.failedBanner')}</Notice>
            )}

            {deliveryInvoices.some(isDeliveryUnknown) && (
                <Notice tone="warning" actions={revealStatus('unknown')}>
                    {t('pages.billingEmails.unknownBanner')}
                    {canWriteSelectedCommunity && ` ${t('pages.billingEmails.checkBeforeResending')}`}
                </Notice>
            )}

            {invoiceId === null && (
                <section className="filter-bar">
                    <div className="filter-bar-fields">
                        <label>
                            <span>{t('pages.billingEmails.filter')}</span>
                            <select ref={statusSelect} value={filter} onChange={(event) => setFilter(event.target.value as EmailFilter)}>
                                {FILTERABLE.map((value) => (
                                    <option key={value} value={value}>
                                        {t(`pages.billingEmails.filters.${value}`)}
                                    </option>
                                ))}
                            </select>
                        </label>
                    </div>
                </section>
            )}

            {invoices.length === 0 && (
                <EmptyState
                    titleKey="pages.billingEmails.noMatchesTitle"
                    actions={[{ labelKey: 'pages.billingEmails.showAll', variant: 'secondary', onClick: () => setFilter('all') }]}
                />
            )}

            <section className="table-card" hidden={invoices.length === 0}>
                <div className="table-scroll">
                    <table className="billing-workflow-table">
                        <thead>
                            <tr>
                                <SortableHeader {...sorting.header('invoice')}>{t('pages.billingEmails.col.invoice')}</SortableHeader>
                                <SortableHeader {...sorting.header('period')}>{t('pages.billingEmails.col.period')}</SortableHeader>
                                <SortableHeader {...sorting.header('participant')}>{t('pages.billingEmails.col.participant')}</SortableHeader>
                                <SortableHeader {...sorting.header('emailStatus')}>{t('pages.billingEmails.col.emailStatus')}</SortableHeader>
                                <th>{t('pages.billingEmails.col.actions')}</th>
                            </tr>
                        </thead>
                        <tbody>
                            {sorting.rows.map((invoice) => (
                                <tr key={invoice.id}>
                                    <td>{invoice.invoice_number}</td>
                                    <td className="billing-period-cell">
                                        {formatShortDate(invoice.period_start, settings)} –{' '}
                                        {formatShortDate(invoice.period_end, settings)}
                                    </td>
                                    <td>{invoice.participant_name}</td>
                                    <td>
                                        {deadlineFor(invoice) === 0
                                            ? t('pages.billingEmails.awaitingUpdate')
                                            : <EmailStatus invoice={invoice} status={statusFor(invoice)} />}
                                    </td>
                                    <td>
                                        <div className="actions-row actions-row-wrap">
                                            <button
                                                type="button"
                                                className="button button-secondary button-compact"
                                                onClick={event => {
                                                    opener.current = event.currentTarget
                                                    setHistoryId(invoice.id)
                                                }}
                                            >
                                                <FontAwesomeIcon icon={faEnvelope} fixedWidth />
                                                {t('pages.billingEmails.viewHistory')}
                                            </button>
                                            {canWriteSelectedCommunity && isDeliveryUnknown(invoice) && (
                                                <Link className="button button-primary button-compact" to={`/billing/invoices/${invoice.id}`}>
                                                    {t('pages.overview.cards.reviewDelivery')}
                                                </Link>
                                            )}
                                        </div>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </section>

            <IssueLegend />

            {row && (
                <EmailLogsModal
                    invoiceNumber={row.invoice_number}
                    emailLogs={history.data?.email_logs}
                    onClose={() => setHistoryId(null)}
                    returnFocusRef={opener}
                    feedback={historyFeedback}
                    retry={retryLogId ? {
                        logId: retryLogId,
                        pending: retry.isPending,
                        submit: () => retry.mutate({ invoice: row, logId: retryLogId, submitted: scope }),
                    } : undefined}
                />
            )}
        </div>
    )

    return (
        <ScopeGuard skeleton="tableRows">
            {invoiceId !== null && (
                <div className="actions-row">
                    <button
                        type="button"
                        className="button button-secondary button-compact"
                        onClick={() => {
                            updateParams(params => params.delete('invoice_id'))
                            setFilter('all')
                        }}
                    >
                        {t('pages.billingEmails.clearInvoiceFilter')}
                    </button>
                </div>
            )}
            <PageState
                isLoading={invoicesQuery.isLoading}
                isError={invoicesQuery.isError}
                skeleton="tableRows"
                error={t('pages.billingEmails.failed')}
                onRetry={() => void invoicesQuery.refetch()}
                isRetrying={invoicesQuery.isFetching}
            >
                {content}
            </PageState>
        </ScopeGuard>
    )
}
