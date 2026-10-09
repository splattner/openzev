import { useQuery } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router-dom'
import { InvoicePeriodRowsTable } from '../features/invoices/InvoicePeriodRowsTable'
import { InvoiceBatchActions } from '../features/invoices/InvoiceBatchActions'
import { InvoiceRowToolbar } from '../features/invoices/InvoiceRowToolbar'
import { InvoiceDeleteModal } from '../features/invoices/InvoiceDeleteModal'
import { RecordPaymentModal, type RecordPaymentValues } from '../features/invoices/RecordPaymentModal'
import { InvoicesEmptyState } from '../features/invoices/InvoicesEmptyState'
import { paymentErrorText } from '../features/invoices/paymentReference'
import { useInvoiceActions } from '../features/invoices/useInvoiceActions'
import {
    pendingInvoiceWork,
    pdfWatchIsFinished,
    pdfWatchRefetchInterval,
    usePdfWatch,
} from '../features/invoices/pdfWatch'
import { PeriodCharges } from '../features/charges/PeriodCharges'
import { PeriodSelector } from '../components/PeriodSelector'
import { EmailLogsModal } from '../components/EmailLogsModal'
import {
    billingPeriodName,
    alignedPeriodEndingWith,
    firstAlignedBillingPeriod,
    isBillingAlignedPeriod,
    type BillingInterval,
} from '../lib/billingPeriod'
import { useBillingPeriodParams } from '../lib/useBillingPeriodParams'
import { createSearch } from '../lib/search'
import { filterInvoiceRows, searchInvoiceRows, type InvoiceRowFilter } from '../features/invoices/invoiceRowFilters'
import { fetchInvoicePeriodOverview } from '../lib/api/invoices'
import { queryKeys } from '../lib/api/queryKeys'
import { useAuth } from '../lib/auth'
import { useManagedZev } from '../lib/managedZev'
import { repeatedParties } from '../lib/participantFormat'
import { useCommunityAccess, useScopeNote } from '../lib/communityAccess'
import { PageHeader } from '../components/PageHeader'
import { Notice } from '../components/Notice'
import { PageSkeleton } from '../components/PageSkeleton'
import { ScopeGuard } from '../components/ScopeGuard'

const READ_ONLY_ROW_ITEMS = new Set(['review-conflict', 'review-corrections', 'review-draft', 'open-pdf', 'email-history'])
/** Actions that create invoices: offered for whole billing periods only. */
const GENERATING_ITEMS = new Set(['generate', 'generate-again', 'generate-all'])

export function InvoicesPage() {
    const { t } = useTranslation()
    const scopeNote = useScopeNote()
    const { selectedZev } = useManagedZev()
    return (
        <div className="page-stack plain-feedback">
            <PageHeader
                eyebrow={selectedZev?.name}
                communitySwitch
                scopeNote={scopeNote}
                title={t('pages.invoices.title')}
                description={t('pages.invoices.description')}
            />
            <InvoicesContent />
        </div>
    )
}

