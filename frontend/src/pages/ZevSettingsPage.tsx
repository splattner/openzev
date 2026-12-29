import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faBan, faDownload, faPlay } from '@fortawesome/free-solid-svg-icons'
import { AppTabs } from '../components/AppTabs'
import { Link, useLocation, useParams } from 'react-router-dom'
import { ConfirmDialog, useConfirmDialog } from '../components/ConfirmDialog'
import { Notice } from '../components/Notice'
import { PageSkeleton } from '../components/PageSkeleton'
import { DraftNavigationContext, useDraftNavigationScope } from '../components/useDraftGuard'
import { ZevEmailTemplateFields } from '../components/ZevEmailTemplateFields'
import { ZevGeneralSettingsFields } from '../components/ZevGeneralSettingsFields'
import { ZevExportModal } from '../features/zev/ZevExportModal'
import { apiErrorPayload, formatApiError } from '../lib/api/errors'
import { disableZev, enableZev, updateZev } from '../lib/api/zev'
import { queryKeys } from '../lib/api/queryKeys'
import { formatShortDate, useAppSettings } from '../lib/appSettings'
import { useAuth } from '../lib/auth'
import { useManagedZev } from '../lib/managedZev'
import { useCommunityAccess, useScopeNote } from '../lib/communityAccess'
import { ZevPeopleSection } from '../features/zev/ZevPeopleSection'
import {
    ZEV_FIELD_TABS,
    cacheSavedZev,
    changedZevFields,
    dirtyZevTabs,
    focusZevField,
    getDefaultZevForm,
    isZevFormDirty,
    mapZevToForm,
    parseZevFieldErrors,
    validateZevForm,
    type ZevSettingsTab,
} from '../lib/zevForm'
import { setZevUnsavedDraftGuard } from '../lib/zevUnsavedGuard'
import { useToast } from '../lib/toast'
import { useWriteScope } from '../lib/useWriteScope'
import { AuditLogsPage } from './AdminAuditLogsPage'
import { NotFoundPage } from './NotFoundPage'
import type { Zev, ZevInput } from '../types/api'
import { PageHeader } from '../components/PageHeader'
import { ScopeGuard } from '../components/ScopeGuard'
import { usePageNavigation } from '../lib/usePageNavigation'
import { AliasNavigate } from '../components/RouteAliases'
import { ZevEnergySources } from '../features/supplementary/ZevEnergySources'
import { useEnergyDataEligibility } from '../lib/supplementary'

const TABS: ZevSettingsTab[] = ['general', 'people', 'billing', 'documents', 'energy', 'audit', 'export']
const TAB_LABEL_KEYS: Record<ZevSettingsTab, string> = {
    general: 'pages.zevSettings.tabs.general',
    people: 'pages.zevSettings.tabs.people',
    billing: 'pages.zevSettings.tabs.billingPayment',
    documents: 'pages.zevSettings.tabs.documentsEmails',
    energy: 'pages.zevSettings.tabs.energyData',
    audit: 'pages.zevSettings.tabs.auditLog',
    export: 'pages.zevSettings.tabs.exportTransfer',
}
// Tabs merged into People & access (#761); old links keep working.
const MERGED_INTO_PEOPLE = new Set(['parties', 'access'])
// General, billing and documents share one draft. On other tabs the sticky bar
// saves that draft directly because the form is not mounted.
const OUTSIDE_THE_FORM = new Set<ZevSettingsTab>(['people', 'energy', 'audit', 'export'])

type ZevDraft = {
    zevId: string | null
    epoch: number
    form: ZevInput
    baseline: ZevInput
}

/** Focus a draft field, including the controls for hidden dependent values. */
function focusDraftField(field: string) {
    if (focusZevField(field)) {
        return
    }
    if (field === 'vat_number') {
        focusZevField('vat_mode')
    }
    if (field === 'grid_operator_elcom_id') {
        focusZevField('grid_operator')
    }
}

