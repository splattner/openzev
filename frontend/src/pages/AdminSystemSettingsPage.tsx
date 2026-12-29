import { IconActionButton } from '../components/IconActionButton'
import { SortableHeader, useTableSorting } from '../components/tableSorting'
import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Switch } from '@mantine/core'
import { AppTabs } from '../components/AppTabs'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faCheck, faPen, faPlus, faTrash, faXmark } from '@fortawesome/free-solid-svg-icons'
import { usePageNavigation } from '../lib/usePageNavigation'
import { useTranslation } from 'react-i18next'
import { Badge } from '../components/Badge'
import {
    createOAuthProviderConfig,
    deleteOAuthProviderConfig,
    fetchFeatureFlags,
    fetchOAuthProviderConfigs,
    updateAppSettings,
    updateFeatureFlag,
    updateOAuthProviderConfig,
} from '../lib/api/auth'
import { apiErrorPayload, formatApiError, onAuthError } from '../lib/api/errors'
import { queryKeys } from '../lib/api/queryKeys'
import {
    DATE_TIME_FORMAT_OPTIONS,
    LONG_DATE_FORMAT_OPTIONS,
    SHORT_DATE_FORMAT_OPTIONS,
    formatDateByPattern,
    formatDateTime,
    useAppSettings,
} from '../lib/appSettings'
import { useToast } from '../lib/toast'
import type { AppSettings, AppSettingsInput, DateTimeFormat, LongDateFormat, OAuthProviderConfig, OAuthProviderConfigInput, ShortDateFormat } from '../types/api'
import { ConfirmDialog, consumeReportedError, useConfirmDialog } from '../components/ConfirmDialog'
import { FormModal } from '../components/FormModal'
import { BackupSettingsSection } from '../features/backups/BackupSettingsSection'
import { AnalyticsPrivacySection } from '../features/settings/AnalyticsPrivacySection'
import { InstallationStatisticsSection } from '../features/settings/InstallationStatisticsSection'
import { MfaPolicySection } from '../features/settings/MfaPolicySection'
import { PrivacySettingsSection } from '../features/settings/PrivacySettingsSection'
import { VatSettingsSection } from '../features/settings/VatSettingsSection'
import { PageHeader } from '../components/PageHeader'
import { FormModalCancelButton } from '../components/FormModalFooter'
import { Notice, QueryErrorNotice } from '../components/Notice'
import { DraftNavigationContext, useDraftConfirm, useDraftNavigationScope } from '../components/useDraftGuard'
import { PageSkeleton } from '../components/PageSkeleton'
import { EmptyState } from '../components/EmptyState'

type SystemSettingsTab = 'regional' | 'features' | 'oauth' | 'security' | 'privacy' | 'vat' | 'backup'
const REGIONAL_FIELDS = ['date_format_short', 'date_format_long', 'date_time_format'] as const
type RegionalDraft = Pick<AppSettingsInput, typeof REGIONAL_FIELDS[number]>

// A refresh can confirm a save whose response never reached the page.
function unconfirmedEdits(draft: RegionalDraft, settings: RegionalDraft) {
    let next = draft
    for (const field of REGIONAL_FIELDS) {
        if (draft[field] === undefined || draft[field] !== settings[field]) continue
        if (next === draft) next = { ...draft }
        delete next[field]
    }
    return next
}

const EMPTY_OAUTH_FORM: OAuthProviderConfigInput = {
    name: '',
    display_name: '',
    client_id: '',
    client_secret: '',
    authorization_url: '',
    token_url: '',
    userinfo_url: '',
    redirect_url: '',
    scope: 'openid email profile',
    enabled: true,
    require_mfa_claim: false,
    trust_missing_email_verified: false,
}

const TAB_ORDER: SystemSettingsTab[] = ['regional', 'features', 'oauth', 'security', 'privacy', 'vat', 'backup']

function getValidTab(value: string | null): SystemSettingsTab {
    return TAB_ORDER.includes(value as SystemSettingsTab) ? (value as SystemSettingsTab) : 'regional'
}

