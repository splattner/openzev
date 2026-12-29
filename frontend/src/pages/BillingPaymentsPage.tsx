import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faFileImport } from '@fortawesome/free-solid-svg-icons'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ConfirmDialog, consumeReportedError, useConfirmDialog } from '../components/ConfirmDialog'
import { EmptyState } from '../components/EmptyState'
import { Notice } from '../components/Notice'
import { PageState } from '../components/PageState'
import { ScopeGuard } from '../components/ScopeGuard'
import { TablePaginationFooter } from '../components/TablePaginationFooter'
import { formatBankAmount, hasRemainder } from '../features/bankPayments/bankPayments'
import { AssignPaymentDialog } from '../features/bankPayments/AssignPaymentDialog'
import { ImportBankFilesDialog } from '../features/bankPayments/ImportBankFilesDialog'
import { ImportHistory } from '../features/bankPayments/ImportHistory'
import { PaymentRows } from '../features/bankPayments/PaymentRows'
import { useListFocus } from '../features/bankPayments/useListFocus'
import { refreshInvoiceViews } from '../features/invoices/refreshInvoiceViews'
import {
    BANK_PAGE_SIZE, assignBankTransaction, dismissBankTransaction, fetchBankImports, fetchBankTransactions, type PaymentOrder,
} from '../lib/api/bankPayments'
import { formatApiError } from '../lib/api/errors'
import { queryKeys } from '../lib/api/queryKeys'
import { useAuth } from '../lib/auth'
import { useCommunityAccess } from '../lib/communityAccess'
import { useManagedZev } from '../lib/managedZev'
import { formatChf } from '../lib/numbers'
import { useToast } from '../lib/toast'
import { useWriteScope } from '../lib/useWriteScope'
import type { BankTransaction, BankTransactionStatus } from '../types/api'

const STATUSES: BankTransactionStatus[] = ['open', 'booked', 'reversed', 'dismissed']

/** Payments from the bank's camt.054 files; the ones the import could not place come first. */
export function BillingPaymentsPage() {
    const { user } = useAuth()
    const { selectedZevId } = useManagedZev()
    return (
        <ScopeGuard skeleton="tableRows">
            <BillingPaymentsContent key={`${user?.id}:${selectedZevId}`} zevId={selectedZevId} accountId={user?.id} />
        </ScopeGuard>
    )
}

