import { IconActionButton } from '../components/IconActionButton'
import { SortableHeader, useTableSorting } from '../components/tableSorting'
import { onlineManager, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import {
    faArrowLeft,
    faArrowRight,
    faBan,
    faCheck,
    faPen,
    faPlay,
    faPlus,
    faSkullCrossbones,
    faTrash,
    faUpload,
    faXmark,
} from '@fortawesome/free-solid-svg-icons'
import { useManagedZev } from '../lib/managedZev'
import { useToast } from '../lib/toast'
import { ConfirmDialog, consumeReportedError, useConfirmDialog } from '../components/ConfirmDialog'
import { CopyButton } from '../components/CopyButton'
import { SecretReveal } from '../components/SecretReveal'
import { ZevEmailTemplateFields } from '../components/ZevEmailTemplateFields'
import { ZevGeneralSettingsFields } from '../components/ZevGeneralSettingsFields'
import { accountDisplayName } from '../features/accounts/accountList'
import { ZevImportModal } from '../features/zev/ZevImportModal'
import { formatShortDate, useAppSettings } from '../lib/appSettings'
import { useAuth } from '../lib/auth'
import { FormModal } from '../components/FormModal'
import { fetchUsers } from '../lib/api/auth'
import { createZevWithOwner, disableZev, enableZev, fetchZevs, purgeZev, updateZev } from '../lib/api/zev'
import { apiErrorPayload, formatApiError, formatApiErrorRest } from '../lib/api/errors'
import { queryKeys } from '../lib/api/queryKeys'
import { EmptyState } from '../components/EmptyState'
import { PageSkeleton } from '../components/PageSkeleton'
import { useTranslation } from 'react-i18next'
import { Badge } from '../components/Badge'
import { todayBusinessIso } from '../lib/dates'
import { isValidIban, normalizeIban } from '../lib/iban'
import { cacheSavedZev, changedZevFields, focusZevField, getDefaultZevForm, mapZevToForm, parseZevFieldErrors, validateZevForm } from '../lib/zevForm'
import { BILLING_INTERVAL_OPTIONS, METER_TYPE_OPTIONS, ZEV_TYPE_OPTIONS } from '../lib/options'
import { TITLE_KEYS } from '../lib/participantTitle'
import type { OwnerMeteringPointInput, Zev, ZevInput, ZevWizardInput, ZevWizardResult } from '../types/api'
import { GridOperatorField } from '../features/zev/GridOperatorField'
import { GridOperatorSuggestion } from '../features/zev/GridOperatorSuggestion'
import { PageHeader } from '../components/PageHeader'
import { FormFieldError } from '../components/FormFieldError'
import { useFormErrors } from '../components/useFormErrors'
import { Notice, QueryErrorNotice } from '../components/Notice'
import { FormModalCancelButton, FormModalFooter } from '../components/FormModalFooter'
import { IssueLegend, IssueText } from '../components/IssueText'

const defaultCreateForm = (): ZevWizardInput => ({
    name: '',
    start_date: todayBusinessIso(),
    zev_type: 'vzev',
    grid_operator: '',
    billing_interval: 'monthly',
    bank_iban: '',
    bank_name: '',
    owner: {
        title: '',
        first_name: '',
        last_name: '',
        email: '',
        phone: '',
        address_line1: '',
        address_line2: '',
        postal_code: '',
        city: '',
        username: '',
    },
    metering_points: [
        {
            meter_id: '',
            meter_type: 'consumption',
            is_active: true,
            location_description: '',
        },
    ],
})

type WizardStep = 1 | 2 | 3 | 4 | 5

type MeteringPointError = 'missing' | 'duplicate'

let meteringPointKeySeed = 0

// Stable keys preserve edits and focus when a row is deleted.
function createMeteringPointKey(): string {
    meteringPointKeySeed += 1
    return `metering-point-${meteringPointKeySeed}`
}

function getMeteringPointErrors(points: OwnerMeteringPointInput[]): Record<number, MeteringPointError> {
    const errors: Record<number, MeteringPointError> = {}
    const seen = new Set<string>()
    points.forEach((point, index) => {
        const meterId = point.meter_id.trim()
        if (!meterId) {
            errors[index] = 'missing'
        } else if (seen.has(meterId)) {
            errors[index] = 'duplicate'
        }
        seen.add(meterId)
    })
    return errors
}

export function ZevListPage({ embedded = false }: { embedded?: boolean }) {
    const { user } = useAuth()
    const { settings } = useAppSettings()
    const isAdmin = user?.role === 'admin'
    const { t } = useTranslation()
    const navigate = useNavigate()
    const { setSelectedZevId } = useManagedZev()
    const queryClient = useQueryClient()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()
    const { dialog: purgeDialog, confirm: confirmPurge, handleConfirm: handlePurgeConfirm, handleCancel: handlePurgeCancel } = useConfirmDialog()
    const { pushToast } = useToast()

    const { data, isLoading, isError, isFetching, refetch } = useQuery({ queryKey: queryKeys.zev.list(), queryFn: fetchZevs })

    const [editing, setEditing] = useState<Zev | null>(null)
    const [editForm, setEditForm] = useState<ZevInput>(getDefaultZevForm())
    const [createForm, setCreateForm] = useState<ZevWizardInput>(defaultCreateForm)
    const [wizardStep, setWizardStep] = useState<WizardStep>(1)
    const [ownerMode, setOwnerMode] = useState<'new' | 'existing'>('new')
    const [showCreateModal, setShowCreateModal] = useState(false)
    const [showImportModal, setShowImportModal] = useState(false)
    const [editFieldErrors, setEditFieldErrors] = useState<Record<string, string>>({})
    const [editError, setEditError] = useState<string | null>(null)
    const [createError, setCreateError] = useState<string | null>(null)
    const [createdCredentials, setCreatedCredentials] = useState<ZevWizardResult['owner'] | null>(null)
    const usernameLabelId = useId()
    const [createdZevName, setCreatedZevName] = useState<string>('')
    const [meteringPointKeys, setMeteringPointKeys] = useState<string[]>(() => [createMeteringPointKey()])
    const [showMeteringPointErrors, setShowMeteringPointErrors] = useState(false)
    const [focusMeteringPointKey, setFocusMeteringPointKey] = useState<string | null>(null)
    const createSubmittedRef = useRef(false)
    const ownerErrors = useFormErrors()
    const ownerEmailInput = useRef<HTMLInputElement>(null)
    const recipientAddressRequired = Boolean(createForm.bank_iban?.trim())
    const accountsQuery = useQuery({
        queryKey: queryKeys.auth.users(),
        queryFn: fetchUsers,
        enabled: showCreateModal && ownerMode === 'existing',
    })
    // Admins cannot own a ZEV. The server also checks sign-in and invitation status.
    const ownerAccounts = (accountsQuery.data ?? []).filter((account) => account.role !== 'admin')
    const choosingAccount = wizardStep === 2 && ownerMode === 'existing'
    const noAccountToChoose = choosingAccount && !ownerAccounts.length
    const selectedOwnerAccount = ownerAccounts.find((account) => account.id === createForm.owner.account)
    const ownerName = ownerMode === 'existing' && selectedOwnerAccount
        ? accountDisplayName(selectedOwnerAccount)
        : `${createForm.owner.first_name} ${createForm.owner.last_name}`
    const ownerEmail = ownerMode === 'existing' && selectedOwnerAccount ? selectedOwnerAccount.email : createForm.owner.email

    const createMutation = useMutation({
        mutationFn: createZevWithOwner,
        onSuccess: (result) => {
            setCreateError(null)
            setCreatedCredentials(result.owner)
            setCreatedZevName(result.zev.name)
            setWizardStep(5)
            void queryClient.invalidateQueries({ queryKey: queryKeys.zev.list() })
        },
        onError: (error) => {
            createSubmittedRef.current = false
            if (apiErrorPayload(error)?.code === 'reauth_cancelled') return
            setCreateError(formatApiError(error, t('pages.zevs.messages.createFailed')))
        },
    })

    function applySavedZev(saved: Zev) {
        cacheSavedZev(queryClient, saved)
        void queryClient.invalidateQueries({ queryKey: queryKeys.zev.list() })
    }

    const updateMutation = useMutation({
        mutationFn: ({ id, payload }: { id: string; payload: Partial<ZevInput> }) => updateZev(id, payload),
        onSuccess: (saved, variables) => {
            applySavedZev(saved)
            closeEditModal()
            void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.readiness(variables.id) })
            void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.readinessList(variables.id) })
        },
        onError: (error) => {
            const payload = apiErrorPayload(error)
            const errors = parseZevFieldErrors(payload)
            const rest = { ...payload }
            for (const { field } of errors) delete rest[field]
            const fallback = t('pages.zevs.messages.updateFailed')
            setEditError(!errors.length ? formatApiError(error, fallback)
                : Object.keys(rest).length ? formatApiErrorRest(rest, fallback) : null)
            setEditFieldErrors(Object.fromEntries(errors.map(({ field, message }) => [field, message])))
            if (errors.length) requestAnimationFrame(() => focusZevField(errors[0].field))
        },
    })

    const disableMutation = useMutation({
        mutationFn: (id: string) => disableZev(id),
        onSuccess: applySavedZev,
        onError: (error) => pushToast(formatApiError(error, t('pages.zevs.disableFailed')), 'error'),
    })

    const enableMutation = useMutation({
        mutationFn: enableZev,
        onSuccess: applySavedZev,
        onError: (error) => pushToast(formatApiError(error, t('pages.zevs.enableFailed')), 'error'),
    })

    const purgeMutation = useMutation({
        mutationFn: ({ id, confirmation }: { id: string; confirmation: string }) => purgeZev(id, confirmation),
        onSuccess: (_, { id }) => {
            queryClient.setQueryData<Zev[]>(queryKeys.zev.list(), rows => rows?.filter(row => row.id !== id))
            void queryClient.invalidateQueries({ queryKey: queryKeys.zev.list() })
        },
        onError: (error) => pushToast(formatApiError(error, t('pages.zevs.purgeFailed')), 'error'),
    })

    function openPurgeDialog(zev: Zev) {
        confirmPurge({
            title: t('pages.zevs.purgeTitle'),
            message: t('pages.zevs.purgeMessage', { name: zev.name }),
            confirmText: t('pages.zevs.purgeConfirm'),
            isDangerous: true,
            confirmation: { expected: zev.name, label: t('pages.zevs.purgeConfirmLabel', { name: zev.name }) },
            onConfirm: (confirmation: string) => consumeReportedError(purgeMutation.mutateAsync({ id: zev.id, confirmation })),
        })
    }

    function startEdit(zev: Zev) {
        setEditing(zev)
        setEditFieldErrors({})
        setEditForm(mapZevToForm(zev))
        setEditError(null)
    }

    function openCreateModal() {
        if (!isAdmin) {
            return
        }
        setCreateForm(defaultCreateForm())
        setMeteringPointKeys([createMeteringPointKey()])
        setShowMeteringPointErrors(false)
        setWizardStep(1)
        setCreateError(null)
        setShowCreateModal(true)
    }

    function closeEditModal() {
        setEditing(null)
        setEditForm(getDefaultZevForm())
        setEditError(null)
    }

    function closeCreateModal() {
        ownerErrors.reset()
        setShowCreateModal(false)
        setCreateError(null)
        setWizardStep(1)
        setShowMeteringPointErrors(false)
        setCreatedCredentials(null)
        setCreatedZevName('')
        setOwnerMode('new')
        createSubmittedRef.current = false
        if (wizardStep === 5) {
            setCreateForm(defaultCreateForm())
        }
    }

    function updateEditForm(patch: Partial<ZevInput>) {
        setEditForm((previous) => ({ ...previous, ...patch }))
        setEditFieldErrors((previous) => Object.fromEntries(
            Object.entries(previous).filter(([field]) => !(field in patch)),
        ))
    }

    function submitEdit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (!editing || updateMutation.isPending) return
        setEditError(null)
        const errors = validateZevForm(editForm)
        if (errors.length) {
            setEditFieldErrors(Object.fromEntries(errors.map(({ field, messageKey, limit }) =>
                [field, t(`pages.zevSettings.validation.${messageKey}`, { value: limit })])))
            focusZevField(errors[0].field)
            return
        }
        if (!onlineManager.isOnline()) return setEditError(t('common.offlineSave'))
        // Diff against the row we opened, even if the list refreshed while editing.
        updateMutation.mutate({ id: editing.id, payload: changedZevFields(editForm, mapZevToForm(editing)) })
    }

    function validateOwner() {
        const errors: Record<string, string> = {}
        const { owner, bank_iban } = createForm
        if (ownerMode === 'existing') {
            if (!selectedOwnerAccount) errors.account = t('pages.zevs.validation.ownerAccountRequired')
        } else {
            if (!owner.first_name.trim()) errors.first_name = t('pages.zevs.validation.ownerFirstNameRequired')
            if (!owner.last_name.trim()) errors.last_name = t('pages.zevs.validation.ownerLastNameRequired')
            if (!owner.email.trim()) errors.email = t('pages.zevs.validation.ownerEmailRequired')
            else if (ownerEmailInput.current?.validity.typeMismatch) errors.email = t('account.emailChange.invalidEmail')
        }
        if (recipientAddressRequired) {
            if (!isValidIban(bank_iban ?? '')) errors.bank_iban = t('pages.zevs.validation.invalidIban')
            if (!owner.address_line1?.trim()) errors.address_line1 = t('pages.zevs.validation.ownerAddressRequiredForIban')
            if (!owner.postal_code?.trim()) errors.postal_code = t('pages.zevs.validation.ownerPostalCodeRequiredForIban')
            if (!owner.city?.trim()) errors.city = t('pages.zevs.validation.ownerCityRequiredForIban')
        }
        ownerErrors.setFieldErrors(errors)
        return Object.keys(errors).length === 0
    }

    function validateWizardStep(step: WizardStep): string | null {
        if (step === 1) {
            if (!createForm.name.trim()) return t('pages.zevs.validation.zevNameRequired')
            if (!createForm.start_date) return t('pages.zevs.validation.startDateRequired')
        }

        if (step === 3) {
            if (!createForm.metering_points.length) return t('pages.zevs.validation.meteringPointRequired')
            const errors = Object.values(getMeteringPointErrors(createForm.metering_points))
            if (errors.includes('missing')) return t('pages.zevs.validation.meterIdRequired')
            if (errors.includes('duplicate')) return t('pages.zevs.validation.meterIdDuplicate')
        }

        return null
    }

    function goToNextStep() {
        const validationError = validateWizardStep(wizardStep)
        if (validationError) {
            if (wizardStep === 3) setShowMeteringPointErrors(true)
            setCreateError(validationError)
            return
        }
        setCreateError(null)
        if (wizardStep === 2 && !validateOwner()) return
        setWizardStep((wizardStep < 4 ? wizardStep + 1 : wizardStep) as WizardStep)
    }

    function ownerField(
        name: 'first_name' | 'last_name' | 'email' | 'address_line1' | 'address_line2' | 'postal_code' | 'city',
        label: string,
        required: boolean,
        maxLength?: number,
    ) {
        const field = ownerErrors.field(name)
        return (
            <label>
                <span>{label}{required && ` ${t('common.required')}`}</span>
                <input
                    name={name}
                    type={name === 'email' ? 'email' : 'text'}
                    ref={name === 'email' ? ownerEmailInput : undefined}
                    required={required}
                    maxLength={maxLength}
                    value={createForm.owner[name] ?? ''}
                    {...field.controlProps}
                    onChange={({ target: { value } }) => {
                        ownerErrors.clearField(name)
                        setCreateForm(previous => ({ ...previous, owner: { ...previous.owner, [name]: value } }))
                    }}
                />
                <FormFieldError {...field} />
            </label>
        )
    }

    function goToPreviousStep() {
        ownerErrors.reset()
        setCreateError(null)
        setWizardStep((previous) => (previous > 1 ? (previous - 1) as WizardStep : previous))
    }

    function submitCreate(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
    }

    function handleCreateZev() {
        if (wizardStep !== 4 || createSubmittedRef.current || createMutation.isPending) return
        if (!onlineManager.isOnline()) return setCreateError(t('common.offlineSave'))
        createSubmittedRef.current = true
        setCreateError(null)
        createMutation.mutate({
            ...createForm,
            bank_iban: normalizeIban(createForm.bank_iban ?? ''),
            // The server ignores new-person identity fields for an existing account.
            owner: { ...createForm.owner, account: ownerMode === 'existing' ? createForm.owner.account : undefined },
        })
    }

    function addMeteringPoint() {
        const key = createMeteringPointKey()
        setCreateForm((previous) => ({
            ...previous,
            metering_points: [
                ...previous.metering_points,
                { meter_id: '', meter_type: 'consumption', is_active: true, location_description: '' },
            ],
        }))
        setMeteringPointKeys((previous) => [...previous, key])
        setFocusMeteringPointKey(key)
    }

    function updateMeteringPoint(key: string, updates: Partial<OwnerMeteringPointInput>) {
        const index = meteringPointKeys.indexOf(key)
        if (index === -1) return
        setCreateForm((previous) => ({
            ...previous,
            metering_points: previous.metering_points.map((point, pointIndex) => (
                pointIndex === index ? { ...point, ...updates } : point
            )),
        }))
    }

    function removeMeteringPoint(key: string) {
        const index = meteringPointKeys.indexOf(key)
        if (index === -1 || createForm.metering_points.length <= 1) return
        setCreateForm((previous) => ({
            ...previous,
            metering_points: previous.metering_points.filter((_, pointIndex) => pointIndex !== index),
        }))
        setFocusMeteringPointKey(meteringPointKeys[index + 1] ?? meteringPointKeys[index - 1])
        setMeteringPointKeys((previous) => previous.filter((existingKey) => existingKey !== key))
    }

    useEffect(() => {
        if (!focusMeteringPointKey) return
        document.getElementById(`wizard-meter-id-${focusMeteringPointKey}`)?.focus()
        setFocusMeteringPointKey(null)
    }, [focusMeteringPointKey])

    const sorting = useTableSorting(data ?? [], {
        name: row => row.name,
        issuer: row => row.issuer?.display_name,
        startDate: row => row.start_date,
        gridOperator: row => row.grid_operator,
        billingInterval: row => row.billing_interval,
    })
    const header = !embedded ? (
        <PageHeader
            eyebrow={t('nav.platformScope')}
            title={t('pages.zevs.title')}
            description={t('pages.zevs.description')}
        />
    ) : null

    if (isLoading)
        return (
            <div className="page-stack">
                {header}
                <PageSkeleton variant="table" />
            </div>
        )
    if (isError && !data) return (
        <div className="page-stack">
            {header}
            <Notice tone="error" onRetry={() => void refetch()} isRetrying={isFetching}>{t('common.error')}</Notice>
        </div>
    )

    const reviewMeters = wizardStep !== 4 ? [] : createForm.metering_points.map((point) =>
        `${point.meter_id} · ${t(METER_TYPE_OPTIONS.find((option) => option.value === point.meter_type)?.labelKey ?? point.meter_type)}`,
    )
    const reviewIban = createForm.bank_iban?.trim() || '—'
    const reviewBankName = createForm.bank_name?.trim()
    const reviewRecipientAddress = [
        createForm.owner.address_line1,
        createForm.owner.address_line2,
        [createForm.owner.postal_code, createForm.owner.city].filter((part) => part && part.trim()).join(' '),
    ].filter((part) => part && part.trim()).join(', ')
    const meteringPointErrors = getMeteringPointErrors(createForm.metering_points)
    const reviewBillingInterval = BILLING_INTERVAL_OPTIONS.find((option) => option.value === createForm.billing_interval)

    return (
        <div className="page-stack issue-scope">
            {header}
            {isError && (
                <Notice tone="warning" onRetry={() => void refetch()} isRetrying={isFetching}>{t('common.refreshError')}</Notice>
            )}

            <div className="actions-row actions-row-gap-lg mb-1">
                {isAdmin ? (
                    <>
                        <button className="button button-primary" onClick={openCreateModal}>
                            <FontAwesomeIcon icon={faPlus} fixedWidth />
                            {t('pages.zevs.newZev')}
                        </button>
                        {/* Import lives next to "new ZEV" because that is what it
                            does: it always creates one, never updates an existing. */}
                        <button className="button button-secondary" onClick={() => setShowImportModal(true)}>
                            <FontAwesomeIcon icon={faUpload} fixedWidth />
                            {t('zevTransfer.importAction')}
                        </button>
                    </>
                ) : (
                    <p className="muted m-0">{t('pages.zevs.adminOnly')}</p>
                )}
            </div>

            <ZevImportModal
                isOpen={showImportModal}
                onClose={() => setShowImportModal(false)}
                onImported={() => {
                    setShowImportModal(false)
                    void queryClient.invalidateQueries({ queryKey: queryKeys.zev.list() })
                }}
            />

            <FormModal isOpen={showCreateModal} title={wizardStep === 5 ? t('pages.zevs.wizard.titleDone') : t('pages.zevs.wizard.titleStep', { step: wizardStep })} onClose={closeCreateModal} size="lg" saving={createMutation.isPending} dirty={wizardStep === 5 ? false : undefined}>
                <form id={ownerErrors.formId} onSubmit={submitCreate} className="form-grid">
                    {wizardStep === 1 && (
                        <>
                            <div className="card wizard-step-intro grid-span-full">
                                <strong>{t('pages.zevs.wizard.step1Header')}</strong>
                                <p className="muted">{t('pages.zevs.wizard.step1Description')}</p>
                            </div>
                            <label>
                                <span>{t('pages.zevs.form.name')}</span>
                                <input name="name" value={createForm.name} onChange={(event) => setCreateForm((previous) => ({ ...previous, name: event.target.value }))} required />
                            </label>
                            <label>
                                <span>{t('pages.zevs.form.startDate')}</span>
                                <input name="start_date" type="date" value={createForm.start_date} onChange={(event) => setCreateForm((previous) => ({ ...previous, start_date: event.target.value }))} required />
                            </label>
                            <label>
                                <span>{t('pages.zevs.form.zevType')}</span>
                                <select value={createForm.zev_type} onChange={(event) => setCreateForm((previous) => ({ ...previous, zev_type: event.target.value as ZevInput['zev_type'] }))}>
                                    {ZEV_TYPE_OPTIONS.map((option) => (
                                        <option key={option.value} value={option.value}>
                                            {t(option.labelKey)}
                                        </option>
                                    ))}
                                </select>
                            </label>
                            <label>
                                <span>{t('pages.zevs.form.billingInterval')}</span>
                                <select value={createForm.billing_interval} onChange={(event) => setCreateForm((previous) => ({ ...previous, billing_interval: event.target.value as ZevInput['billing_interval'] }))}>
                                    {BILLING_INTERVAL_OPTIONS.map((option) => (
                                        <option key={option.value} value={option.value}>
                                            {t(option.labelKey)}
                                        </option>
                                    ))}
                                </select>
                            </label>
                            <label>
                                <span>{t('pages.zevs.form.zevPostalCode')}</span>
                                <input
                                    value={createForm.postal_code ?? ''}
                                    onChange={(event) => setCreateForm((previous) => ({ ...previous, postal_code: event.target.value }))}
                                />
                                <small className="muted">{t('pages.zevs.form.zevPostalCodeHint')}</small>
                            </label>
                            <div className="grid-span-full">
                                <GridOperatorField
                                    label={t('pages.zevs.form.gridOperator')}
                                    value={createForm.grid_operator ?? ''}
                                    elcomId={createForm.grid_operator_elcom_id ?? null}
                                    onChange={(next) => setCreateForm((previous) => ({ ...previous, ...next }))}
                                />
                            </div>
                            {(createForm.postal_code ?? '').trim() && (
                                <div className="grid-span-full">
                                    <GridOperatorSuggestion
                                        postalCode={createForm.postal_code ?? ''}
                                        currentElcomId={createForm.grid_operator_elcom_id}
                                        currentTariffUrl={createForm.tariff_source_url}
                                        onApplyOperator={(operator) =>
                                            setCreateForm((previous) => ({
                                                ...previous,
                                                grid_operator: operator.name,
                                                grid_operator_elcom_id: operator.id,
                                            }))
                                        }
                                        onApplyTariffUrl={(url) =>
                                            setCreateForm((previous) => ({ ...previous, tariff_source_url: url }))
                                        }
                                    />
                                </div>
                            )}
                        </>
                    )}

                    {wizardStep === 2 && (
                        <>
                            <div className="card wizard-step-intro grid-span-full">
                                <strong>{t('pages.zevs.wizard.step2Header')}</strong>
                                <p className="muted">{t('pages.zevs.wizard.step2Description')}</p>
                            </div>
                            <div className="grid-span-full actions-row-wrap wizard-owner-modes" role="radiogroup" aria-label={t('pages.zevs.wizard.ownerModeLabel')}>
                                <label className="actions-row">
                                    <input type="radio" name="owner_mode" checked={ownerMode === 'new'} onChange={() => { ownerErrors.reset(); setOwnerMode('new') }} />
                                    <span>{t('pages.zevs.wizard.ownerModeNew')}</span>
                                </label>
                                <label className="actions-row">
                                    <input type="radio" name="owner_mode" checked={ownerMode === 'existing'} onChange={() => { ownerErrors.reset(); setOwnerMode('existing') }} />
                                    <span>{t('pages.zevs.wizard.ownerModeExisting')}</span>
                                </label>
                            </div>
                            {choosingAccount && accountsQuery.isError && (
                                <div className="grid-span-full">
                                    <QueryErrorNotice query={accountsQuery} messageKey="pages.accounts.loadFailed" />
                                </div>
                            )}
                            {noAccountToChoose && accountsQuery.isPaused && (
                                <p role="status" className="grid-span-full muted m-0">{t('common.offlineLoad')}</p>
                            )}
                            {noAccountToChoose && accountsQuery.isSuccess && !accountsQuery.isPaused && (
                                <p className="grid-span-full muted m-0">{t('pages.zevs.wizard.noOwnerAccounts')}</p>
                            )}
                            {choosingAccount && (accountsQuery.isLoading || ownerAccounts.length > 0) && (
                                <label className="grid-span-full">
                                    <span>{t('pages.zevs.wizard.ownerAccount')} {t('common.required')}</span>
                                    <select
                                        name="owner_account"
                                        value={createForm.owner.account ?? ''}
                                        disabled={accountsQuery.isLoading}
                                        required
                                        {...ownerErrors.field('account').controlProps}
                                        onChange={({ target: { value } }) => {
                                            ownerErrors.clearField('account')
                                            setCreateForm(previous => ({ ...previous, owner: { ...previous.owner, account: value ? Number(value) : undefined } }))
                                        }}
                                    >
                                        <option value="">{t('pages.zevs.wizard.ownerAccountPlaceholder')}</option>
                                        {ownerAccounts.map((account) => (
                                            <option key={account.id} value={account.id}>
                                                {accountDisplayName(account)} ({account.email})
                                            </option>
                                        ))}
                                    </select>
                                    <FormFieldError {...ownerErrors.field('account')} />
                                    <small className="muted">{t('pages.zevs.wizard.ownerAccountHint')}</small>
                                </label>
                            )}
                            <label>
                                <span>{t('pages.zevs.form.title')}</span>
                                <select value={createForm.owner.title ?? ''} onChange={(event) => setCreateForm((previous) => ({ ...previous, owner: { ...previous.owner, title: event.target.value as ZevWizardInput['owner']['title'] } }))}>
                                    <option value="">{t('pages.zevs.titles.none')}</option>
                                    {TITLE_KEYS.map((k) => (
                                        <option key={k} value={k}>{t(`pages.zevs.titles.${k}` as Parameters<typeof t>[0])}</option>
                                    ))}
                                </select>
                            </label>
                            {ownerMode === 'new' && (
                                <>
                                    <label>
                                        <span>{t('pages.zevs.form.usernameOptional')}</span>
                                        <input value={createForm.owner.username ?? ''} onChange={(event) => setCreateForm((previous) => ({ ...previous, owner: { ...previous.owner, username: event.target.value } }))} />
                                    </label>
                                    {ownerField('first_name', t('pages.zevs.form.firstName'), true)}
                                    {ownerField('last_name', t('pages.zevs.form.lastName'), true)}
                                    {ownerField('email', t('pages.zevs.form.email'), true)}
                                </>
                            )}
                            <label>
                                <span>{t('pages.zevs.form.phone')}</span>
                                <input value={createForm.owner.phone ?? ''} onChange={(event) => setCreateForm((previous) => ({ ...previous, owner: { ...previous.owner, phone: event.target.value } }))} />
                            </label>
                            <div className="grid-span-full payment-recipient-section">
                                <strong>{t('pages.zevs.form.paymentRecipientHeader')}</strong>
                                <p className="muted">{t('pages.zevs.form.paymentRecipientHint')}</p>
                                <div className="payment-fields-grid aligned-fields">
                                    <label>
                                        <span>{t('pages.zevs.form.bankName')}</span>
                                        <input
                                            name="bank_name"
                                            value={createForm.bank_name ?? ''}
                                            maxLength={200}
                                            onChange={(event) => setCreateForm((previous) => ({ ...previous, bank_name: event.target.value }))}
                                        />
                                    </label>
                                    <label>
                                        <span>{t('pages.zevs.form.bankIban')}</span>
                                        <input
                                            name="bank_iban"
                                            value={createForm.bank_iban ?? ''}
                                            maxLength={34}
                                            {...ownerErrors.field('bank_iban').controlProps}
                                            onChange={({ target: { value } }) => {
                                                ownerErrors.clearField('bank_iban')
                                                if (!value.trim()) {
                                                    ownerErrors.clearField('address_line1')
                                                    ownerErrors.clearField('postal_code')
                                                    ownerErrors.clearField('city')
                                                }
                                                setCreateForm(previous => ({ ...previous, bank_iban: value }))
                                            }}
                                            onBlur={({ target: { value } }) => setCreateForm(previous => ({ ...previous, bank_iban: normalizeIban(value) }))}
                                        />
                                        <FormFieldError {...ownerErrors.field('bank_iban')} />
                                    </label>
                                </div>
                                <small className="muted">{t('pages.zevs.form.bankIbanHint')}</small>
                            </div>
                            {ownerField('address_line1', t('pages.zevs.form.addressLine1'), recipientAddressRequired, 200)}
                            {ownerField('address_line2', t('pages.zevs.form.addressLine2'), false, 200)}
                            {ownerField('postal_code', t('pages.zevs.form.postalCode'), recipientAddressRequired, 10)}
                            {ownerField('city', t('pages.zevs.form.city'), recipientAddressRequired, 100)}
                        </>
                    )}

                    {wizardStep === 3 && (
                        <div className="grid-span-full page-stack">
                            <div className="card wizard-step-intro">
                                <strong>{t('pages.zevs.wizard.step3Header')}</strong>
                                <p className="muted">{t('pages.zevs.wizard.step3Description')}</p>
                            </div>

                            <ol className="wizard-metering-points" data-testid="wizard-metering-points">
                                {meteringPointKeys.map((key, index) => {
                                    const meteringPoint = createForm.metering_points[index]
                                    if (!meteringPoint) return null
                                    const rowError = showMeteringPointErrors ? meteringPointErrors[index] : undefined
                                    const errorId = `wizard-meter-id-${key}-error`
                                    return (
                                        <li key={key} className="wizard-metering-point" data-testid="wizard-metering-point-row">
                                            <div className="wizard-metering-point-header">
                                                <strong>{t('pages.zevs.wizard.meteringPointNumber', { number: index + 1 })}</strong>
                                                {createForm.metering_points.length > 1 && (
                                                    <IconActionButton
                                                        label={t('pages.zevs.wizard.removeMeteringPoint', { number: index + 1 })} danger
                                                        onClick={() => removeMeteringPoint(key)}
                                                    >
                                                        <FontAwesomeIcon icon={faTrash} fixedWidth />
                                                    </IconActionButton>
                                                )}
                                            </div>
                                            <div className="wizard-metering-point-fields aligned-fields">
                                                <label>
                                                    <span>{t('pages.zevs.form.meterId')}</span>
                                                    <input
                                                        id={`wizard-meter-id-${key}`}
                                                        name="meter_id"
                                                        value={meteringPoint.meter_id}
                                                        onChange={(event) => updateMeteringPoint(key, { meter_id: event.target.value })}
                                                        aria-invalid={rowError ? true : undefined}
                                                        aria-describedby={rowError ? errorId : undefined}
                                                        required
                                                    />
                                                    {rowError && (
                                                        <small className="field-error" id={errorId} role="alert">
                                                            {t(rowError === 'missing' ? 'pages.zevs.wizard.meterIdMissing' : 'pages.zevs.wizard.meterIdDuplicate')}
                                                        </small>
                                                    )}
                                                </label>
                                                <label>
                                                    <span>{t('pages.zevs.form.meterType')}</span>
                                                    <select
                                                        name="meter_type"
                                                        value={meteringPoint.meter_type}
                                                        onChange={(event) => updateMeteringPoint(key, { meter_type: event.target.value as OwnerMeteringPointInput['meter_type'] })}
                                                    >
                                                        {METER_TYPE_OPTIONS.map((option) => (
                                                            <option key={option.value} value={option.value}>
                                                                {t(option.labelKey)}
                                                            </option>
                                                        ))}
                                                    </select>
                                                </label>
                                                <label>
                                                    <span>{t('pages.zevs.form.locationDescription')}</span>
                                                    <input
                                                        name="location_description"
                                                        value={meteringPoint.location_description ?? ''}
                                                        onChange={(event) => updateMeteringPoint(key, { location_description: event.target.value })}
                                                    />
                                                </label>
                                            </div>
                                        </li>
                                    )
                                })}
                            </ol>

                            <div>
                                <button className="button button-secondary" type="button" onClick={addMeteringPoint}>
                                    <FontAwesomeIcon icon={faPlus} fixedWidth />
                                    {t('pages.zevs.wizard.addMeteringPoint')}
                                </button>
                            </div>
                        </div>
                    )}

                    {wizardStep === 4 && (
                        <div className="card grid-span-full">
                            <h3 className="mt-0">{t('pages.zevs.wizard.review')}</h3>
                            <p><strong>{t('pages.zevs.wizard.reviewZev')}</strong> {createForm.name} ({t(`pages.zevs.zevTypes.${createForm.zev_type}` as Parameters<typeof t>[0])}) · {t('pages.zevs.wizard.reviewStarting', { date: formatShortDate(createForm.start_date, settings) })}</p>
                            <p><strong>{t('pages.zevs.wizard.reviewOwner')}</strong> {ownerName} ({ownerEmail})</p>
                            <p><strong>{t('pages.zevs.wizard.reviewPaymentRecipient')}</strong> {ownerName}{reviewRecipientAddress ? ` · ${reviewRecipientAddress}` : ''}</p>
                            <p><strong>{t('pages.zevs.wizard.reviewBillingInterval')}</strong> {t(reviewBillingInterval?.labelKey ?? 'pages.zevs.billingIntervals.monthly')}</p>
                            <p><strong>{t('pages.zevs.wizard.reviewMeteringPoints')}</strong> {reviewMeters.length === 1 ? reviewMeters[0] : reviewMeters.length}</p>
                            {reviewMeters.length > 1 && (
                                <ul>
                                    {reviewMeters.map((meter, index) => <li key={meteringPointKeys[index]}>{meter}</li>)}
                                </ul>
                            )}
                            <p><strong>{t('pages.zevs.wizard.reviewIban')}</strong> {reviewIban}{reviewBankName ? ` (${reviewBankName})` : ''}</p>
                            <p className="muted wizard-review-hint">{t('pages.zevs.wizard.reviewHint')}</p>
                        </div>
                    )}

                    {wizardStep === 5 && createdCredentials && (
                        <div className="grid-span-full page-stack">
                            <p className="m-0">{t('pages.zevs.wizard.createdIntro', { name: createdZevName })}</p>

                            {createdCredentials.temporary_password === null ? (
                                <div className="card wizard-created-note">
                                    {t('pages.zevs.wizard.createdExistingAccount', { username: createdCredentials.username })}
                                </div>
                            ) : (
                                <>
                                    <div>
                                        <strong id={usernameLabelId}>{t('pages.zevs.wizard.usernameLabel')}</strong>
                                        <div className="copy-row mt-05">
                                            <code>{createdCredentials.username}</code>
                                            <CopyButton value={createdCredentials.username} labelId={usernameLabelId} />
                                        </div>
                                    </div>
                                    <SecretReveal
                                        secret={createdCredentials.temporary_password}
                                        testId="zev-owner-password"
                                        title={t('pages.zevs.wizard.passwordLabel')}
                                        body={t('pages.zevs.wizard.passwordShownOnce')}
                                    />
                                </>
                            )}
                        </div>
                    )}

                    {createError && <div className="grid-span-full"><Notice tone="error">{createError}</Notice></div>}

                    <div className="dialog-actions grid-span-full mt-1">
                        {wizardStep < 5 && (
                            <FormModalCancelButton onCancel={closeCreateModal} icon={<FontAwesomeIcon icon={faXmark} fixedWidth />} />
                        )}
                        {wizardStep > 1 && wizardStep < 5 && (
                            <button className="button button-secondary" type="button" onClick={goToPreviousStep} disabled={createMutation.isPending}>
                                <FontAwesomeIcon icon={faArrowLeft} fixedWidth />
                                {t('pages.zevs.wizard.back')}
                            </button>
                        )}
                        {wizardStep < 4 && (!noAccountToChoose || accountsQuery.isLoading) && (
                            <button key="next" className="button button-primary" type="button" onClick={goToNextStep} disabled={noAccountToChoose}>
                                <FontAwesomeIcon icon={faArrowRight} fixedWidth />
                                {t('pages.zevs.wizard.next')}
                            </button>
                        )}
                        {wizardStep === 4 && (
                            <button key="create" className="button button-primary" type="button" onClick={handleCreateZev} disabled={createMutation.isPending}>
                                <FontAwesomeIcon icon={faCheck} fixedWidth />
                                {createMutation.isPending ? t('pages.zevs.wizard.creating') : t('pages.zevs.wizard.createZev')}
                            </button>
                        )}
                        {wizardStep === 5 && (
                            <button key="done" className="button button-primary" type="button" onClick={closeCreateModal}>
                                <FontAwesomeIcon icon={faCheck} fixedWidth />
                                {t('common.done')}
                            </button>
                        )}
                    </div>
                </form>
            </FormModal>

            <FormModal isOpen={!!editing} title={t('pages.zevs.editModalTitle')} onClose={closeEditModal} size="lg" saving={updateMutation.isPending}>
                <form onSubmit={submitEdit} className="page-stack" aria-busy={updateMutation.isPending}>
                    <section className="card page-stack">
                        <ZevGeneralSettingsFields
                            form={editForm}
                            zevId={editing?.id}
                            readOnly={updateMutation.isPending}
                            fieldErrors={editFieldErrors}
                            onChange={updateEditForm}
                        />
                    </section>

                    <section className="card page-stack">
                        <ZevEmailTemplateFields
                            language={editForm.invoice_language ?? 'de'}
                            subjectTemplate={editForm.email_subject_template ?? ''}
                            bodyTemplate={editForm.email_body_template ?? ''}
                            fieldErrors={editFieldErrors}
                            readOnly={updateMutation.isPending}
                            onSubjectTemplateChange={(value) => updateEditForm({ email_subject_template: value })}
                            onBodyTemplateChange={(value) => updateEditForm({ email_body_template: value })}
                        />
                    </section>

                    {editError && <Notice tone="error">{editError}</Notice>}

                    <FormModalFooter
                        onCancel={closeEditModal}
                        isPending={updateMutation.isPending}
                        submitLabel={t('pages.zevs.saveZev')}
                        submitIcon={<FontAwesomeIcon icon={faCheck} fixedWidth />}
                        cancelIcon={<FontAwesomeIcon icon={faXmark} fixedWidth />}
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

            {purgeDialog && (
                <ConfirmDialog {...purgeDialog} isLoading={purgeMutation.isPending}
                    onCancel={handlePurgeCancel} onConfirm={handlePurgeConfirm} />
            )}

            {!data || data.length === 0 ? (
                !isError && <EmptyState
                    titleKey="pages.zevs.emptyState.title"
                    descriptionKey="pages.zevs.emptyState.description"
                    actions={
                        isAdmin
                            ? [{ labelKey: 'pages.zevs.emptyState.createAction', onClick: openCreateModal, variant: 'primary', icon: faPlus }]
                            : []
                    }
                />
            ) : (
                <div className="table-card">
                    <div className="table-scroll">
                        <table>
                            <thead>
                                <tr>
                                    <SortableHeader {...sorting.header('name')}>{t('pages.zevs.col.name')}</SortableHeader>
                                    <SortableHeader {...sorting.header('issuer')}>{t('pages.zevs.col.issuer')}</SortableHeader>
                                    <SortableHeader {...sorting.header('startDate')}>{t('pages.zevs.col.startDate')}</SortableHeader>
                                    <SortableHeader {...sorting.header('gridOperator')}>{t('pages.zevs.col.gridOperator')}</SortableHeader>
                                    <SortableHeader {...sorting.header('billingInterval')}>{t('pages.zevs.col.billingInterval')}</SortableHeader>
                                    <th>{t('pages.zevs.col.actions')}</th>
                                </tr>
                            </thead>
                            <tbody>
                                {sorting.rows.map((zev) => (
                                    <tr key={zev.id}>
                                        <td>
                                            <div className="actions-row">
                                                <span>{zev.name}</span>
                                                <Badge tone="tag">
                                                    {zev.zev_type.toUpperCase()}
                                                </Badge>
                                                {!isValidIban(zev.bank_iban ?? '') && (
                                                    <IssueText tone="warning" title={t('pages.zevs.ibanWarningHint')}>
                                                        {t('pages.zevs.ibanWarning')}
                                                    </IssueText>
                                                )}
                                                {zev.disabled_at && (
                                                    <Badge
                                                        tone="danger"
                                                        quiet
                                                        title={t('pages.zevs.disabledSince', { date: formatShortDate(zev.disabled_at, settings) })}
                                                    >
                                                        {t('pages.zevs.disabledBadge')}
                                                    </Badge>
                                                )}
                                            </div>
                                        </td>
                                        <td>{zev.issuer?.display_name ?? '—'}</td>
                                        <td>{formatShortDate(zev.start_date, settings)}</td>
                                        <td>{zev.grid_operator || '—'}</td>
                                        <td>{t(`pages.zevs.billingIntervals.${zev.billing_interval}` as Parameters<typeof t>[0], { defaultValue: zev.billing_interval })}</td>
                                        <td className="actions-cell">
                                            <div className="actions-cell-content">
                                                <IconActionButton
                                                    label={t('common.editNamed', { name: zev.name })}
                                                    onClick={() => startEdit(zev)}
                                                >
                                                    <FontAwesomeIcon icon={faPen} fixedWidth />
                                                </IconActionButton>
                                                <button
                                                    className="button button-secondary button-compact"
                                                    type="button"
                                                    onClick={() => {
                                                        setSelectedZevId(zev.id)
                                                        navigate('/')
                                                    }}
                                                >
                                                    <FontAwesomeIcon icon={faArrowRight} fixedWidth />
                                                    {t('pages.zevs.manage')}
                                                </button>
                                                {zev.disabled_at && (
                                                    <button
                                                        className="button button-secondary button-compact"
                                                        type="button"
                                                        disabled={enableMutation.isPending || dialogLoading}
                                                        onClick={() => confirm({
                                                            title: t('pages.zevs.enableTitle'),
                                                            message: t('pages.zevs.enableMessage', { name: zev.name }),
                                                            confirmText: t('pages.zevs.enableConfirm'),
                                                            onConfirm: () => consumeReportedError(enableMutation.mutateAsync(zev.id)),
                                                        })}
                                                    >
                                                        <FontAwesomeIcon icon={faPlay} fixedWidth />
                                                        {t('pages.zevs.enable')}
                                                    </button>
                                                )}
                                                {zev.disabled_at && (
                                                    <button
                                                        className="button button-danger button-compact"
                                                        type="button"
                                                        disabled={purgeMutation.isPending}
                                                        onClick={() => openPurgeDialog(zev)}
                                                    >
                                                        <FontAwesomeIcon icon={faSkullCrossbones} fixedWidth />
                                                        {t('pages.zevs.purge')}
                                                    </button>
                                                )}
                                                {!zev.disabled_at && (
                                                    <button
                                                        className="button button-secondary button-compact"
                                                        type="button"
                                                        disabled={disableMutation.isPending || dialogLoading}
                                                        onClick={() => confirm({
                                                            title: t('pages.zevs.disableTitle'),
                                                            message: [
                                                                t('pages.zevSettings.lifecycle.disableQuestion', { name: zev.name }),
                                                                t('pages.zevSettings.lifecycle.disableEffects'),
                                                            ].join(' '),
                                                            confirmText: t('pages.zevs.disableConfirm'),
                                                            isDangerous: true,
                                                            onConfirm: () => consumeReportedError(disableMutation.mutateAsync(zev.id)),
                                                        })}
                                                    >
                                                        <FontAwesomeIcon icon={faBan} fixedWidth />
                                                        {t('pages.zevs.disable')}
                                                    </button>
                                                )}
                                            </div>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>
            )}
            <IssueLegend />
        </div>
    )
}