/** Period-scoped billing body; its standalone page or hub owns the header. */
export function InvoicesContent() {
    const { t, i18n } = useTranslation()
    const { selectedZevId, selectedZev } = useManagedZev()
    const { user } = useAuth()

    const interval: BillingInterval = (selectedZev?.billing_interval as BillingInterval) ?? 'monthly'
    const communityStart = selectedZev?.start_date ?? null
    const minPeriod = useMemo(
        () => firstAlignedBillingPeriod(communityStart, interval),
        [communityStart, interval],
    )

    const { period: range, setPeriod, isReady: periodReady } = useBillingPeriodParams({
        interval,
        ready: !!selectedZev,
        scopeId: selectedZevId,
        fallback: 'previous-complete',
        minimumRangeStart: communityStart,
        minimumFallback: minPeriod,
        scopeChange: 'align',
    })
    const period = { period_start: range.from, period_end: range.to }
    // Historical links keep their exact range; this page generates whole periods.
    const wholePeriod = !range.from || isBillingAlignedPeriod(range.from, range.to, interval)
    const enclosingPeriod = wholePeriod ? null : alignedPeriodEndingWith(range, interval)

    // The watch controls the overview refetch interval.
    const { pdfWatch, pdfWatchExpired, startPdfWatch, stopPdfWatch, expirePdfWatch } = usePdfWatch()
    useEffect(() => {
        stopPdfWatch()
    }, [user?.id, selectedZevId, period.period_start, period.period_end, stopPdfWatch])

    const [deleteModalInvoiceId, setDeleteModalInvoiceId] = useState<string | null>(null)
    const [recordPaymentInvoiceId, setRecordPaymentInvoiceId] = useState<string | null>(null)
    const [historyId, setHistoryId] = useState<string | null>(null)
    const [rowFilter, setRowFilter] = useState<InvoiceRowFilter>(null)
    const [searchTerm, setSearchTerm] = useState('')

    // A dialog targets one community's invoice: reset it on scope change.
    const { isZevScope: isManagedScope, canWriteSelectedCommunity } = useCommunityAccess()
    useEffect(() => {
        setDeleteModalInvoiceId(null)
        setRecordPaymentInvoiceId(null)
        setHistoryId(null)
    }, [user?.id, selectedZevId, canWriteSelectedCommunity, period.period_start, period.period_end])

    useEffect(() => {
        setRowFilter(null)
        setSearchTerm('')
    }, [user?.id, selectedZevId, period.period_start, period.period_end])

    const periodOverviewQuery = useQuery({
        queryKey: queryKeys.invoices.periodOverview(selectedZevId, period.period_start, period.period_end),
        queryFn: () =>
            fetchInvoicePeriodOverview({
                zev_id: selectedZevId,
                period_start: period.period_start,
                period_end: period.period_end,
            }),
        enabled: periodReady && !!selectedZevId,
        // Read the query's own rows; derived state would lag a render behind.
        refetchInterval: (query) => pdfWatchRefetchInterval(pdfWatch, query.state.data?.rows ?? []),
        refetchIntervalInBackground: true,
    })

    const rows = periodOverviewQuery.data?.rows ?? []
    // Charges follow the backend rule: any invoice past draft freezes the period's charges.
    const periodHasIssuedInvoice = rows.some(
        (row) => row.invoice !== null && row.invoice.status !== 'draft' && row.invoice.status !== 'cancelled',
    )
    const { pendingGeneration, count: pendingWorkCount } = pendingInvoiceWork(rows, pdfWatch)
    const isWaitingForPdfs = pdfWatch !== null && pendingWorkCount > 0

    const pendingWorkRef = useRef(pendingWorkCount)
    useEffect(() => {
        pendingWorkRef.current = pendingWorkCount
    }, [pendingWorkCount])

    // End the watch when every invoice has its document. A deadline that
    // passes first is reported: the work may still finish, or never will.
    useEffect(() => {
        if (!pdfWatch) return
        if (pdfWatchIsFinished(pdfWatch, pendingWorkCount, Date.now())) {
            if (pendingWorkCount > 0) expirePdfWatch()
            else stopPdfWatch()
            return
        }
        const timer = window.setTimeout(() => (pendingWorkRef.current > 0 ? expirePdfWatch() : stopPdfWatch()), pdfWatch.until - Date.now())
        return () => window.clearTimeout(timer)
    }, [pdfWatch, pendingWorkCount, stopPdfWatch, expirePdfWatch])

    const {
        deleteMutation,
        paymentPending,
        recordPayment,
        downloadAllPdfsMutation,
        anyBatchPending,
        rowCounts,
        recommendedBatchAction,
        batchMenuItems,
        getPrimaryRowAction,
        getRowMenuItems,
        getRowWork,
        tariffProblem,
        blockedApprovals,
        approvedCount,
    } = useInvoiceActions({
        selectedZevId,
        period,
        rows,
        accountId: user?.id,
        canWrite: canWriteSelectedCommunity,
        canGenerate: wholePeriod,
        pendingGeneration,
        onEmailHistory: setHistoryId,
        onDeleteClick: (invoiceId) => setDeleteModalInvoiceId(invoiceId),
        onRecordPaymentClick: setRecordPaymentInvoiceId,
        onPdfQueued: startPdfWatch,
    })

    const tariffProblemRef = useRef<HTMLDivElement>(null)
    const tariffProblemMessage = tariffProblem?.message
    useEffect(() => {
        if (!tariffProblemMessage) return
        const frame = requestAnimationFrame(() => {
            if (document.activeElement?.matches('input, textarea, select, [contenteditable="true"]')) return
            tariffProblemRef.current?.scrollIntoView({ block: 'center' })
        })
        return () => cancelAnimationFrame(frame)
    }, [tariffProblemMessage])

    const offered = (item: { key: string }) =>
        (canWriteSelectedCommunity || READ_ONLY_ROW_ITEMS.has(item.key)) && (wholePeriod || !GENERATING_ITEMS.has(item.key))
    const primaryRowAction = (row: typeof rows[number]) => {
        const action = getPrimaryRowAction(row)
        return action && offered(action) ? action : null
    }
    const rowMenuItems = (row: Parameters<typeof getRowMenuItems>[0]) => getRowMenuItems(row).filter(offered)
    const batchAction = recommendedBatchAction && offered(recommendedBatchAction) ? recommendedBatchAction : null
    const batchItems = batchMenuItems.filter(offered)
    const showBatchActions = isManagedScope && rows.length > 0 && Boolean(batchAction || batchItems.length || rowCounts.pdfs)

    // Search and status affect visible rows only. Batch actions use the full period.
    const repeatedPartyIds = repeatedParties(rows.map(row => row.party_id))
    const search = createSearch(searchTerm)
    const filtered = rowFilter !== null || !!search.text
    const matchingRows = searchInvoiceRows(rows, search, repeatedPartyIds)
    const visibleRows = filterInvoiceRows(matchingRows, rowFilter, getRowWork)
    const historyInvoice = historyId && rows.find(row => row.invoice?.id === historyId)?.invoice
    useEffect(() => {
        if (historyId && !historyInvoice) setHistoryId(null)
    }, [historyId, historyInvoice])

    const recordPaymentInvoice = recordPaymentInvoiceId
        ? rows.find((row) => row.invoice?.id === recordPaymentInvoiceId)?.invoice ?? null
        : null
    // A late success must not close a dialog opened for another invoice.
    const handleRecordPaymentSubmit = (values: RecordPaymentValues) => {
        if (!recordPaymentInvoice) return
        const submittedInvoiceId = recordPaymentInvoice.id
        recordPayment(
            submittedInvoiceId,
            values,
            () => setRecordPaymentInvoiceId((current) => current === submittedInvoiceId ? null : current),
        )
    }

    const content = (
        <div className="invoice-period-view plain-feedback">
            <div className="invoice-command-bar">
                <PeriodSelector
                    interval={interval}
                    from={period.period_start}
                    to={period.period_end}
                    allowCustomRange={false}
                    minFrom={minPeriod?.from}
                    onChange={setPeriod}
                    compact
                />

                {showBatchActions && (
                    <InvoiceBatchActions
                        recommendedAction={batchAction}
                        menuItems={batchItems}
                        pdfCount={rowCounts.pdfs}
                        anyBatchPending={anyBatchPending}
                        onDownloadAll={() => downloadAllPdfsMutation.mutate()}
                    />
                )}
            </div>

            {enclosingPeriod && (
                <Notice tone="warning">
                    <p>{t('pages.invoices.unalignedPeriod.notice')}</p>
                    <div className="actions-row">
                        <button
                            type="button"
                            className="button button-secondary button-compact"
                            onClick={() => setPeriod(enclosingPeriod)}
                        >
                            {t('pages.invoices.unalignedPeriod.show', {
                                period: billingPeriodName(enclosingPeriod.from, enclosingPeriod.to, i18n.resolvedLanguage || i18n.language),
                            })}
                        </button>
                    </div>
                </Notice>
            )}

            {!!blockedApprovals?.length && (
                <Notice tone="warning">
                    <strong>
                        {approvedCount > 0 && t('pages.invoices.batch.approvedAll', { count: approvedCount })}{' '}
                        {t('pages.invoices.batch.approvalBlocked', { count: blockedApprovals.length })}
                    </strong>
                    {blockedApprovals.map(item => (
                        <div key={item.invoice_number}>
                            {t('pages.invoices.batch.blockedReason', {
                                number: item.invoice_number,
                                reason: paymentErrorText(t, item) ?? t('pages.invoices.paymentError.invalid'),
                            })}
                        </div>
                    ))}
                </Notice>
            )}

            {tariffProblem && (
                <div ref={tariffProblemRef}>
                    <Notice tone="error">
                        <p className="m-0">{tariffProblem.message}</p>
                        {tariffProblem.action && (
                            <Link to={tariffProblem.action.to} className="button button-secondary mt-05">
                                {t(tariffProblem.action.label)}
                            </Link>
                        )}
                    </Notice>
                </div>
            )}

            {pdfWatchExpired && <Notice tone="warning" onRetry={() => void periodOverviewQuery.refetch()} isRetrying={periodOverviewQuery.isFetching}>{t('pages.invoices.workUnresolved')}</Notice>}

            {periodOverviewQuery.isError && periodOverviewQuery.data && (
                <Notice tone="warning" onRetry={() => void periodOverviewQuery.refetch()} isRetrying={periodOverviewQuery.isFetching}>{t('pages.invoices.failed')}</Notice>
            )}
            {!period.period_start || !period.period_end || periodOverviewQuery.isLoading ? (
                <PageSkeleton variant="table" />
            ) : periodOverviewQuery.isError && !periodOverviewQuery.data ? (
                <Notice tone="error" onRetry={() => void periodOverviewQuery.refetch()} isRetrying={periodOverviewQuery.isFetching}>{t('pages.invoices.failed')}</Notice>
            ) : rows.length === 0 && !filtered ? (
                <InvoicesEmptyState canManage={canWriteSelectedCommunity && !!selectedZevId} />
            ) : (
                <>
                    <InvoiceRowToolbar
                        counts={rowCounts}
                        activeFilter={rowFilter}
                        onFilterChange={setRowFilter}
                        searchTerm={searchTerm}
                        onSearchTermChange={setSearchTerm}
                        shown={filtered ? visibleRows.length : null}
                        hasSearchMatches={!!search.text && matchingRows.length > 0}
                        hasBatchActions={showBatchActions}
                    />

                    {/* One announcement for all pending rows. */}
                    <p className="visually-hidden" role="status">
                        {isWaitingForPdfs ? t('pages.invoices.workPending', { count: pendingWorkCount }) : ''}
                    </p>

                    {visibleRows.length > 0 && (
                        <InvoicePeriodRowsTable
                            rows={visibleRows}
                            period={period}
                            getPrimaryRowAction={primaryRowAction}
                            getRowMenuItems={rowMenuItems}
                            getRowWork={getRowWork}
                            repeatedPartyIds={repeatedPartyIds}
                        />
                    )}
                </>
            )}

            {isManagedScope && selectedZevId && period.period_start && period.period_end && periodOverviewQuery.data ? (
                <PeriodCharges
                    zevId={selectedZevId}
                    periodStart={period.period_start}
                    periodEnd={period.period_end}
                    periodLocked={periodHasIssuedInvoice}
                />
            ) : null}

            {historyInvoice && (
                <EmailLogsModal
                    invoiceNumber={historyInvoice.invoice_number}
                    emailLogs={historyInvoice.email_logs ?? []}
                    deliveryLink={<EmailDeliveryLink invoiceId={historyInvoice.id} period={period} />}
                    onClose={() => setHistoryId(null)}
                />
            )}

            <InvoiceDeleteModal
                isOpen={deleteModalInvoiceId !== null}
                isPending={deleteMutation.isPending}
                onCancel={() => setDeleteModalInvoiceId(null)}
                onConfirm={() => {
                    if (!deleteModalInvoiceId) return
                    deleteMutation.mutate(deleteModalInvoiceId, {
                        onSuccess: () => setDeleteModalInvoiceId(null),
                    })
                }}
            />

            <RecordPaymentModal
                isOpen={recordPaymentInvoice !== null}
                isPending={paymentPending}
                outstandingChf={recordPaymentInvoice?.outstanding_chf ?? '0.00'}
                invoiceNumber={recordPaymentInvoice?.invoice_number}
                onClose={() => setRecordPaymentInvoiceId(null)}
                onSubmit={handleRecordPaymentSubmit}
            />
        </div>
    )

    return <ScopeGuard skeleton="tableRows">{content}</ScopeGuard>
}

function EmailDeliveryLink({ invoiceId, period }: {
    invoiceId: string
    period: { period_start: string; period_end: string }
}) {
    const { t } = useTranslation()
    const { search, hash, state } = useLocation()
    const params = new URLSearchParams(search)
    params.set('invoice_id', invoiceId)
    params.set('period_start', period.period_start)
    params.set('period_end', period.period_end)
    return (
        <Link
            className="button button-secondary"
            to={{ pathname: '/billing/emails', search: params.toString(), hash }}
            replace
            state={state}
        >
            {t('pages.invoices.emailLogs.openDelivery')}
        </Link>
    )
}
