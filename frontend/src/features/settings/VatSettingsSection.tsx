import { IconActionButton } from '../../components/IconActionButton'
import { SortableHeader, useTableSorting } from '../../components/tableSorting'
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faPen, faPlus, faTrash } from '@fortawesome/free-solid-svg-icons'
import { createVatRate, deleteVatRate, fetchVatRates, updateVatRate } from '../../lib/api/auth'
import { formatApiError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { useTranslation } from 'react-i18next'
import { CivilDateInput } from '../../components/CivilDateInput'
import { useToast } from '../../lib/toast'
import { ConfirmDialog, useConfirmDialog } from '../../components/ConfirmDialog'
import { FormFieldError } from '../../components/FormFieldError'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { useFormErrors } from '../../components/useFormErrors'
import { todayBusinessIso } from '../../lib/dates'
import { formatPercent } from '../../lib/numbers'
import type { VatRate, VatRateInput } from '../../types/api'
import { EmptyState } from '../../components/EmptyState'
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

// Stable input for table sorting while the rates are loading.
const EMPTY_VAT_RATES: VatRate[] = []

export function VatSettingsSection() {
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { settings } = useAppSettings()
    const { t } = useTranslation()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()
    const [form, setForm] = useState<VatRateFormState>(() => makeDefaultForm())
    const [target, setTarget] = useState<VatRate | null | undefined>(undefined)

    const vatRatesQuery = useQuery({
        queryKey: queryKeys.auth.vatRates(),
        queryFn: fetchVatRates,
    })

    const vatRates = vatRatesQuery.data ?? EMPTY_VAT_RATES
    const today = todayBusinessIso()

    const activeRateId = vatRates.find((rate) => rate.valid_from <= today && (!rate.valid_to || rate.valid_to >= today))?.id

    const formErrors = useFormErrors()
    const saveMutation = useMutation({
        mutationFn: ({ id, payload }: { id?: number; payload: VatRateInput }) => {
            if (id) return updateVatRate(id, payload)
            return createVatRate(payload)
        },
        onSuccess: (_, variables) => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.vatRates() })
            setTarget(undefined)
            pushToast(variables.id ? t('adminVatSettings.messages.updated') : t('adminVatSettings.messages.created'), 'success')
        },
        onError: (error) => formErrors.showApiError(error, t('adminVatSettings.messages.saveFailed'), ['rate', 'valid_from', 'valid_to']),
    })


    const deleteMutation = useMutation({
        mutationFn: deleteVatRate,
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.vatRates() })
            pushToast(t('adminVatSettings.messages.deleted'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error, t('adminVatSettings.messages.deleteFailed')), 'error'),
    })

    function openForm(rate: VatRate | null) {
        formErrors.reset()
        setForm(rate ? {
            rate_percent: (Number(rate.rate) * 100).toFixed(4).replace(/\.?0+$/, ''),
            valid_from: rate.valid_from,
            valid_to: rate.valid_to ?? null,
        } : makeDefaultForm())
        setTarget(rate)
    }

    function closeForm() {
        setTarget(undefined)
    }

    function submit(element: HTMLFormElement) {
        if (saveMutation.isPending || target === undefined) return
        formErrors.reset()
        const percentage = Number(form.rate_percent)
        const fields: Record<string, string> = {}
        if (!form.rate_percent.trim() || !Number.isFinite(percentage) || percentage < 0 || percentage > 100) {
            fields.rate = t('adminVatSettings.messages.invalidRate')
        }
        const input = element.elements.namedItem('rate')
        if (!fields.rate && input instanceof HTMLInputElement && input.validity.stepMismatch) {
            fields.rate = t('adminVatSettings.messages.ratePrecision')
        }
        if (!form.valid_from) fields.valid_from = t('adminVatSettings.messages.missingValidFrom')
        if (Object.keys(fields).length) {
            formErrors.setFieldErrors(fields)
            return
        }
        saveMutation.mutate({
            id: target?.id,
            payload: {
                rate: (percentage / 100).toFixed(4),
                valid_from: form.valid_from,
                valid_to: form.valid_to || null,
            },
        })
    }

    const rateHintId = `${formErrors.formId}-rate-hint`
    const rateField = formErrors.field('rate', rateHintId)
    const fromField = formErrors.field('valid_from')
    const toField = formErrors.field('valid_to')

    const sorting = useTableSorting(vatRates, {
        rate: row => Number(row.rate),
        validFrom: row => row.valid_from,
        validTo: row => row.valid_to,
    })
    return (
        <div className="page-stack">
            <section className="page-stack">
                <div className="actions-row actions-row-between actions-row-wrap">
                    <h3 className="m-0">{t('adminVatSettings.listTitle')}</h3>
                    <button className="button button-primary" type="button" onClick={() => openForm(null)}>
                        <FontAwesomeIcon icon={faPlus} fixedWidth />
                        {t('adminVatSettings.createTitle')}
                    </button>
                </div>
                {vatRatesQuery.isError && vatRatesQuery.data && (
                    <Notice tone="warning" onRetry={() => void vatRatesQuery.refetch()} isRetrying={vatRatesQuery.isFetching}>
                        {t('common.refreshError')}
                    </Notice>
                )}
                {vatRatesQuery.isSuccess && vatRates.length > 0 && activeRateId === undefined && (
                    <p className="muted m-0">{t('adminVatSettings.noRateToday')}</p>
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
                                        const displayRate = formatPercent(percentage, { minDecimals: 2 })
                                        const validFrom = formatShortDate(rate.valid_from, settings)
                                        const description = `${displayRate} · ${validFrom}`
                                        return (
                                            <tr key={rate.id}>
                                                <td>
                                                    {displayRate}
                                                    {rate.id === activeRateId && <small className="muted">{' '}{t('adminVatSettings.validToday')}</small>}
                                                </td>
                                                <td>{validFrom}</td>
                                                <td>{rate.valid_to ? formatShortDate(rate.valid_to, settings) : t('adminVatSettings.table.openEnded')}</td>
                                                <td className="actions-cell">
                                                    <div className="actions-cell-content">
                                                        <IconActionButton
                                                            label={t('common.editNamed', { name: description })}
                                                            onClick={() => openForm(rate)}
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

            <FormModal
                isOpen={target !== undefined}
                title={t(target ? 'adminVatSettings.editTitle' : 'adminVatSettings.createTitle')}
                onClose={closeForm}
                size="xs"
                saving={saveMutation.isPending}
            >
                <form id={formErrors.formId} className="page-stack" noValidate onSubmit={(event) => {
                    event.preventDefault()
                    submit(event.currentTarget)
                }}>
                    <fieldset className="form-grid" disabled={saveMutation.isPending}>
                        <label className="grid-span-full">
                            <span>{t('adminVatSettings.form.rate')}</span>
                            <input
                                name="rate"
                                type="number"
                                min="0"
                                max="100"
                                step="0.0001"
                                required
                                value={form.rate_percent}
                                onChange={(event) => {
                                    setForm({ ...form, rate_percent: event.target.value })
                                    formErrors.clearField('rate')
                                }}
                                {...rateField.controlProps}
                            />
                            <small id={rateHintId} className="muted">{t('adminVatSettings.form.rateHint')}</small>
                            <FormFieldError {...rateField} />
                        </label>
                        <label className="grid-span-full">
                            <span>{t('adminVatSettings.form.validFrom')}</span>
                            <CivilDateInput
                                ariaLabel={t('adminVatSettings.form.validFrom')}
                                value={form.valid_from || null}
                                onChange={(iso) => {
                                    setForm({ ...form, valid_from: iso ?? '' })
                                    formErrors.clearField('valid_from')
                                }}
                                disabled={saveMutation.isPending}
                                error={fromField.error}
                                errorId={fromField.errorId}
                                announceError={false}
                            />
                            <small className="muted">{t('adminVatSettings.form.validFromHint')}</small>
                        </label>
                        <label className="grid-span-full">
                            <span>{t('adminVatSettings.form.validTo')}</span>
                            <CivilDateInput
                                ariaLabel={t('adminVatSettings.form.validTo')}
                                value={form.valid_to || null}
                                onChange={(iso) => {
                                    setForm({ ...form, valid_to: iso })
                                    formErrors.clearField('valid_to')
                                }}
                                disabled={saveMutation.isPending}
                                error={toField.error}
                                errorId={toField.errorId}
                                announceError={false}
                            />
                            <small className="muted">{t('adminVatSettings.form.validToHint')}</small>
                        </label>
                    </fieldset>
                    {formErrors.message && <Notice tone="error">{formErrors.message}</Notice>}
                    <FormModalFooter
                        onCancel={closeForm}
                        isPending={saveMutation.isPending}
                        submitLabel={t(target ? 'adminVatSettings.actions.update' : 'adminVatSettings.actions.create')}
                    />
                </form>
            </FormModal>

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