function BillingPaymentsContent({ zevId, accountId }: { zevId: string; accountId?: number }) {
    const { t } = useTranslation()
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { canWriteSelectedCommunity: canWrite } = useCommunityAccess()
    const { scope, isCurrent, assertWritable } = useWriteScope({ selectedZevId: zevId, accountId, canWrite }, t('common.error'))
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()
    const [status, setStatus] = useState<BankTransactionStatus>('open')
    const [page, setPage] = useState(0)
    const [historyPage, setHistoryPage] = useState(0)
    const [ordering, setOrdering] = useState<PaymentOrder>()
    const [importing, setImporting] = useState(false)
    const [assigning, setAssigning] = useState<BankTransaction | null>(null)
    const note = useRef('')

    const importsQuery = useQuery({
        queryKey: queryKeys.bankPayments.imports(zevId, historyPage + 1),
        queryFn: () => fetchBankImports(zevId, historyPage + 1),
        placeholderData: keepPreviousData,
        enabled: !!zevId,
    })
    const paymentsQuery = useQuery({
        queryKey: queryKeys.bankPayments.transactions(zevId, status, page + 1, ordering),
        queryFn: () => fetchBankTransactions(zevId, status, page + 1, ordering),
        // Keep the sort control mounted across requests, never the previous rows or actions.
        placeholderData: previous => previous?.results[0]?.status === status ? previous : undefined,
        enabled: !!zevId,
    })
    const payments = paymentsQuery.data?.results ?? []
    const imports = importsQuery.data?.results ?? []
    const { list, expectRemoval } = useListFocus<HTMLElement>(paymentsQuery.data)

    const afterRemoval = () => {
        expectRemoval()
        if (payments.length === 1 && page > 0) setPage(page - 1)
    }
    const refresh = () => {
        void queryClient.invalidateQueries({ queryKey: queryKeys.bankPayments.all })
        void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.detailRoot })
        refreshInvoiceViews(queryClient)
    }

    const assign = useMutation({
        networkMode: 'always', retry: false,
        mutationFn: ({ payment, values, submitted }: {
            payment: BankTransaction; values: { invoice: string; amount_chf: string }; submitted: typeof scope
        }) => {
            assertWritable(submitted)
            return assignBankTransaction(payment.id, { ...values, expected_remaining: payment.remaining })
        },
        onSuccess: (updated, { submitted }) => {
            refresh()
            if (!isCurrent(submitted)) return
            if (updated.status !== 'open') afterRemoval()
            setAssigning(null)
            pushToast(Number(updated.remaining) > 0
                ? t('pages.bankPayments.assign.partlyDone', { amount: formatChf(updated.remaining) })
                : t('pages.bankPayments.assign.done'), 'success')
        },
        onError: (error, { submitted }) => {
            refresh()
            if (isCurrent(submitted)) pushToast(formatApiError(error, t('pages.invoiceDetail.payments.recordUnconfirmed')), 'error')
        },
    })
    const dismiss = useMutation({
        mutationFn: ({ payment, text, submitted }: { payment: BankTransaction; text: string; submitted: typeof scope }) => {
            assertWritable(submitted)
            return dismissBankTransaction(payment.id, text, payment.remaining)
        },
        onSuccess: (_, { submitted }) => {
            refresh()
            if (!isCurrent(submitted)) return
            afterRemoval()
            pushToast(t('pages.bankPayments.dismiss.done'), 'success')
        },
        onError: (error, { submitted }) => {
            refresh()
            if (isCurrent(submitted)) pushToast(formatApiError(error, t('common.error')), 'error')
        },
    })
    const askDismiss = (payment: BankTransaction) => {
        note.current = ''
        const rest = hasRemainder(payment)
        const amount = formatBankAmount(payment.remaining, payment.currency)
        confirm({
            title: rest ? t('pages.bankPayments.dismiss.titleRest', { amount }) : t('pages.bankPayments.dismiss.title'),
            message: rest || payment.payments.length > 0
                ? t('pages.bankPayments.dismiss.messageRest')
                : t('pages.bankPayments.dismiss.message'),
            confirmText: rest ? t('pages.bankPayments.dismiss.rest') : t('pages.bankPayments.dismiss.action'),
            isDangerous: true,
            children: (
                <label className="grid-span-full">
                    <span>{t('pages.bankPayments.dismiss.note')}</span>
                    <input type="text" maxLength={500} placeholder={t('pages.bankPayments.dismiss.notePlaceholder')}
                        onChange={(event) => { note.current = event.target.value }} />
                </label>
            ),
            onConfirm: () => consumeReportedError(dismiss.mutateAsync({ payment, text: note.current.trim(), submitted: scope })),
        })
    }

    const showHelp = canWrite && status === 'open' && importsQuery.data?.count === 0 && paymentsQuery.data?.count === 0

    return (
        <div className="page-stack">
            <section className="filter-bar payment-filter">
                <div className="filter-bar-fields">
                    <label>
                        <span>{t('pages.bankPayments.filter')}</span>
                        <select value={status} onChange={(event) => {
                            setPage(0)
                            setStatus(event.target.value as BankTransactionStatus)
                        }}>
                            {STATUSES.map((value) => (
                                <option key={value} value={value}>{t(`pages.bankPayments.status.${value}`)}</option>
                            ))}
                        </select>
                    </label>
                </div>
                {canWrite && (
                    <button type="button" className="button button-primary" onClick={() => setImporting(true)}>
                        <FontAwesomeIcon icon={faFileImport} fixedWidth />
                        {t('pages.bankPayments.import.title')}
                    </button>
                )}
            </section>
            <section ref={list} tabIndex={-1} aria-label={t(`pages.bankPayments.status.${status}`)}>
                <PageState
                    isLoading={paymentsQuery.isLoading}
                    isError={paymentsQuery.isError && !paymentsQuery.data}
                    skeleton="tableRows"
                    error={t('pages.bankPayments.failed')}
                    onRetry={() => page > 0 ? setPage(0) : void paymentsQuery.refetch()}
                    isRetrying={paymentsQuery.isFetching}
                >
                    {showHelp ? (
                        <EmptyState titleKey="pages.bankPayments.never.title" descriptionKey="pages.bankPayments.never.description" />
                    ) : payments.length === 0 ? (
                        <EmptyState titleKey={status === 'open' ? 'pages.bankPayments.nothingOpen' : 'pages.bankPayments.noMatches'} />
                    ) : (
                        <>
                            <PaymentRows payments={paymentsQuery.isPlaceholderData ? [] : payments}
                                canWrite={canWrite} onAssign={setAssigning} onDismiss={askDismiss}
                                ordering={ordering} count={paymentsQuery.data?.count ?? 0}
                                onOrder={value => {
                                    // An error or an empty response can remove the focused control.
                                    expectRemoval()
                                    setPage(0)
                                    setOrdering(value)
                                }} />
                            <TablePaginationFooter pageIndex={page} pageSize={BANK_PAGE_SIZE} rowCount={paymentsQuery.data?.count ?? 0}
                                loading={paymentsQuery.isFetching} onPageChange={setPage} />
                        </>
                    )}
                </PageState>
            </section>
            {importsQuery.isError && (
                <Notice tone="error" onRetry={() => void importsQuery.refetch()} isRetrying={importsQuery.isFetching}>
                    {t('pages.bankPayments.history.failed')}
                </Notice>
            )}
            {imports.length > 0 && (
                <ImportHistory imports={imports} page={historyPage} count={importsQuery.data?.count ?? 0}
                    loading={importsQuery.isFetching} onPage={setHistoryPage} />
            )}
            {importing && (
                <ImportBankFilesDialog
                    zevId={zevId}
                    assertWritable={() => assertWritable(scope)}
                    onImported={() => {
                        setPage(0)
                        setHistoryPage(0)
                        refresh()
                    }}
                    onClose={() => setImporting(false)}
                />
            )}
            {assigning && (
                <AssignPaymentDialog
                    payment={assigning}
                    isPending={assign.isPending}
                    onClose={() => setAssigning(null)}
                    onSubmit={(values) => consumeReportedError(assign.mutateAsync({ payment: assigning, values, submitted: scope }))}
                />
            )}
            {dialog && <ConfirmDialog {...dialog} isLoading={dialogLoading} onConfirm={handleConfirm} onCancel={handleCancel} />}
        </div>
    )
}