/** A dot on a tab whose fields have unsaved edits; the words are for screen readers. */
function UnsavedMarker() {
    const { t } = useTranslation()
    return (
        <>
            <span className="app-tabs-dot" aria-hidden="true" />
            <span className="visually-hidden"> ({t('pages.zevSettings.unsavedChanges')})</span>
        </>
    )
}

/** /zev-settings/:tab — renders the hub with the routed tab (404s unknown). */
export function ZevSettingsTabRoute() {
    const { tab = 'general' } = useParams<{ tab: string }>()
    if (MERGED_INTO_PEOPLE.has(tab)) {
        return <AliasNavigate to="/zev-settings/people" />
    }
    const active = TABS.includes(tab as ZevSettingsTab) ? (tab as ZevSettingsTab) : null
    if (!active) {
        return <NotFoundPage />
    }
    return <ZevSettingsPage tab={active} />
}

function ZevSettingsPage({ tab = 'general' }: { tab?: ZevSettingsTab }) {
    const { t } = useTranslation()
    const scopeNote = useScopeNote()
    const { navigateTab, updateParams, searchParams } = usePageNavigation()
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { user, isCurrentSession } = useAuth()
    const { settings } = useAppSettings()
    const { selectedZev, selectedZevId } = useManagedZev()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()
    const energyData = useEnergyDataEligibility()

    const [draft, setDraft] = useState<ZevDraft>(() => {
        const initial = getDefaultZevForm()
        return { zevId: null, epoch: 0, form: initial, baseline: initial }
    })
    const { form, baseline } = draft
    const [emailEditorRevision, setEmailEditorRevision] = useState(0)
    const [error, setError] = useState<string | null>(null)
    const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
    const [showExportModal, setShowExportModal] = useState(false)
    const { key: locationKey } = useLocation()

    // A confirmed Back navigation can keep this page mounted.
    useEffect(() => {
        setShowExportModal(false)
    }, [locationKey, selectedZevId])

    const isAdmin = user?.role === 'admin'
    const isDisabled = Boolean(selectedZev?.disabled_at)
    const { canWriteSelectedCommunity } = useCommunityAccess()
    // Match the API's disabled-community rule across all controls. Only admins can edit a disabled ZEV.
    const readOnly = !canWriteSelectedCommunity

    const selectedZevIdRef = useRef(selectedZevId)
    const draftRef = useRef(draft)
    const pendingFocusRef = useRef<keyof typeof ZEV_FIELD_TABS | null>(null)
    const acceptedSaveRef = useRef(new Map<string, { updatedAt: string; form: ZevInput }>())
    useLayoutEffect(() => {
        selectedZevIdRef.current = selectedZevId
    }, [selectedZevId])
    useLayoutEffect(() => {
        draftRef.current = draft
    }, [draft])

    const draftIsSelected = draft.zevId === selectedZevId && selectedZev?.id === selectedZevId
    const isDirty = draftIsSelected && isZevFormDirty(draft.form, draft.baseline)
    // Where the unsaved edits are: the draft is shared, so the bar and the tabs say which tabs hold them.
    const dirtyTabs = draftIsSelected ? dirtyZevTabs(draft.form, draft.baseline) : []
    const registerTabDraft = useDraftNavigationScope({
        additionalMessage: t('pages.zevSettings.unsavedGuardAdditionalDraft'),
        shouldBlock: ({ nextLocation }) => isDirty && !/^\/zev-settings(?:\/|$)/.test(nextLocation.pathname),
        ask: (proceed, reset) => confirm({
            title: t('common.unsavedChanges.title'),
            message: t('pages.zevSettings.unsavedGuardLeaveMessage'),
            confirmText: t('common.unsavedChanges.discard'),
            cancelText: t('common.unsavedChanges.keepEditing'),
            isDangerous: true,
            onConfirm: proceed,
            onCancel: reset,
        }),
    })

    useEffect(() => {
        if (!selectedZev || selectedZev.id !== selectedZevId) {
            return
        }
        const incoming = mapZevToForm(selectedZev)
        const accepted = acceptedSaveRef.current.get(selectedZevId)
        const isStale = Boolean(accepted && selectedZev.updated_at
            && Date.parse(selectedZev.updated_at) <= Date.parse(accepted.updatedAt)
            && isZevFormDirty(incoming, accepted.form))
        const target = isStale ? accepted!.form : incoming
        if (draft.zevId !== selectedZevId) {
            pendingFocusRef.current = null
            setError(null)
            setFieldErrors({})
            setDraft((previous) => ({ zevId: selectedZevId, epoch: previous.epoch + 1, form: target, baseline: target }))
            return
        }
        if (isDirty) {
            return
        }
        setDraft((previous) => previous.zevId === selectedZevId
            && !isZevFormDirty(previous.form, previous.baseline)
            && isZevFormDirty(previous.baseline, target)
            ? { ...previous, form: target, baseline: target }
            : previous)
    }, [selectedZev, selectedZevId, draft.zevId, isDirty])

    // Publish dirty state for the community switcher in Layout, which lives
    // outside this page and must confirm before dropping the draft.
    useEffect(() => {
        setZevUnsavedDraftGuard(isDirty)
        return () => setZevUnsavedDraftGuard(false)
    }, [isDirty])

    // Browser reload and close use the native prompt; the community switcher
    // separately confirms before changing the selected ZEV.
    useEffect(() => {
        if (!isDirty) {
            return
        }
        const onBeforeUnload = (event: BeforeUnloadEvent) => {
            event.preventDefault()
        }
        window.addEventListener('beforeunload', onBeforeUnload)
        return () => window.removeEventListener('beforeunload', onBeforeUnload)
    }, [isDirty])

    const updateMutation = useMutation({
        mutationFn: ({ id, payload }: { id: string; payload: Partial<ZevInput>; epoch: number }) => updateZev(id, payload),
        onSuccess: (saved: Zev, variables) => {
            const accepted = acceptedSaveRef.current.get(variables.id)
            const isOlder = Boolean(accepted && saved.updated_at
                && Date.parse(saved.updated_at) < Date.parse(accepted.updatedAt))
            if (!isOlder) {
                const mapped = mapZevToForm(saved)
                if (saved.updated_at) {
                    acceptedSaveRef.current.set(variables.id, { updatedAt: saved.updated_at, form: mapped })
                }
                cacheSavedZev(queryClient, saved)
            }
            void queryClient.invalidateQueries({ queryKey: queryKeys.zev.list() })
            void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.readiness(variables.id) })
            void queryClient.invalidateQueries({ queryKey: queryKeys.invoices.readinessList(variables.id) })
            if (isOlder || variables.id !== selectedZevIdRef.current
                || draftRef.current.epoch !== variables.epoch) {
                return
            }
            const mapped = mapZevToForm(saved)
            setDraft((previous) => previous.zevId === variables.id && previous.epoch === variables.epoch
                ? { ...previous, form: mapped, baseline: mapped }
                : previous)
            setEmailEditorRevision((previous) => previous + 1)
            pendingFocusRef.current = null
            setError(null)
            setFieldErrors({})
            pushToast(t('pages.zevSettings.updateSuccess'), 'success')
        },
        onError: (mutationError, variables) => {
            if (variables.id !== selectedZevIdRef.current
                || draftRef.current.epoch !== variables.epoch) {
                return
            }
            setError(formatApiError(mutationError, t('pages.zevSettings.updateFailed')))
            // Route server-side field errors to their tab and focus the first.
            const parsed = parseZevFieldErrors(apiErrorPayload(mutationError))
            if (parsed.length > 0) {
                setFieldErrors(Object.fromEntries(parsed.map(({ field, message }) => [field, message])))
                const first = parsed[0].field
                const targetTab = ZEV_FIELD_TABS[first]
                pendingFocusRef.current = first
                if (targetTab !== tab) {
                    navigateTab(`/zev-settings/${targetTab}`)
                }
            }
        },
    })

    const isPending = updateMutation.isPending
        && updateMutation.variables?.id === selectedZevId
        && updateMutation.variables.epoch === draft.epoch
    // A pending save freezes the draft; success would otherwise drop edits.
    const controlsReadOnly = readOnly || isPending
    // The bar stays mounted while an error shows so a failed save keeps its
    // retry action next to the message on every tab.
    const showSaveBar = isDirty || isPending || error !== null

    useEffect(() => {
        if (!isDirty && error !== null) {
            setError(null)
            setFieldErrors({})
        }
    }, [isDirty, error])

    // Errors and navigation must render, and the save must release disabled
    // controls, before focus can reach the invalid editor.
    useEffect(() => {
        const field = pendingFocusRef.current
        if (!field || !draftIsSelected || controlsReadOnly || ZEV_FIELD_TABS[field] !== tab) {
            return
        }
        pendingFocusRef.current = null
        focusDraftField(field)
    }, [tab, controlsReadOnly, draftIsSelected, fieldErrors])

    const { scope, isCurrent, assertWritable } = useWriteScope({
        selectedZevId,
        accountId: user?.id,
        canWrite: canWriteSelectedCommunity,
        scopeKey: isDisabled ? 'enable' : 'disable',
    }, t('common.error'))
    const lifecycle = { scope, isCurrentSession }

    function lifecycleOptions(change: (id: string) => Promise<Zev>, success: string, failure: string) {
        return {
            mutationFn: (submitted: typeof lifecycle) => {
                assertWritable(submitted.scope)
                if (!submitted.isCurrentSession()) throw new Error(t('common.error'))
                return change(submitted.scope.selectedZevId)
            },
            onSuccess: (saved: Zev, submitted: typeof lifecycle) => {
                if (!submitted.isCurrentSession()) return
                if (isCurrent(submitted.scope)) pushToast(success, 'success')
                // Disabling must revoke the manager's write scope even if the refresh fails.
                cacheSavedZev(queryClient, saved)
                void queryClient.invalidateQueries({ queryKey: queryKeys.zev.list() })
            },
            onError: (error: unknown, submitted: typeof lifecycle) => {
                if (submitted.isCurrentSession() && isCurrent(submitted.scope)) {
                    pushToast(formatApiError(error, failure), 'error')
                }
            },
        }
    }
    const disableMutation = useMutation(lifecycleOptions(disableZev,
        t('pages.zevSettings.lifecycle.disableSuccess'), t('pages.zevSettings.lifecycle.disableFailed')))
    const enableMutation = useMutation(lifecycleOptions(enableZev,
        t('pages.zevSettings.lifecycle.enableSuccess'), t('pages.zevSettings.lifecycle.enableFailed')))

    /** Validate the whole draft, jump to the first invalid field, else save. */
    function attemptSave() {
        if (!selectedZevId || !draftIsSelected || readOnly || isPending) {
            return
        }
        if (!isZevFormDirty(form, baseline)) {
            return
        }
        const violations = validateZevForm(form)
        if (violations.length > 0) {
            setFieldErrors(Object.fromEntries(
                violations.map(({ field, messageKey, limit }) => [field, t(`pages.zevSettings.validation.${messageKey}`, { value: limit })]),
            ))
            const first = violations[0].field
            const targetTab = ZEV_FIELD_TABS[first]
            pendingFocusRef.current = first
            if (targetTab !== tab) {
                navigateTab(`/zev-settings/${targetTab}`)
            }
            return
        }
        updateMutation.mutate({ id: selectedZevId, payload: changedZevFields(form, baseline), epoch: draft.epoch })
    }

    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        attemptSave()
    }

    function discard() {
        pendingFocusRef.current = null
        setDraft((previous) => ({ ...previous, form: previous.baseline }))
        setEmailEditorRevision((previous) => previous + 1)
        setError(null)
        setFieldErrors({})
    }

    function handleTabChange(value: string | null) {
        // The source open beside the energy data list belongs to that tab.
        updateParams((params) => { params.delete('source'); params.delete('team') }, { pathname: `/zev-settings/${value ?? 'general'}` })
    }

    function updateForm(patch: Partial<ZevInput>) {
        if (controlsReadOnly || !draftIsSelected) {
            return
        }
        setDraft((previous) => previous.zevId === selectedZevId
            ? { ...previous, form: { ...previous.form, ...patch } }
            : previous)
        // A field edited after a failed validation revalidates on next save;
        // drop its stale message immediately so it doesn't linger.
        const changed = Object.keys(patch)
        setFieldErrors((previous) => {
            if (!changed.some((key) => previous[key] !== undefined)) {
                return previous
            }
            const next = { ...previous }
            for (const key of changed) {
                delete next[key]
            }
            return next
        })
    }

    // What deactivating does and who can undo it: said once, shown on the card and in the confirmation.
    const disableConsequences = [
        t('pages.zevSettings.lifecycle.disableEffects'),
        t(isAdmin ? 'pages.zevSettings.lifecycle.reactivationAdmin' : 'pages.zevSettings.lifecycle.reactivationNote'),
        t('pages.zevSettings.lifecycle.archiveAdvice'),
    ].join(' ')

    const content = !draftIsSelected ? (
        <PageSkeleton variant="card" />
    ) : (
        <div className="page-stack zev-settings-page">
            {isDisabled && (
                <Notice
                    tone="warning"
                    actions={isAdmin ? (
                        <button
                            className="button button-secondary button-compact"
                            type="button"
                            disabled={enableMutation.isPending}
                            onClick={() => enableMutation.mutate(lifecycle)}
                        >
                            <FontAwesomeIcon icon={faPlay} fixedWidth />
                            {t('pages.zevSettings.lifecycle.enableAction')}
                        </button>
                    ) : undefined}
                >
                    <strong>{t('pages.zevSettings.lifecycle.bannerTitle')}</strong>
                    <p className="m-0">
                        {t('pages.zevSettings.lifecycle.bannerBody', {
                            date: selectedZev?.disabled_at ? formatShortDate(selectedZev.disabled_at, settings) : '',
                        })}
                        {selectedZev?.disabled_reason ? ` ${t('pages.zevSettings.lifecycle.bannerReason', { reason: selectedZev.disabled_reason })}` : ''}
                        {' '}
                        {isAdmin ? t('pages.zevSettings.lifecycle.bannerAdminHint') : t('pages.zevSettings.lifecycle.bannerReadOnly')}
                    </p>
                </Notice>
            )}

            <AppTabs
                value={tab}
                keepMounted={false}
                onChange={handleTabChange}
            >
                <AppTabs.List aria-label={t('pages.zevSettings.title')}>
                    <AppTabs.Tab value="general">{t('pages.zevSettings.tabs.general')}{dirtyTabs.includes('general') && <UnsavedMarker />}</AppTabs.Tab>
                    <AppTabs.Tab value="people">{t('pages.zevSettings.tabs.people')}</AppTabs.Tab>
                    <AppTabs.Tab value="billing">{t('pages.zevSettings.tabs.billingPayment')}{dirtyTabs.includes('billing') && <UnsavedMarker />}</AppTabs.Tab>
                    <AppTabs.Tab value="documents">{t('pages.zevSettings.tabs.documentsEmails')}{dirtyTabs.includes('documents') && <UnsavedMarker />}</AppTabs.Tab>
                    {/* Only while the energy data feature is on (or the link names the tab). */}
                    {(energyData.featureOn || tab === 'energy') && <AppTabs.Tab value="energy">{t('pages.zevSettings.tabs.energyData')}</AppTabs.Tab>}
                    <AppTabs.Tab value="audit">{t('pages.zevSettings.tabs.auditLog')}</AppTabs.Tab>
                    <AppTabs.Tab value="export">{t('pages.zevSettings.tabs.exportTransfer')}</AppTabs.Tab>
                </AppTabs.List>

                <AppTabs.Panel value="general">
                    <section className="card page-stack">
                        <form id="zev-settings-form" className="page-stack" noValidate onSubmit={submit}>
                            <ZevGeneralSettingsFields
                                form={form}
                                group="general"
                                zevId={selectedZevId}
                                readOnly={controlsReadOnly}
                                fieldErrors={fieldErrors}
                                onChange={updateForm}
                            />
                        </form>
                    </section>
                </AppTabs.Panel>

                <AppTabs.Panel value="billing">
                    <section className="card page-stack">
                        <form id="zev-settings-form" className="page-stack" noValidate onSubmit={submit}>
                            <ZevGeneralSettingsFields
                                form={form}
                                group="billing"
                                zevId={selectedZevId}
                                readOnly={controlsReadOnly}
                                fieldErrors={fieldErrors}
                                onChange={updateForm}
                            />
                        </form>
                    </section>
                </AppTabs.Panel>

                <AppTabs.Panel value="documents">
                    <section className="card page-stack">
                        <form id="zev-settings-form" className="inline-form page-stack" noValidate onSubmit={submit}>
                            <ZevEmailTemplateFields
                                key={`${selectedZevId}:${draft.epoch}`}
                                subjectTemplate={form.email_subject_template ?? ''}
                                bodyTemplate={form.email_body_template ?? ''}
                                savedSubjectTemplate={baseline.email_subject_template ?? ''}
                                savedBodyTemplate={baseline.email_body_template ?? ''}
                                resetRevision={emailEditorRevision}
                                language={form.invoice_language ?? 'de'}
                                fieldErrors={fieldErrors}
                                readOnly={controlsReadOnly}
                                onSubjectTemplateChange={(value) =>
                                    updateForm({ email_subject_template: value })
                                }
                                onBodyTemplateChange={(value) =>
                                    updateForm({ email_body_template: value })
                                }
                            />

                            <ZevGeneralSettingsFields
                                form={form}
                                group="documents"
                                zevId={selectedZevId}
                                readOnly={controlsReadOnly}
                                fieldErrors={fieldErrors}
                                onChange={updateForm}
                            />
                        </form>
                    </section>
                </AppTabs.Panel>

                <AppTabs.Panel value="people">
                    <DraftNavigationContext.Provider value={registerTabDraft}>
                        <ZevPeopleSection
                            key={`${user?.id}:${selectedZevId}:${canWriteSelectedCommunity}`}
                            zevId={selectedZevId}
                            canManage={canWriteSelectedCommunity}
                            communityName={selectedZev?.name}
                            sharedTeam={tab === 'people' ? searchParams.get('team') : null}
                            clearSharedTeam={() => updateParams(params => params.delete('team'))}
                        />
                    </DraftNavigationContext.Provider>
                </AppTabs.Panel>


                <AppTabs.Panel value="energy">
                    <DraftNavigationContext.Provider value={registerTabDraft}>
                        <ZevEnergySources key={`${user?.id}:${selectedZevId}:${canWriteSelectedCommunity}`} zevId={selectedZevId} canManage={canWriteSelectedCommunity} />
                    </DraftNavigationContext.Provider>
                </AppTabs.Panel>

                <AppTabs.Panel value="audit">
                    <AuditLogsPage scope="owner" embedded />
                </AppTabs.Panel>

                <AppTabs.Panel value="export">
                    <section className="card page-stack">
                        <div>
                            <h3 className="mt-0">{t('zevTransfer.archiveTitle')}</h3>
                            <p className="muted m-0">
                                {t('zevTransfer.exportSectionDescription', { name: selectedZev.name })}
                                {' '}
                                {t('zevTransfer.importNote')}
                                {isAdmin && (
                                    <>
                                        {' '}
                                        <Link className="text-link" to="/admin/zevs">{t('zevTransfer.importLink')}</Link>
                                    </>
                                )}
                            </p>
                        </div>
                        <div className="actions-row actions-row-wrap">
                            <button
                                className={`button ${showSaveBar ? 'button-secondary' : 'button-primary'}`}
                                type="button"
                                onClick={() => setShowExportModal(true)}
                            >
                                <FontAwesomeIcon icon={faDownload} fixedWidth />
                                {t('zevTransfer.exportAction')}
                            </button>
                        </div>
                    </section>

                    {!isDisabled && canWriteSelectedCommunity && (
                        <section className="card page-stack">
                            <div>
                                <h3 className="mt-0">{t('pages.zevSettings.lifecycle.disableSectionTitle')}</h3>
                                <p className="muted m-0">{disableConsequences}</p>
                            </div>
                            <div className="actions-row">
                                {/* Rare and destructive: quiet until hovered, the solid red one is the confirmation. */}
                                <button
                                    className="button button-secondary button-destructive"
                                    type="button"
                                    disabled={disableMutation.isPending || dialogLoading}
                                    onClick={() => confirm({
                                        title: t('pages.zevSettings.lifecycle.disableTitle'),
                                        message: `${t('pages.zevSettings.lifecycle.disableQuestion', { name: selectedZev.name })} ${disableConsequences}`,
                                        confirmText: t('pages.zevSettings.lifecycle.disableConfirm'),
                                        isDangerous: true,
                                        onConfirm: () => disableMutation.mutate(lifecycle),
                                    })}
                                >
                                    <FontAwesomeIcon icon={faBan} fixedWidth />
                                    {t('pages.zevSettings.lifecycle.disableAction')}
                                </button>
                            </div>
                        </section>
                    )}
                </AppTabs.Panel>
            </AppTabs>

            {showSaveBar && (
                <div className="zev-settings-save-bar" role="region" aria-label={t('pages.zevSettings.saveBarLabel')}>
                    <span className="zev-settings-save-bar-text" role="status">
                        {isPending
                            ? t('pages.zevSettings.saving')
                            : dirtyTabs.length > 0
                                ? t('pages.zevSettings.unsavedIn', { tabs: dirtyTabs.map((name) => t(TAB_LABEL_KEYS[name])).join(', ') })
                                : t('pages.zevSettings.unsavedChanges')}
                    </span>
                    <div className="actions-row actions-row-wrap">
                        <button
                            className="button button-secondary"
                            type="button"
                            disabled={isPending}
                            onClick={discard}
                        >
                            {t('pages.zevSettings.discardChanges')}
                        </button>
                        <button
                            className="button button-primary"
                            type={OUTSIDE_THE_FORM.has(tab) ? 'button' : 'submit'}
                            form={OUTSIDE_THE_FORM.has(tab) ? undefined : 'zev-settings-form'}
                            disabled={readOnly || isPending || !isDirty}
                            onClick={OUTSIDE_THE_FORM.has(tab) ? attemptSave : undefined}
                        >
                            {t('pages.zevSettings.saveChanges')}
                        </button>
                    </div>
                    {error && <div className="error-banner zev-settings-save-bar-error" role="alert">{error}</div>}
                </div>
            )}

            {dialog && (
                <ConfirmDialog
                    {...dialog}
                    isLoading={dialogLoading}
                    onConfirm={handleConfirm}
                    onCancel={handleCancel}
                />
            )}

            <DraftNavigationContext.Provider value={registerTabDraft}>
                <ZevExportModal
                    isOpen={tab === 'export' && showExportModal}
                    zevId={selectedZevId}
                    zevName={selectedZev.name}
                    onClose={() => setShowExportModal(false)}
                />
            </DraftNavigationContext.Provider>
        </div>
    )

    return (
        <div className="page-stack">
            <PageHeader
                eyebrow={selectedZev?.name}
                communitySwitch
                scopeNote={scopeNote}
                title={t('pages.zevSettings.title')}
                documentTitle={`${t(TAB_LABEL_KEYS[tab])} · ${t('pages.zevSettings.title')}`}
                description={t('pages.zevSettings.description')}
            />
            <ScopeGuard skeleton="card">{content}</ScopeGuard>
        </div>
    )
}
