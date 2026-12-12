import { useCallback, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { faTrash } from '@fortawesome/free-solid-svg-icons'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import type { ColumnDef, ColumnFiltersState } from '../components/DataTable'
import { Badge } from '../components/Badge'
import { ConfirmDialog, consumeReportedError, useConfirmDialog } from '../components/ConfirmDialog'
import { DataTable } from '../components/DataTable'
import { EmptyState } from '../components/EmptyState'
import { Notice } from '../components/Notice'
import { PageSkeleton } from '../components/PageSkeleton'
import { Toolbar } from '../components/Toolbar'
import { formatShortDate, useAppSettings } from '../lib/appSettings'
import { deleteInvoice, fetchInvoices } from '../lib/api/invoices'
import { formatApiError } from '../lib/api/errors'
import { queryKeys } from '../lib/api/queryKeys'
import { useToast } from '../lib/toast'
import { IconActionButton } from '../components/IconActionButton'
import { InvoiceAmount, InvoiceLink, InvoiceStatusBadge } from '../components/InvoicePresentation'
import type { Invoice } from '../types/api'
import { isAllowed } from '../features/invoices/invoiceStatus'
import { refreshAfterInvoiceDelete } from '../features/invoices/refreshInvoiceViews'

// Stable empty array so the useMemo below keeps a consistent dependency reference.
const EMPTY_INVOICES: Invoice[] = []

function invoiceLabel(invoice: Invoice) {
    return [invoice.invoice_number, invoice.zev_name].filter(Boolean).join(' · ')
}

export function AdminInvoicesContent() {
    const { t } = useTranslation()
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { settings } = useAppSettings()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()

    const invoicesQuery = useQuery({
        queryKey: queryKeys.invoices.list(),
        queryFn: () => fetchInvoices(),
    })

    const deleteMutation = useMutation({
        mutationFn: (id: string) => deleteInvoice(id),
        onSuccess: (_data, id) => {
            refreshAfterInvoiceDelete(queryClient, id)
            pushToast(t('adminInvoices.deleted'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error), 'error'),
    })

    const deleteInvoiceAsync = deleteMutation.mutateAsync
    const handleDelete = useCallback((invoice: Invoice) => {
        confirm({
            title: t('adminInvoices.confirmDeleteTitle'),
            message: t('adminInvoices.confirmDeleteMessage', {
                number: invoiceLabel(invoice),
                participant: invoice.participant_name,
            }),
            isDangerous: true,
            onConfirm: () => consumeReportedError(deleteInvoiceAsync(invoice.id)),
        })
    }, [confirm, deleteInvoiceAsync, t])

    const invoices = invoicesQuery.data ?? EMPTY_INVOICES

    const rows = useMemo(
        () =>
            invoices.map((inv) => ({
                ...inv,
                period_display: `${formatShortDate(inv.period_start, settings)} - ${formatShortDate(inv.period_end, settings)}`,
                period_sort: `${inv.period_start}|${inv.period_end}`,
                total_value: Number.parseFloat(inv.total_chf),
            })),
        [invoices, settings],
    )

    const [search, setSearch] = useState('')
    const [columnFilters, setColumnFilters] = useState<ColumnFiltersState>([])

    const filteredRows = useMemo(() => {
        const q = search.trim().toLowerCase()
        if (!q) return rows
        return rows.filter((row) =>
            row.invoice_number.toLowerCase().includes(q)
            || row.zev_name.toLowerCase().includes(q)
            || row.participant_name.toLowerCase().includes(q)
            || row.period_display.toLowerCase().includes(q)
            || row.status.toLowerCase().includes(q),
        )
    }, [rows, search])

    const columns = useMemo<ColumnDef<(typeof rows)[number], unknown>[]>(
        () => [
            {
                accessorKey: 'invoice_number',
                header: t('adminInvoices.number'),
                cell: (ctx) => <InvoiceLink invoice={ctx.row.original} from="/admin/invoices"><code>{ctx.getValue<string>()}</code></InvoiceLink>,
            },
            {
                accessorKey: 'zev_name',
                header: t('adminInvoices.zev'),
            },
            {
                accessorKey: 'participant_name',
                header: t('adminInvoices.participant'),
            },
            {
                accessorKey: 'period_sort',
                header: t('adminInvoices.period'),
                cell: (ctx) => ctx.row.original.period_display,
            },
            {
                accessorKey: 'total_value',
                header: t('adminInvoices.total'),
                meta: { numeric: true },
                cell: (ctx) => <InvoiceAmount value={ctx.row.original.total_chf} currency={false} />,
            },
            {
                accessorKey: 'status',
                header: t('adminInvoices.status'),
                filterFn: 'equalsString',
                cell: (ctx) => {
                    const status = String(ctx.getValue() ?? '')
                    const invoice = ctx.row.original
                    return (
                        <span className="actions-row actions-row-wrap">
                            <InvoiceStatusBadge status={status} paidChf={invoice.paid_chf} />
                            {invoice.needs_data_review && (
                                <Badge
                                    tone="warning"
                                    title={t('pages.invoices.dataReview.genericNotice', { count: invoice.open_data_impact_count ?? 0 })}
                                >
                                    {t('pages.invoices.dataReview.badge')}
                                </Badge>
                            )}
                        </span>
                    )
                },
            },
            {
                id: 'actions',
                header: '',
                enableSorting: false,
                cell: (ctx) => isAllowed(ctx.row.original, 'delete') ? (
                    <IconActionButton
                        label={t('common.deleteNamed', { name: invoiceLabel(ctx.row.original) })}
                        onClick={() => handleDelete(ctx.row.original)}
                        disabled={deleteMutation.isPending}
                        danger
                    >
                        <FontAwesomeIcon icon={faTrash} fixedWidth />
                    </IconActionButton>
                ) : null,
            },
        ],
        [t, handleDelete, deleteMutation.isPending],
    )

    if (invoicesQuery.isError && !invoicesQuery.data) {
        return (
            <Notice tone="error" onRetry={() => void invoicesQuery.refetch()} isRetrying={invoicesQuery.isFetching}>
                {t('adminInvoices.loadError')}
            </Notice>
        )
    }
    if (invoicesQuery.isLoading) return <PageSkeleton variant="table" />
    if (invoicesQuery.isSuccess && invoices.length === 0) {
        return <EmptyState titleKey="adminInvoices.empty" descriptionKey="adminInvoices.emptyDescription" />
    }

    return (
        <div className="page-stack">
            {invoicesQuery.isError && (
                <Notice tone="warning" onRetry={() => void invoicesQuery.refetch()} isRetrying={invoicesQuery.isFetching}>
                    {t('common.refreshError')}
                </Notice>
            )}
            {invoices.length > 0 && (
                <section className="page-toolbar">
                    <Toolbar>
                        <div className="list-filters">
                            <input
                                type="search"
                                placeholder={t('adminInvoices.quickFilterPlaceholder')}
                                aria-label={t('adminInvoices.quickFilterPlaceholder')}
                                value={search}
                                onChange={(e) => setSearch(e.target.value)}
                            />
                            <select
                                aria-label={t('adminInvoices.status')}
                                value={String(columnFilters.find((f) => f.id === 'status')?.value ?? '')}
                                onChange={(e) =>
                                    setColumnFilters(
                                        e.target.value
                                            ? [{ id: 'status', value: e.target.value }]
                                            : [],
                                    )
                                }
                            >
                                <option value="">{t('adminInvoices.allStatuses')}</option>
                                {(['draft', 'approved', 'sent', 'paid', 'cancelled'] as const).map((value) => (
                                    <option key={value} value={value}>{t(`invoice.status.${value}`)}</option>
                                ))}
                            </select>
                        </div>
                    </Toolbar>
                </section>
            )}
            <section className="card">
                {invoices.length > 0 && (
                    <DataTable
                        data={filteredRows}
                        columns={columns}
                        getRowId={(row) => row.id}
                        initialSorting={[{ id: 'period_sort', desc: true }]}
                        columnFilters={columnFilters}
                        onColumnFiltersChange={setColumnFilters}
                        emptyMessage={t('adminInvoices.noFilteredResults')}
                    />
                )}
            </section>
            {dialog && (
                <ConfirmDialog
                    {...dialog}
                    isLoading={dialogLoading}
                    onConfirm={handleConfirm}
                    onCancel={handleCancel}
                />
            )}
        </div>
    )
}