export function AdminSystemSettingsPage() {
    const { t } = useTranslation()
    const { searchParams, updateParams } = usePageNavigation()
    const queryClient = useQueryClient()
    const { pushToast } = useToast()
    const { settings, hasSettings, query, isError: appSettingsError, applySettings } = useAppSettings()
    const regionalSection = useRef<HTMLElement>(null)
    const restoreFocus = useRef<'retry' | 'save' | null>(null)
    const showLoadError = appSettingsError || (!hasSettings && query.isFetched && !query.isPaused)
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()

    const activeTab = getValidTab(searchParams.get('tab'))
    const [trackingRestore, setTrackingRestore] = useState(false)

    // Keep only edits locally so a refresh can update the other formats.
    const [regionalDraft, setRegionalDraft] = useState<RegionalDraft>({})
    const regionalForm = { ...settings, ...regionalDraft }
    const regionalDirty = Object.keys(regionalDraft).length > 0

    useEffect(() => {
        if (hasSettings) setRegionalDraft(previous => unconfirmedEdits(previous, settings))
    }, [hasSettings, settings])

    const [showOAuthForm, setShowOAuthForm] = useState(false)
    const [oauthEditTarget, setOauthEditTarget] = useState<OAuthProviderConfig | null>(null)
    const [oauthForm, setOauthForm] = useState<OAuthProviderConfigInput>(EMPTY_OAUTH_FORM)
    const [oauthFormError, setOauthFormError] = useState<unknown>(null)
    const tokenUrlInput = useRef<HTMLInputElement>(null)
    const staticVerifier = apiErrorPayload(oauthFormError)?.code === 'oauth_static_verifier'

    const featureFlagsQuery = useQuery({
        queryKey: queryKeys.auth.featureFlags(),
        queryFn: fetchFeatureFlags,
    })

    const oauthProvidersQuery = useQuery({
        queryKey: queryKeys.auth.oauthProviderConfigs(),
        queryFn: fetchOAuthProviderConfigs,
    })

    const saveRegionalMutation = useMutation({
        mutationFn: updateAppSettings,
        onSuccess: (data, submitted) => {
            if (!applySettings(data)) return
            // A newer read can supersede only some of the submitted formats.
            const latest = queryClient.getQueryData<AppSettings>(queryKeys.auth.appSettings())
            const remaining = unconfirmedEdits(submitted, latest ?? data)
            setRegionalDraft(remaining)
            if (!Object.keys(remaining).length) pushToast(t('adminSystemSettings.regional.updated'), 'success')
        },
    })

    useEffect(() => {
        const action = restoreFocus.current
        if (!action) return
        if (action === 'retry' ? query.isFetching || query.isPaused : saveRegionalMutation.isPending) return
        restoreFocus.current = null
        if (document.activeElement !== document.body) return
        const section = regionalSection.current
        const selector = action === 'save' ? 'form button[type="submit"]:enabled' : showLoadError ? 'button' : 'select'
        const target = section?.querySelector<HTMLElement>(selector) ?? section?.querySelector('select')
        target?.focus()
    }, [query.isFetching, query.isPaused, saveRegionalMutation.isPending, showLoadError])

    const regionalGuard = useDraftConfirm({
        dirty: regionalDirty, saving: saveRegionalMutation.isPending, confirm, bypass: useRef(false),
    })
    const registerDraft = useDraftNavigationScope({
        shouldBlock: ({ currentLocation, nextLocation }) =>
            currentLocation.pathname !== nextLocation.pathname && regionalGuard.isActive(),
        ask: regionalGuard.ask,
        additionalMessage: t('adminSystemSettings.regional.unsaved'),
    })

    const featureToggleMutation = useMutation({
        mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) => updateFeatureFlag(id, { enabled }),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.featureFlags() })
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.credentials() })
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.allCredentialsRoot })
            void queryClient.invalidateQueries({ queryKey: queryKeys.zev.buildingMapTiles() })
            // A flag decides what the shell offers and what the health tab reports; the energy data
            // flag in particular drives the eligibility check, the sources and the meters' status chip.
            void queryClient.invalidateQueries({ queryKey: queryKeys.feasibility.enabled() })
            void queryClient.invalidateQueries({ queryKey: queryKeys.live.enabled() })
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.systemHealth() })
            void queryClient.invalidateQueries({ queryKey: queryKeys.metering.supplementaryEligible() })
            void queryClient.invalidateQueries({ queryKey: queryKeys.metering.supplementarySources() })
            void queryClient.invalidateQueries({ queryKey: ['metering', 'points'] })
            pushToast(t('features.updated'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error), 'error'),
    })

    const createOAuthMutation = useMutation({
        mutationFn: (payload: OAuthProviderConfigInput) => createOAuthProviderConfig(payload),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.oauthProviderConfigs() })
            pushToast(t('adminOAuth.createSuccess'), 'success')
            closeOAuthForm()
        },
        onError: onAuthError(setOauthFormError),
    })

    const updateOAuthMutation = useMutation({
        mutationFn: ({ id, payload }: { id: number; payload: Partial<OAuthProviderConfigInput> }) => updateOAuthProviderConfig(id, payload),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.oauthProviderConfigs() })
            pushToast(t('adminOAuth.updateSuccess'), 'success')
            closeOAuthForm()
        },
        onError: onAuthError(setOauthFormError),
    })

    const deleteOAuthMutation = useMutation({
        mutationFn: (id: number) => deleteOAuthProviderConfig(id),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.oauthProviderConfigs() })
            pushToast(t('adminOAuth.deleteSuccess'), 'success')
        },
        onError: onAuthError((error) => pushToast(formatApiError(error), 'error')),
    })

    const previewDate = '2026-03-18'
    const previewDateTime = '2026-03-18T14:35:00Z'
    const flags = featureFlagsQuery.data ?? []
    const flagDescriptions: Record<string, string> = {
        analytics_tokens_enabled: t('features.analyticsTokens'),
        feasibility_calculator_enabled: t('features.feasibilityCalculator'),
        live_energy_data_enabled: t('features.liveEnergyData'),
        mcp_server_enabled: t('features.mcpServer'),
        participant_geocoding_enabled: t('features.geocoding'),
        price_feed_enabled: t('features.priceFeed'),
        supplementary_energy_data_enabled: t('features.supplementaryEnergyData'),
        zev_self_registration_enabled: t('features.selfRegistration'),
    }
    const providers = oauthProvidersQuery.data ?? []
    const providerSort = useTableSorting(providers, {
        colName: row => row.display_name,
        colClientId: row => row.client_id,
        colRedirectUrl: row => row.redirect_url,
        colScope: row => row.scope,
        colEnabled: row => Number(row.enabled),
    })

    const oauthMutationPending = createOAuthMutation.isPending || updateOAuthMutation.isPending
    useEffect(() => {
        if (!staticVerifier || oauthMutationPending) return
        tokenUrlInput.current?.focus({ preventScroll: true })
        tokenUrlInput.current?.scrollIntoView?.({ block: 'center' })
    }, [staticVerifier, oauthMutationPending])

    function setActiveTab(tab: SystemSettingsTab) {
        updateParams(params => {
            if (tab === 'regional') params.delete('tab')
            else params.set('tab', tab)
        }, { replace: false })
    }

    function openCreateOAuthForm() {
        setOauthEditTarget(null)
        setOauthForm(EMPTY_OAUTH_FORM)
        setOauthFormError(null)
        setShowOAuthForm(true)
    }

    function openEditOAuthForm(provider: OAuthProviderConfig) {
        setOauthEditTarget(provider)
        setOauthForm({
            name: provider.name,
            display_name: provider.display_name,
            client_id: provider.client_id,
            client_secret: '',
            authorization_url: provider.authorization_url,
            token_url: provider.token_url,
            userinfo_url: provider.userinfo_url,
            redirect_url: provider.redirect_url,
            scope: provider.scope,
            enabled: provider.enabled,
            require_mfa_claim: provider.require_mfa_claim,
            trust_missing_email_verified: provider.trust_missing_email_verified,
        })
        setOauthFormError(null)
        setShowOAuthForm(true)
    }

    function closeOAuthForm() {
        setShowOAuthForm(false)
        setOauthEditTarget(null)
        setOauthForm(EMPTY_OAUTH_FORM)
        setOauthFormError(null)
    }

    function handleOAuthChange(event: ChangeEvent<HTMLInputElement>) {
        const { name, value, type, checked } = event.target
        if (name === 'token_url' && staticVerifier) setOauthFormError(null)
        setOauthForm((previous) => ({
            ...previous,
            [name]: type === 'checkbox' ? checked : value,
        }))
    }

    function editRegional<K extends keyof RegionalDraft>(field: K, value: RegionalDraft[K]) {
        if (!saveRegionalMutation.isIdle) saveRegionalMutation.reset()
        setRegionalDraft(previous => unconfirmedEdits({ ...previous, [field]: value }, settings))
    }

    function submitRegionalSettings(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (!hasSettings || !regionalDirty || saveRegionalMutation.isPending) return
        if (event.currentTarget.contains(document.activeElement)) restoreFocus.current = 'save'
        saveRegionalMutation.mutate(regionalDraft)
    }

    function submitOAuthForm(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        setOauthFormError(null)
        const payload = { ...oauthForm }
        if (oauthEditTarget && !payload.client_secret) {
            delete payload.client_secret
        }
        if (oauthEditTarget) {
            updateOAuthMutation.mutate({ id: oauthEditTarget.id, payload })
            return
        }
        createOAuthMutation.mutate(payload)
    }

    function confirmDeleteOAuthProvider(provider: OAuthProviderConfig) {
        confirm({
            title: t('adminOAuth.deleteConfirmTitle'),
            message: t('adminOAuth.deleteConfirmMessage', { name: provider.display_name }),
            confirmText: t('common.delete'),
            cancelText: t('common.cancel'),
            isDangerous: true,
            onConfirm: () => consumeReportedError(deleteOAuthMutation.mutateAsync(provider.id)),
        })
    }

    const page = (
        <div className="page-stack">
            <PageHeader
                eyebrow={t('nav.platformScope')}
                title={t('adminSystemSettings.title')}
                description={t('adminSystemSettings.description')}
            />

            <AppTabs
                value={activeTab}
                onChange={(value) => setActiveTab(getValidTab(value ?? 'regional'))}
                keepMounted={false}
                keepMountedMode="display-none"
            >
                <AppTabs.List aria-label={t('adminSystemSettings.title')}>
                    <AppTabs.Tab value="regional">{t('adminSystemSettings.tabs.regional.label')}</AppTabs.Tab>
                    <AppTabs.Tab value="features">{t('adminSystemSettings.tabs.features.label')}</AppTabs.Tab>
                    <AppTabs.Tab value="oauth">{t('adminSystemSettings.tabs.oauth.label')}</AppTabs.Tab>
                    <AppTabs.Tab value="security">{t('adminSystemSettings.tabs.security.label')}</AppTabs.Tab>
                    <AppTabs.Tab value="privacy">{t('adminSystemSettings.tabs.privacy.label')}</AppTabs.Tab>
                    <AppTabs.Tab value="vat">{t('adminSystemSettings.tabs.vat.label')}</AppTabs.Tab>
                    <AppTabs.Tab value="backup">{t('adminSystemSettings.tabs.backup.label')}</AppTabs.Tab>
                </AppTabs.List>

                <AppTabs.Panel value="regional">
                <section ref={regionalSection} className="card">
                    <h3 className="mt-0">{t('adminSystemSettings.regional.title')}</h3>
                    {!hasSettings && !showLoadError && (
                        <p role="status" className="muted m-0">
                            {t(query.isPaused ? 'adminSystemSettings.regional.offline' : 'adminSystemSettings.regional.loading')}
                        </p>
                    )}
                    {showLoadError && (
                        <QueryErrorNotice
                            query={query}
                            messageKey="adminSystemSettings.regional.loadError"
                            beforeRetry={() => { restoreFocus.current = 'retry' }}
                        />
                    )}
                    {hasSettings && (
                        <form
                            onSubmit={submitRegionalSettings}
                            className={appSettingsError ? 'page-stack mt-1' : 'page-stack'}
                            aria-busy={saveRegionalMutation.isPending || undefined}
                        >
                            <label>
                                <span>{t('adminSystemSettings.regional.shortDate')}</span>
                                <select
                                    value={regionalForm.date_format_short}
                                    disabled={saveRegionalMutation.isPending}
                                    onChange={event => editRegional('date_format_short', event.target.value as ShortDateFormat)}
                                >
                                    {SHORT_DATE_FORMAT_OPTIONS.map((option) => (
                                        <option key={option.value} value={option.value}>{option.label}</option>
                                    ))}
                                </select>
                            </label>

                            <label>
                                <span>{t('adminSystemSettings.regional.longDate')}</span>
                                <select
                                    value={regionalForm.date_format_long}
                                    disabled={saveRegionalMutation.isPending}
                                    onChange={event => editRegional('date_format_long', event.target.value as LongDateFormat)}
                                >
                                    {LONG_DATE_FORMAT_OPTIONS.map((option) => (
                                        <option key={option.value} value={option.value}>{option.label}</option>
                                    ))}
                                </select>
                            </label>

                            <label>
                                <span>{t('adminSystemSettings.regional.dateTime')}</span>
                                <select
                                    value={regionalForm.date_time_format}
                                    disabled={saveRegionalMutation.isPending}
                                    onChange={event => editRegional('date_time_format', event.target.value as DateTimeFormat)}
                                >
                                    {DATE_TIME_FORMAT_OPTIONS.map((option) => (
                                        <option key={option.value} value={option.value}>{option.label}</option>
                                    ))}
                                </select>
                            </label>

                            <div className="card regional-preview">
                                <h3 className="mt-0">{t('adminSystemSettings.regional.previewTitle')}</h3>
                                <p>
                                    <strong>{t('adminSystemSettings.regional.previewShort')}</strong> {formatDateByPattern(previewDate, regionalForm.date_format_short)}
                                </p>
                                <p>
                                    <strong>{t('adminSystemSettings.regional.previewLong')}</strong> {formatDateByPattern(previewDate, regionalForm.date_format_long)}
                                </p>
                                <p>
                                    <strong>{t('adminSystemSettings.regional.previewDateTime')}</strong> {formatDateTime(previewDateTime, regionalForm)}
                                </p>
                            </div>

                            {regionalDirty && saveRegionalMutation.isError && (
                                <Notice tone="error">{t('adminSystemSettings.regional.updateFailed')}</Notice>
                            )}
                            {regionalDirty && saveRegionalMutation.isSuccess && (
                                <Notice tone="warning" actions={
                                    <button type="button" className="button button-secondary button-compact" onClick={() => {
                                        setRegionalDraft({})
                                        regionalSection.current?.querySelector('select')?.focus()
                                    }}>
                                        {t('common.unsavedChanges.discard')}
                                    </button>
                                }>
                                    {t('adminSystemSettings.regional.superseded')}
                                </Notice>
                            )}
                            <div className="actions-row actions-row-end actions-row-wrap">
                                <button className="button button-primary" type="submit" disabled={!regionalDirty || saveRegionalMutation.isPending}>
                                    <FontAwesomeIcon icon={faCheck} fixedWidth />
                                    {saveRegionalMutation.isPending ? t('common.saving') : t('adminSystemSettings.regional.save')}
                                </button>
                            </div>
                        </form>
                    )}
                </section>
                </AppTabs.Panel>

                <AppTabs.Panel value="security">
                    <div className="page-stack">
                        <MfaPolicySection />
                        <AnalyticsPrivacySection />
                    </div>
                </AppTabs.Panel>

                <AppTabs.Panel value="privacy">
                    <PrivacySettingsSection confirm={confirm} />
                    <InstallationStatisticsSection />
                </AppTabs.Panel>

                <AppTabs.Panel value="features">
                <section className="card feature-flags">
                    <h3 className="mt-0">{t('features.title')}</h3>

                    {featureFlagsQuery.isLoading && <PageSkeleton variant="tableRows" />}
                    {featureFlagsQuery.isError && !featureFlagsQuery.data && (
                        <Notice tone="error" onRetry={() => void featureFlagsQuery.refetch()} isRetrying={featureFlagsQuery.isFetching}>
                            {t('features.loadError')}
                        </Notice>
                    )}
                    {featureFlagsQuery.isSuccess && flags.length === 0 && <EmptyState titleKey="features.emptyTitle" />}

                    {flags.length > 0 && (
                        <div className="table-scroll">
                            <table className="data-table">
                                <thead>
                                    <tr>
                                        <th>{t('features.name')}</th>
                                        <th>{t('features.descriptionCol')}</th>
                                        <th className="feature-toggle-col">{t('features.enabled')}</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {flags.map((flag) => (
                                        <tr key={flag.id}>
                                            <td><code>{flag.name}</code></td>
                                            <td id={`feature-description-${flag.id}`}>
                                                {Object.hasOwn(flagDescriptions, flag.name)
                                                    ? flagDescriptions[flag.name]
                                                    : flag.description || <span className="muted">—</span>}
                                                {flag.controlled_by_env ? (
                                                    <small className="muted feature-flag-note">
                                                        {t('features.controlledByEnv', { variable: `FEATURE_${flag.name.toUpperCase()}` })}
                                                    </small>
                                                ) : flag.follows_default ? (
                                                    <small className="muted feature-flag-note">{t('features.followsDefault')}</small>
                                                ) : null}
                                            </td>
                                            <td>
                                                {/* The app's one switch (Mantine), as in every other settings form. */}
                                                <Switch
                                                    checked={flag.enabled}
                                                    disabled={featureToggleMutation.isPending || flag.controlled_by_env}
                                                    onChange={() => featureToggleMutation.mutate({ id: flag.id, enabled: !flag.enabled })}
                                                    label={flag.enabled ? t('features.on') : t('features.off')}
                                                    aria-label={flag.name}
                                                    aria-describedby={`feature-description-${flag.id}`}
                                                />
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </section>
                </AppTabs.Panel>

                <AppTabs.Panel value="oauth">
                <div className="table-card">
                    <div className="actions-row actions-row-wrap actions-row-between oauth-toolbar">
                        <div className="settings-intro">
                            <h3>{t('adminOAuth.providersTitle')}</h3>
                            <p className="muted m-0">{t('adminOAuth.description')}</p>
                        </div>
                        <button type="button" className="button button-primary" onClick={openCreateOAuthForm}>
                            <FontAwesomeIcon icon={faPlus} fixedWidth />
                            {t('adminOAuth.addProvider')}
                        </button>
                    </div>

                    {oauthProvidersQuery.isLoading && <PageSkeleton variant="tableRows" />}
                    {oauthProvidersQuery.isError && !oauthProvidersQuery.data && (
                        <Notice tone="error" onRetry={() => void oauthProvidersQuery.refetch()} isRetrying={oauthProvidersQuery.isFetching}>
                            {t('adminSystemSettings.oauth.loadError')}
                        </Notice>
                    )}
                    {oauthProvidersQuery.isSuccess && providers.length === 0 && <EmptyState titleKey="adminOAuth.emptyTitle" />}

                    {providers.length > 0 && (
                        <div className="table-scroll">
                            <table className="data-table">
                                <thead>
                                    <tr>
                                        <SortableHeader {...providerSort.header('colName')}>{t('adminOAuth.colName')}</SortableHeader>
                                        <SortableHeader {...providerSort.header('colClientId')}>{t('adminOAuth.colClientId')}</SortableHeader>
                                        <SortableHeader {...providerSort.header('colRedirectUrl')}>{t('adminOAuth.colRedirectUrl')}</SortableHeader>
                                        <SortableHeader {...providerSort.header('colScope')}>{t('adminOAuth.colScope')}</SortableHeader>
                                        <SortableHeader {...providerSort.header('colEnabled')} className="oauth-enabled-col">{t('adminOAuth.colEnabled')}</SortableHeader>
                                        <th>{t('common.actions')}</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {providerSort.rows.map((provider) => (
                                        <tr key={provider.id}>
                                            <td>
                                                <strong>{provider.display_name}</strong>
                                                <br />
                                                <code className="oauth-code">{provider.name}</code>
                                            </td>
                                            <td><code className="oauth-code">{provider.client_id}</code></td>
                                            <td>
                                                <code className="oauth-code oauth-code-url">{provider.redirect_url}</code>
                                            </td>
                                            <td className="oauth-scope">{provider.scope}</td>
                                            <td className="oauth-enabled-col">
                                                <Badge tone={provider.enabled ? 'success' : 'neutral'}>
                                                    {provider.enabled ? t('common.yes') : t('common.no')}
                                                </Badge>
                                            </td>
                                            <td className="actions-cell">
                                                <div className="actions-cell-content">
                                                    <IconActionButton
                                                        label={t('common.editNamed', { name: provider.display_name })}
                                                        onClick={() => openEditOAuthForm(provider)}
                                                    >
                                                        <FontAwesomeIcon icon={faPen} fixedWidth />
                                                    </IconActionButton>
                                                    <IconActionButton
                                                        label={t('common.deleteNamed', { name: provider.display_name })} danger
                                                        onClick={() => confirmDeleteOAuthProvider(provider)}
                                                        disabled={deleteOAuthMutation.isPending || dialogLoading}
                                                    >
                                                        <FontAwesomeIcon icon={faTrash} fixedWidth />
                                                    </IconActionButton>
                                                </div>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </div>
                </AppTabs.Panel>

                <AppTabs.Panel value="vat"><VatSettingsSection /></AppTabs.Panel>

                <AppTabs.Panel value="backup" keepMounted={trackingRestore}>
                    <BackupSettingsSection onTrackingRestore={setTrackingRestore} />
                </AppTabs.Panel>
            </AppTabs>

            <FormModal
                isOpen={showOAuthForm}
                title={oauthEditTarget ? t('adminOAuth.editTitle') : t('adminOAuth.createTitle')}
                onClose={closeOAuthForm}
                saving={oauthMutationPending}
            >
                <form onSubmit={submitOAuthForm} className="page-stack" inert={oauthMutationPending}>
                    <label>
                        <span>{t('adminOAuth.fieldName')}</span>
                        <input
                            type="text"
                            name="name"
                            value={oauthForm.name}
                            onChange={handleOAuthChange}
                            placeholder="github"
                            required
                            disabled={!!oauthEditTarget}
                        />
                        <small className="muted">{t('adminOAuth.fieldNameHint')}</small>
                    </label>

                    <label>
                        <span>{t('adminOAuth.fieldDisplayName')}</span>
                        <input type="text" name="display_name" value={oauthForm.display_name} onChange={handleOAuthChange} placeholder="GitHub" required />
                    </label>

                    <label>
                        <span>{t('adminOAuth.fieldClientId')}</span>
                        <input type="text" name="client_id" value={oauthForm.client_id} onChange={handleOAuthChange} required autoComplete="off" />
                    </label>

                    <label>
                        <span>{t('adminOAuth.fieldClientSecret')}</span>
                        <input type="password" name="client_secret" value={oauthForm.client_secret} onChange={handleOAuthChange} required={!oauthEditTarget} autoComplete="new-password" />
                        {oauthEditTarget && oauthEditTarget.has_client_secret && (
                            <small className="muted">{t('adminOAuth.fieldClientSecretHint')}</small>
                        )}
                    </label>

                    <label>
                        <span>{t('adminOAuth.fieldAuthorizationUrl')}</span>
                        <input
                            type="url"
                            name="authorization_url"
                            value={oauthForm.authorization_url}
                            onChange={handleOAuthChange}
                            placeholder="https://provider.example.com/oauth/authorize"
                            required
                        />
                    </label>

                    <label>
                        <span>{t('adminOAuth.fieldTokenUrl')}</span>
                        <input
                            type="url"
                            name="token_url"
                            ref={tokenUrlInput}
                            aria-invalid={staticVerifier}
                            aria-describedby={staticVerifier ? 'oauth-token-url-error' : undefined}
                            value={oauthForm.token_url}
                            onChange={handleOAuthChange}
                            placeholder="https://provider.example.com/oauth/token"
                            required
                        />
                        {staticVerifier && (
                            <small id="oauth-token-url-error" className="field-error" role="alert">
                                {t('adminOAuth.staticVerifier')}
                            </small>
                        )}
                    </label>

                    {oauthEditTarget?.has_client_secret && !oauthForm.client_secret?.trim()
                        && oauthForm.token_url.trim() && oauthForm.token_url.trim() !== oauthEditTarget.token_url && (
                        <Notice tone="warning" role="status">{t('adminOAuth.tokenDestinationWarning')}</Notice>
                    )}

                    <label>
                        <span>{t('adminOAuth.fieldUserinfoUrl')}</span>
                        <input
                            type="url"
                            name="userinfo_url"
                            value={oauthForm.userinfo_url}
                            onChange={handleOAuthChange}
                            placeholder="https://provider.example.com/oauth/userinfo"
                            required
                        />
                    </label>

                    <label>
                        <span>{t('adminOAuth.fieldRedirectUrl')}</span>
                        <input
                            type="url"
                            name="redirect_url"
                            value={oauthForm.redirect_url}
                            onChange={handleOAuthChange}
                            placeholder="https://app.example.com/api/v1/auth/oauth/callback/github/"
                        />
                        <small className="muted">{t('adminOAuth.fieldRedirectUrlHint')}</small>
                    </label>

                    <label>
                        <span>{t('adminOAuth.fieldScope')}</span>
                        <input type="text" name="scope" value={oauthForm.scope} onChange={handleOAuthChange} required />
                    </label>

                    <Switch
                        name="enabled"
                        checked={oauthForm.enabled}
                        onChange={(event) => {
                            const checked = event.currentTarget.checked
                            setOauthForm((previous) => ({ ...previous, enabled: checked }))
                        }}
                        label={t('adminOAuth.fieldEnabled')}
                    />

                    <Switch
                        name="require_mfa_claim"
                        checked={oauthForm.require_mfa_claim}
                        onChange={(event) => {
                            const checked = event.currentTarget.checked
                            setOauthForm((previous) => ({ ...previous, require_mfa_claim: checked }))
                        }}
                        label={t('adminOAuth.fieldRequireMfaClaim')}
                    />
                    <small className="muted">{t('adminOAuth.fieldRequireMfaClaimHint')}</small>

                    <Switch
                        name="trust_missing_email_verified"
                        checked={oauthForm.trust_missing_email_verified}
                        onChange={(event) => {
                            const checked = event.currentTarget.checked
                            setOauthForm((previous) => ({ ...previous, trust_missing_email_verified: checked }))
                        }}
                        label={t('adminOAuth.fieldTrustMissingEmailVerified')}
                    />
                    <small className="muted">{t('adminOAuth.fieldTrustMissingEmailVerifiedHint')}</small>

                    {oauthFormError != null && !staticVerifier && <Notice tone="error">{formatApiError(oauthFormError)}</Notice>}

                    <div className="actions-row actions-row-end actions-row-wrap">
                        <FormModalCancelButton onCancel={closeOAuthForm} disabled={oauthMutationPending} icon={<FontAwesomeIcon icon={faXmark} fixedWidth />} />
                        <button type="submit" className="button button-primary" disabled={oauthMutationPending}>
                            <FontAwesomeIcon icon={faCheck} fixedWidth />
                            {oauthMutationPending ? t('common.saving') : oauthEditTarget ? t('common.save') : t('common.create')}
                        </button>
                    </div>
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
    return <DraftNavigationContext.Provider value={registerDraft}>{page}</DraftNavigationContext.Provider>
}
