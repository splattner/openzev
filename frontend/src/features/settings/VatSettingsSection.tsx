import { IconActionButton } from '../../components/IconActionButton'
import { SortableHeader, useTableSorting } from '../../components/tableSorting'
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faCheck, faPen, faPlus, faTrash, faXmark } from '@fortawesome/free-solid-svg-icons'
import { createVatRate, deleteVatRate, fetchVatRates, updateVatRate } from '../../lib/api/auth'
import { formatApiError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { useTranslation } from 'react-i18next'
import { CivilDateInput } from '../../components/CivilDateInput'
import { useToast } from '../../lib/toast'
import { ConfirmDialog, useConfirmDialog } from '../../components/ConfirmDialog'
import { StatCard } from '../../components/StatCard'
import { todayBusinessIso } from '../../lib/dates'
import type { VatRate, VatRateInput } from '../../types/api'
import { EmptyState } from '../../components/EmptyState'
import { Notice } from '../../components/Notice'
import { PageSkeleton } from '../../components/PageSkeleton'

type VatRateFormState = {
    rate_percent: string
    valid_from: string
    valid_to?: string | null
}

const makeDefaultForm = (): VatRateFormState => ({
    rate_percent: '8.1',
    valid_from: todayBusinessIso(),
    valid_to: null,
})

// Stable empty array so the useMemo calls below keep consistent dependency references.
const EMPTY_VAT_RATES: VatRate[] = []

export function VatSettingsSection() {
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { settings } = useAppSettings()
    const { t } = useTranslation()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()
    const [form, setForm] = useState<VatRateFormState>(() => makeDefaultForm())
    const [editingId, setEditingId] = useState<number | null>(null)

    const vatRatesQuery = useQuery({
        queryKey: queryKeys.auth.vatRates(),
        queryFn: fetchVatRates,
    })

    const vatRates = vatRatesQuery.data ?? EMPTY_VAT_RATES
    const today = todayBusinessIso()

    const activeVatRate = useMemo(
        () => vatRates.find((rate) => rate.valid_from <= today && (!rate.valid_to || rate.valid_to >= today)) ?? null,
        [today, vatRates],
    )

    const saveMutation = useMutation({
        mutationFn: ({ id, payload }: { id?: number; payload: VatRateInput }) => {
            if (id) return updateVatRate(id, payload)
            return createVatRate(payload)
        },
        onSuccess: (_, variables) => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.vatRates() })
            setForm(makeDefaultForm())
            setEditingId(null)
            pushToast(variables.id ? t('adminVatSettings.messages.updated') : t('adminVatSettings.messages.created'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error, t('adminVatSettings.messages.saveFailed')), 'error'),
    })

    const deleteMutation = useMutation({
        mutationFn: deleteVatRate,
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.vatRates() })
            pushToast(t('adminVatSettings.messages.deleted'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error, t('adminVatSettings.messages.deleteFailed')), 'error'),
    })

    function resetForm() {
        setForm(makeDefaultForm())
        setEditingId(null)
    }

    function toVatPayload(values: VatRateFormState): VatRateInput | null {
        const percentage = Number(values.rate_percent)
        if (!Number.isFinite(percentage) || percentage < 0 || percentage > 100) {
            pushToast(t('adminVatSettings.messages.invalidRate'), 'error')
            return null
        }
        if (!values.valid_from) {
            pushToast(t('adminVatSettings.messages.missingValidFrom'), 'error')
            return null
        }
        return {
            rate: (percentage / 100).toFixed(4),
            valid_from: values.valid_from,
            valid_to: values.valid_to || null,
        }
    }

    const sorting = useTableSorting(vatRates, {
        rate: row => Number(row.rate),
        validFrom: row => row.valid_from,
        validTo: row => row.valid_to,
    })
    return (
        <div className="page-stack">
            {vatRatesQuery.data && (
                <section className="stat-grid">
                    <StatCard
                        label={t('adminVatSettings.stats.active')}
                        value={activeVatRate ? (Number(activeVatRate.rate) * 100).toFixed(2) : t('adminVatSettings.stats.none')}
                        unit={activeVatRate ? '%' : undefined}
                    />
                </section>
            )}

            <section className="card page-stack">
                <h3 className="mt-0">{editingId ? t('adminVatSettings.editTitle') : t('adminVatSettings.createTitle')}</h3>
                <form
                    className="page-stack"
                    onSubmit={(event) => {
                        event.preventDefault()
                        const payload = toVatPayload(form)
                        if (!payload) return
                        saveMutation.mutate({ id: editingId ?? undefined, payload })
                    }}
                >
                    <div className="form-grid form-grid--fit">
                        <label>
                            <span>{t('adminVatSettings.form.rate')}</span>
                            <input
                                type="number"
                                min="0"
                                max="100"
                                step="0.0001"
                                value={form.rate_percent}
                                onChange={(event) => setForm((prev) => ({ ...prev, rate_percent: event.target.value }))}
                                placeholder="8.1"
                                required
                            />
                            <small className="muted">{t('adminVatSettings.form.rateHint')}</small>
                        </label>
                        <label>
                            <span>{t('adminVatSettings.form.validFrom')}</span>
                            <CivilDateInput
                                value={form.valid_from || null}
                                onChange={(iso) => setForm((prev) => ({ ...prev, valid_from: iso ?? '' }))}
                            />
                            <small className="muted">{t('adminVatSettings.form.validFromHint')}</small>
                        </label>
                        <label>
                            <span>{t('adminVatSettings.form.validTo')}</span>
                            <CivilDateInput
                                value={form.valid_to || null}
                                onChange={(iso) => setForm((prev) => ({ ...prev, valid_to: iso }))}
                            />
                            <small className="muted">{t('adminVatSettings.form.validToHint')}</small>
                        </label>
                    </div>

                    <div className="actions-row actions-row-wrap">
                        <button className="button button-primary" type="submit" disabled={saveMutation.isPending}>
                            <FontAwesomeIcon icon={editingId ? faCheck : faPlus} fixedWidth />
                            {saveMutation.isPending ? t('common.saving') : editingId ? t('adminVatSettings.actions.update') : t('adminVatSettings.actions.create')}
                        </button>
                        {editingId && (
                            <button className="button button-secondary" type="button" onClick={resetForm}>
                                <FontAwesomeIcon icon={faXmark} fixedWidth />
                                {t('adminVatSettings.actions.cancelEdit')}
                            </button>
                        )}
                    </div>
                </form>
            </section>

            <section className="page-stack">
                <h3 className="mt-0">{t('adminVatSettings.listTitle')}</h3>
                {vatRatesQuery.isError && vatRatesQuery.data && (
                    <Notice tone="warning" onRetry={() => void vatRatesQuery.refetch()} isRetrying={vatRatesQuery.isFetching}>
                        {t('common.refreshError')}
                    </Notice>
                )}
                {vatRatesQuery.isLoading ? (
                    <PageSkeleton variant="table" />
                ) : vatRatesQuery.isError && !vatRatesQuery.data ? (
                    <Notice tone="error" onRetry={() => void vatRatesQuery.refetch()} isRetrying={vatRatesQuery.isFetching}>
                        {t('adminVatSettings.loadError')}
                    </Notice>
                ) : vatRates.length === 0 ? (
                    <EmptyState titleKey="adminVatSettings.emptyTitle" descriptionKey="adminVatSettings.emptyDescription" />
                ) : (
                    <div className="table-card">
                        <div className="table-scroll">
                            <table className="data-table">
                                <thead>
                                    <tr>
                                        <SortableHeader {...sorting.header('rate')}>{t('adminVatSettings.table.rate')}</SortableHeader>
                                        <SortableHeader {...sorting.header('validFrom')}>{t('adminVatSettings.table.validFrom')}</SortableHeader>
                                        <SortableHeader {...sorting.header('validTo')}>{t('adminVatSettings.table.validTo')}</SortableHeader>
                                        <th>{t('common.actions')}</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {sorting.rows.map((rate) => {
                                        const percentage = Number(rate.rate) * 100
                                        const displayRate = percentage.toFixed(2)
                                        const validFrom = formatShortDate(rate.valid_from, settings)
                                        const description = `${displayRate}% · ${validFrom}`
                                        return (
                                            <tr key={rate.id}>
                                                <td>{displayRate}%</td>
                                                <td>{validFrom}</td>
                                                <td>{rate.valid_to ? formatShortDate(rate.valid_to, settings) : t('adminVatSettings.table.openEnded')}</td>
                                                <td className="actions-cell">
                                                    <div className="actions-cell-content">
                                                        <IconActionButton
                                                            label={t('common.editNamed', { name: description })}
                                                            onClick={() => {
                                                                setEditingId(rate.id)
                                                                setForm({
                                                                    rate_percent: percentage.toFixed(4).replace(/\.?0+$/, ''),
                                                                    valid_from: rate.valid_from,
                                                                    valid_to: rate.valid_to ?? null,
                                                                })
                                                            }}
                                                        >
                                                            <FontAwesomeIcon icon={faPen} fixedWidth />
                                                        </IconActionButton>
                                                        <IconActionButton
                                                            label={t('common.deleteNamed', { name: description })} danger
                                                            disabled={deleteMutation.isPending || dialogLoading}
                                                            onClick={() => confirm({
                                                                title: t('adminVatSettings.deleteTitle'),
                                                                message: t('adminVatSettings.deleteMessage', { rate: displayRate }),
                                                                confirmText: t('common.delete'),
                                                                cancelText: t('common.cancel'),
                                                                isDangerous: true,
                                                                onConfirm: () => deleteMutation.mutate(rate.id),
                                                            })}
                                                        >
                                                            <FontAwesomeIcon icon={faTrash} fixedWidth />
                                                        </IconActionButton>
                                                    </div>
                                                </td>
                                            </tr>
                                        )
                                    })}
                                </tbody>
                            </table>
                        </div>
                    </div>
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
