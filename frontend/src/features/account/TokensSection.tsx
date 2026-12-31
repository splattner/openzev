import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { IssueText } from '../../components/IssueText'
import { Badge } from '../../components/Badge'
import { FormFieldError } from '../../components/FormFieldError'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice, QueryErrorNotice } from '../../components/Notice'
import { useFormErrors, type FormFieldFeedback } from '../../components/useFormErrors'
import { FilterTabs } from '../../components/FilterTabs'
import { SecretReveal } from '../../components/SecretReveal'
import { PushTokenPanel, type PushCapabilities } from '../supplementary/PushTokenPanel'
import { API_BASE_URL } from '../../lib/api/client'
import { createApiKey } from '../../lib/api/auth'
import { createAnalyticsToken, createPriceFeedToken, fetchMyCredentials, revokeCredential } from '../../lib/api/credentials'
import { formatApiError, onAuthError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { rotateSupplementaryPushToken } from '../../lib/api/supplementary'
import { fetchZevs } from '../../lib/api/zev'
import { formatDateTime, useAppSettings } from '../../lib/appSettings'
import { useAuth } from '../../lib/auth'
import { useManagedZev } from '../../lib/managedZev'
import { historyEligible, liveEligible, useEnergyDataEligibility } from '../../lib/supplementary'
import { useToast } from '../../lib/toast'
import type { AccessCredential, ApiKeyWithSecret, ScopedTokenWithSecret } from '../../types/api'
import { apiKeyStatus, expiryFromDays } from './apiKeyStatus'
import {
    analyticsScopeOptions,
    credentialCounts,
    filterCredentials,
    priceFeedOptions,
    type CredentialFilter,
} from './credentials'
import { EmptyState } from '../../components/EmptyState'
import { PageSkeleton } from '../../components/PageSkeleton'

const EXPIRY_CHOICES: Array<{ days: number | null; labelKey: string }> = [
    { days: 30, labelKey: 'account.apiKeys.expiry30' },
    { days: 90, labelKey: 'account.apiKeys.expiry90' },
    { days: 365, labelKey: 'account.apiKeys.expiry365' },
    { days: null, labelKey: 'account.apiKeys.expiryNever' },
]

type ScopedKind = 'analytics' | 'price_feed'
type Creating = null | 'api_key' | ScopedKind

type FreshSecret = { id: string; secret: string } & (
    | { kind: 'api_key' | ScopedKind }
    | { kind: 'energy_push'; capabilities: PushCapabilities }
)

interface Props {
    onRevoke: (options: { name: string; kind: AccessCredential['kind']; onConfirm: () => void }) => void
    onRotate: (options: { name: string; onConfirm: () => void }) => void
}

function apiUrl(path: string): string {
    const origin = typeof window === 'undefined' ? '' : window.location.origin
    const base = /^https?:\/\//.test(API_BASE_URL) ? API_BASE_URL : `${origin}${API_BASE_URL}`
    return `${base.replace(/\/+$/, '')}${path}`
}

/**
 * Tokens & keys: the account's bearer credentials in one list
 * (SPEC-2026-tokens-and-keys). API keys and scoped read tokens
 * are created here; an energy data token is created with its source, so it is
 * only listed (and rotated or revoked) here.
 */
export function TokensSection({ onRevoke, onRotate }: Props) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const { pushToast } = useToast()
    const { user, isImpersonating } = useAuth()
    const queryClient = useQueryClient()
    const navigate = useNavigate()
    const { entries, selectedZevId, setSelectedZevId } = useManagedZev()
    const eligibility = useEnergyDataEligibility()
    const { eligible } = eligibility
    const availableZevs = new Set(eligible.filter(point =>
        (historyEligible(point) && !point.source && !point.sources?.history)
        || (liveEligible(point) && !point.sources?.live),
    ).map(point => point.zev))
    const connectable = isImpersonating || user?.must_change_password ? []
        : entries.filter(entry => entry.relation !== 'former' && availableZevs.has(entry.id))

    const [filter, setFilter] = useState<CredentialFilter>('all')
    const [creating, setCreating] = useState<Creating>(null)
    // Held in component state only, and only until dismissed: the backend stores a hash.
    const [fresh, setFresh] = useState<FreshSecret | null>(null)
    const query = useQuery({ queryKey: queryKeys.auth.credentials(), queryFn: fetchMyCredentials })
    const credentials = query.data?.credentials ?? []
    const canCreatePriceFeed = query.data?.can_create.price_feed ?? false
    const counts = credentialCounts(credentials)
    const visible = filterCredentials(credentials, filter)

    function refresh() {
        void queryClient.invalidateQueries({ queryKey: queryKeys.auth.credentials() })
        void queryClient.invalidateQueries({ queryKey: queryKeys.auth.allCredentialsRoot })
        void queryClient.invalidateQueries({ queryKey: queryKeys.metering.supplementarySources() })
    }

    const revoke = useMutation({
        mutationFn: (credential: AccessCredential) => revokeCredential(credential),
        onSuccess: (_, credential) => {
            setFresh(current => current?.kind === credential.kind && current.id === credential.id ? null : current)
            refresh()
            pushToast(t('account.tokens.revokeSuccess'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error, t('common.error')), 'error'),
    })

    const rotate = useMutation({
        mutationFn: (credential: AccessCredential) => rotateSupplementaryPushToken(credential.id),
        onSuccess: (data, credential) => {
            refresh()
            setFresh({
                kind: 'energy_push', secret: data.push_token, id: credential.id,
                capabilities: { history: data.provides_history, live: data.provides_live },
            })
        },
        onError: (error) => pushToast(formatApiError(error, t('common.error')), 'error'),
    })

    const awaitingSecret = rotate.isPending || fresh !== null
    const tabs = [
        { value: 'all' as const, label: t('account.tokens.filterAll'), count: counts.all },
        { value: 'api_key' as const, label: t('account.tokens.kind.api_key'), count: counts.api_key },
        { value: 'analytics' as const, label: t('account.tokens.kind.analytics'), count: counts.analytics },
        { value: 'price_feed' as const, label: t('account.tokens.kind.price_feed'), count: counts.price_feed },
        { value: 'energy_push' as const, label: t('account.tokens.kind.energy_push'), count: counts.energy_push },
    ]

    function openInCommunity(zev: string, to: string) {
        setSelectedZevId(zev, { persist: !isImpersonating })
        navigate(to)
    }

    function sourceAction(credential: AccessCredential) {
        if (awaitingSecret || !credential.manage_url || credential.kind !== 'energy_push' || (user?.must_change_password && !isImpersonating)) return null
        const entry = entries.find(item => item.id === credential.scope.zev)
        if (!entry || entry.relation === 'former') return null
        const communitySource = credential.held_by === 'zev'
        if (communitySource && entry.relation !== 'manager' && entry.relation !== 'admin') return null
        if (!communitySource && !eligible.some(point => point.zev === entry.id && point.metering_point === credential.scope.metering_point)) return null

        // Only follow a local deep link to this credential's source.
        const path = communitySource ? '/zev-settings/energy' : '/me/metering-points'
        const to = credential.manage_url
        if (to !== `${path}?source=${encodeURIComponent(credential.id)}`) return null
        const className = 'button button-secondary button-compact'
        if (entry.id === selectedZevId) return <Link className={className} to={to}>{t('account.tokens.manageSource')}</Link>
        return (
            <button type="button" className={className} onClick={() => openInCommunity(entry.id, to)}>
                {t('pages.accounts.openInCommunity', { zev: entry.name })}
            </button>
        )
    }

    function scopeLine(credential: AccessCredential): string | null {
        const { scope } = credential
        if (credential.kind === 'price_feed') return scope.zev_name
        const parts = [
            scope.zev_name,
            credential.held_by === 'zev'
                ? t('account.tokens.scopeHeldByZev')
                : scope.participant ? t('account.tokens.scopeOnlyMine') : scope.zev ? t('account.tokens.scopeWholeZev') : null,
            scope.meter_id,
        ].filter(Boolean)
        return parts.length ? parts.join(' · ') : null
    }

    return (
        <div className="card">
            <p className="muted mb-15">
                {t('account.tokens.description')}
                {(canCreatePriceFeed || counts.price_feed > 0) && <> {t('account.tokens.priceFeed.summary')}</>}
            </p>

            {fresh?.kind === 'api_key' && (
                <SecretReveal
                    secret={fresh.secret}
                    testId="api-key-secret"
                    title={t('account.apiKeys.secretShownOnceTitle')}
                    body={t('account.apiKeys.secretShownOnceBody')}
                    onDismiss={() => setFresh(null)}
                />
            )}
            {fresh?.kind === 'analytics' && (
                <SecretReveal
                    secret={fresh.secret}
                    testId="analytics-token-secret"
                    title={t('account.tokens.analytics.shownOnceTitle')}
                    body={t('account.tokens.scoped.shownOnceBody')}
                    onDismiss={() => setFresh(null)}
                >
                    <div style={{ display: 'grid', gap: '0.35rem' }}>
                        <strong>{t('account.tokens.analytics.usage')}</strong>
                        <code style={{ wordBreak: 'break-all' }}>
                            {`curl -H "Authorization: Bearer ${fresh.secret}" "${apiUrl('/analytics/series/')}?from=2026-01-01&to=2026-01-31"`}
                        </code>
                        <small className="muted">{t('account.tokens.analytics.usageHint')}</small>
                    </div>
                </SecretReveal>
            )}
            {fresh?.kind === 'price_feed' && (
                <div className="mb-15">
                    <SecretReveal
                        secret={fresh.secret}
                        testId="price-feed-token-secret"
                        title={t('account.tokens.newPriceFeed')}
                        body={t('account.tokens.scoped.shownOnceBody')}
                        onDismiss={() => setFresh(null)}
                    >
                        <p className="muted m-0">{t('account.tokens.priceFeed.usageHint')}</p>
                        <div style={{ display: 'grid', gap: '0.35rem', overflowWrap: 'anywhere' }}>
                            <strong>{t('account.tokens.priceFeed.current')}</strong>
                            <code>{apiUrl('/price-feed/current/')}</code>
                            <strong>{t('account.tokens.priceFeed.forecast')}</strong>
                            <code>{apiUrl('/price-feed/series/?resolution=15m')}</code>
                        </div>
                    </SecretReveal>
                </div>
            )}
            {fresh?.kind === 'energy_push' && (
                <PushTokenPanel token={fresh.secret} capabilities={fresh.capabilities} onDismiss={() => setFresh(null)} />
            )}

            {!isImpersonating && creating === 'api_key' && (
                <CreateApiKeyForm
                    onCancel={() => setCreating(null)}
                    onCreated={(created) => {
                        setCreating(null)
                        setFresh({ kind: 'api_key', id: created.id, secret: created.key })
                        refresh()
                    }}
                />
            )}
            {!isImpersonating && creating && creating !== 'api_key' && query.data?.can_create[creating] && (
                <CreateScopedTokenForm
                    kind={creating}
                    onCancel={() => setCreating(null)}
                    onCreated={(created) => {
                        setCreating(null)
                        setFresh({ kind: creating, id: created.id, secret: created.token })
                        refresh()
                    }}
                    memberships={user?.memberships}
                    user={user}
                />
            )}

            {!awaitingSecret && (
                <>
                    <div className="actions-row actions-row-wrap mb-15">
                        {([
                            ['api_key', 'account.tokens.newApiKey'],
                            ['analytics', 'account.tokens.newAnalytics'],
                            ['price_feed', 'account.tokens.newPriceFeed'],
                        ] as const).map(([kind, label]) => (query.data?.can_create[kind] || isImpersonating) && (
                            <button
                                key={kind}
                                type="button"
                                className={kind === 'api_key' ? 'button button-primary' : 'button button-secondary'}
                                disabled={isImpersonating}
                                title={isImpersonating ? t('account.impersonationRestrictions') : undefined}
                                onClick={() => setCreating(kind)}
                            >
                                {t(label)}
                            </button>
                        ))}
                        {connectable.map(entry => {
                            const label = entries.length > 1
                                ? t('account.tokens.connectInCommunity', { zev: entry.name })
                                : t('account.tokens.energyDataLink')
                            const to = '/me/metering-points'
                            return entry.id === selectedZevId
                                ? <Link key={entry.id} className="button button-secondary" to={to}>{label}</Link>
                                : <button key={entry.id} type="button" className="button button-secondary" onClick={() => openInCommunity(entry.id, to)}>{label}</button>
                        })}
                    </div>
                    {eligibility.isError && (
                        <Notice tone={eligibility.featureOn ? 'warning' : 'error'} onRetry={() => void eligibility.refetch()} isRetrying={eligibility.isFetching}>
                            {t(eligibility.featureOn ? 'common.refreshError' : 'supplementary.section.eligibilityError')}
                        </Notice>
                    )}
                    {connectable.length > 0 && <small className="muted" style={{ display: 'block', marginBottom: '1rem' }}>{t('account.tokens.energyDataHint')}</small>}
                </>
            )}

            <FilterTabs label={t('account.tokens.filterLabel')} tabs={tabs} value={filter} onChange={setFilter} />

            {query.isError && <QueryErrorNotice query={query} messageKey="account.tokens.loadError" />}
            {query.isLoading ? (
                <PageSkeleton variant="tableRows" />
            ) : !query.data ? null : filter !== 'all' && visible.length === 0 ? (
                <p className="muted" role="status">{t('account.tokens.noFilteredResults')}</p>
            ) : credentials.length === 0 ? (
                <EmptyState titleKey="account.tokens.emptyTitle" />
            ) : null}

            <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
                {visible.map((credential) => {
                    const status = credential.expires_at ? apiKeyStatus(credential) : 'active'
                    const scope = scopeLine(credential)
                    return (
                        <li
                            key={`${credential.kind}:${credential.id}`}
                            data-testid={`credential-${credential.kind}`}
                            style={{
                                display: 'flex',
                                flexWrap: 'wrap',
                                alignItems: 'center',
                                justifyContent: 'space-between',
                                gap: '0.75rem 1rem',
                                padding: '0.75rem 0',
                                borderBottom: '1px solid var(--border)',
                            }}
                        >
                            <div style={{ minWidth: 0, flex: '1 1 16rem' }}>
                                <strong>{credential.name}</strong>
                                <Badge tone="tag" style={{ marginLeft: '0.5rem' }}>
                                    {t(`account.tokens.kind.${credential.kind}`)}
                                </Badge>
                                <Badge tone="tag" style={{ marginLeft: '0.5rem' }}>
                                    {t(`account.tokens.access.${credential.access}`)}
                                </Badge>
                                {status !== 'active' && (
                                    <Badge status={status} domain="credential" style={{ marginLeft: '0.5rem' }}>
                                        {t(status === 'expired' ? 'account.apiKeys.expiredBadge' : 'account.apiKeys.expiringBadge')}
                                    </Badge>
                                )}
                                {credential.requires_mfa_rotation && <div><IssueText tone="warning">{t('account.tokens.rotateMfa')}</IssueText></div>}
                                {scope && <small className="muted" style={{ display: 'block' }}>{scope}</small>}
                                <small className="muted" style={{ display: 'block' }}>
                                    <code>{credential.prefix}…</code>
                                    {' · '}
                                    {credential.created_at
                                        ? t('account.apiKeys.createdOn', { date: formatDateTime(credential.created_at, settings) })
                                        : t('account.tokens.createdUnknown')}
                                    {' · '}
                                    {credential.last_used_at
                                        ? t('account.apiKeys.lastUsed', { date: formatDateTime(credential.last_used_at, settings) })
                                        : t('account.apiKeys.neverUsed')}
                                    {' · '}
                                    {credential.expires_at
                                        ? t('account.apiKeys.expiresOn', { date: formatDateTime(credential.expires_at, settings) })
                                        : t('account.apiKeys.noExpiry')}
                                </small>
                            </div>
                            <div className="actions-row actions-row-wrap">
                                {sourceAction(credential)}
                                {!fresh && (credential.actions.includes('rotate') || (isImpersonating && credential.kind === 'energy_push')) && (
                                    <button
                                        type="button"
                                        className="button button-secondary button-compact"
                                        disabled={rotate.isPending || revoke.isPending || isImpersonating}
                                        title={isImpersonating ? t('account.impersonationRestrictions') : undefined}
                                        onClick={() => onRotate({ name: credential.name, onConfirm: () => rotate.mutate(credential) })}
                                    >
                                        {t('account.tokens.rotate')}
                                    </button>
                                )}
                                {credential.actions.includes('revoke') && (
                                    <button
                                        type="button"
                                        className="button button-danger button-compact"
                                        disabled={revoke.isPending || rotate.isPending}
                                        aria-label={t('account.tokens.revokeNamed', { name: credential.name })}
                                        onClick={() =>
                                            onRevoke({
                                                name: credential.name,
                                                kind: credential.kind,
                                                onConfirm: () => revoke.mutate(credential),
                                            })
                                        }
                                    >
                                        {t('account.apiKeys.revoke')}
                                    </button>
                                )}
                            </div>
                        </li>
                    )
                })}
            </ul>
        </div>
    )
}

function ExpirySelect({ value, onChange, field }: { value: number | null; onChange: (days: number | null) => void; field: FormFieldFeedback }) {
    const { t } = useTranslation()
    return (
        <label>
            <span>{t('account.apiKeys.expiryLabel')}</span>
            <select
                value={value === null ? 'never' : String(value)}
                {...field.controlProps}
                onChange={(event) => onChange(event.target.value === 'never' ? null : Number(event.target.value))}
            >
                {EXPIRY_CHOICES.map((choice) => (
                    <option key={choice.labelKey} value={choice.days === null ? 'never' : String(choice.days)}>
                        {t(choice.labelKey)}
                    </option>
                ))}
            </select>
            <FormFieldError {...field} />
        </label>
    )
}

function TokenNameField({ value, onChange, placeholder, field }: {
    value: string
    onChange: (value: string) => void
    placeholder: string
    field: FormFieldFeedback
}) {
    const { t } = useTranslation()
    return (
        <label className="grid-span-full">
            <span>{t('account.apiKeys.nameLabel')}</span>
            <input
                type="text"
                value={value}
                onChange={(event) => onChange(event.target.value)}
                placeholder={placeholder}
                required
                {...field.controlProps}
            />
            <FormFieldError {...field} />
        </label>
    )
}

function CreateApiKeyForm({ onCancel, onCreated }: { onCancel: () => void; onCreated: (key: ApiKeyWithSecret) => void }) {
    const { t } = useTranslation()
    const [name, setName] = useState('')
    const [readOnly, setReadOnly] = useState(false)
    const [expiryDays, setExpiryDays] = useState<number | null>(365)

    const errors = useFormErrors()
    const create = useMutation({
        mutationFn: () => createApiKey({ name: name.trim(), read_only: readOnly, expires_at: expiryFromDays(expiryDays) }),
        onSuccess: onCreated,
        onError: onAuthError((error) => errors.showApiError(error, t('common.error'), ['name', 'expires_at'])),
    })

    return (
        <FormModal isOpen title={t('account.tokens.newApiKey')} onClose={onCancel} size="xs" saving={create.isPending}>
            <form id={errors.formId} className="page-stack" noValidate onSubmit={(event) => {
                event.preventDefault()
                if (create.isPending) return
                errors.reset()
                if (!name.trim()) {
                    errors.setFieldErrors({ name: t('account.apiKeys.nameRequired') })
                    return
                }
                create.mutate()
            }}>
                <p className="muted m-0">{t('account.apiKeys.description')}</p>
                <fieldset className="form-grid" disabled={create.isPending}>
                    <TokenNameField
                        value={name}
                        onChange={(value) => { setName(value); errors.clearField('name') }}
                        placeholder={t('account.apiKeys.namePlaceholder')}
                        field={errors.field('name')}
                    />
                    <div className="grid-span-full">
                        <ExpirySelect
                            value={expiryDays}
                            onChange={(value) => { setExpiryDays(value); errors.clearField('expires_at') }}
                            field={errors.field('expires_at')}
                        />
                    </div>
                    <div className="grid-span-full">
                        <label className="checkbox-row">
                            <input type="checkbox" checked={readOnly} onChange={(event) => setReadOnly(event.target.checked)} />
                            <span>{t('account.apiKeys.readOnlyLabel')}</span>
                        </label>
                        <small className="muted">{t('account.apiKeys.readOnlyHint')}</small>
                    </div>
                </fieldset>
                {errors.message && <Notice tone="error">{errors.message}</Notice>}
                <FormModalFooter onCancel={onCancel} isPending={create.isPending} submitLabel={t('account.apiKeys.create')} />
            </form>
        </FormModal>
    )
}

function CreateScopedTokenForm({
    kind,
    onCancel,
    onCreated,
    memberships,
    user,
}: {
    onCancel: () => void
    kind: ScopedKind
    onCreated: (created: ScopedTokenWithSecret) => void
    memberships: Parameters<typeof analyticsScopeOptions>[0]
    user: { role?: string } | null | undefined
}) {
    const { t } = useTranslation()
    const isAdmin = user?.role === 'admin'
    // An admin reads any community, so the list is not limited to their own memberships.
    const zevsQuery = useQuery({ queryKey: queryKeys.zev.list(), queryFn: fetchZevs, enabled: isAdmin })
    const scopes = analyticsScopeOptions(memberships, isAdmin ? zevsQuery.data : undefined)
    const { title, description, placeholder, scopeLabel, issueToken, options } = kind === 'price_feed' ? {
        title: t('account.tokens.newPriceFeed'),
        description: t('account.tokens.priceFeed.description'),
        placeholder: t('account.tokens.priceFeed.namePlaceholder'),
        scopeLabel: t('account.tokens.priceFeed.scopeLabel'),
        issueToken: createPriceFeedToken,
        options: priceFeedOptions(scopes).map(option => ({ ...option, label: option.zevName })),
    } : {
        title: t('account.tokens.newAnalytics'),
        description: t('account.tokens.analytics.description'),
        placeholder: t('account.tokens.analytics.namePlaceholder'),
        scopeLabel: t('account.tokens.analytics.scopeLabel'),
        issueToken: createAnalyticsToken,
        options: scopes.map(option => ({
            ...option,
            label: t(option.kind === 'zev' ? 'account.tokens.analytics.scopeZev' : 'account.tokens.analytics.scopeMine', { zev: option.zevName }),
        })),
    }
    const [name, setName] = useState('')
    const [scopeValue, setScopeValue] = useState('')
    // Derived, so a list that grows after it first rendered (the admin's communities) still has a choice.
    const selected = options.find((option) => option.value === scopeValue) ?? options[0]
    const [expiryDays, setExpiryDays] = useState<number | null>(365)

    const errors = useFormErrors()
    const create = useMutation({
        gcTime: 0,
        mutationFn: (scope: NonNullable<typeof selected>) => issueToken({
            name: name.trim(),
            zev: scope.zev,
            participant: scope.participant ?? null,
            expires_at: expiryFromDays(expiryDays),
        }),
        onSuccess: onCreated,
        onError: (error) => errors.showApiError(error, t('common.error'), ['name', 'zev', 'participant', 'expires_at']),
    })
    const scopeField = errors.field('scope', undefined, [errors.fields.zev, errors.fields.participant].filter(Boolean).join(' '))

    // Options can arrive after editing begins. Their automatic default is clean.
    return (
        <FormModal
            isOpen
            title={title}
            onClose={onCancel}
            size="xs"
            dirty={name !== '' || expiryDays !== 365 || selected?.value !== options[0]?.value}
            saving={create.isPending}
        >
            <form id={errors.formId} className="page-stack" noValidate onSubmit={(event) => {
                event.preventDefault()
                if (!selected || create.isPending) return
                errors.reset()
                if (!name.trim()) {
                    errors.setFieldErrors({ name: t('account.tokens.scoped.nameRequired') })
                    return
                }
                create.mutate(selected)
            }}>
                <p className="muted m-0">{description}</p>
                {isAdmin && zevsQuery.isError && (
                    <Notice tone="error" onRetry={() => void zevsQuery.refetch()} isRetrying={zevsQuery.isFetching}>
                        {t('common.error')}
                    </Notice>
                )}
                <fieldset className="form-grid" disabled={create.isPending}>
                    <TokenNameField
                        value={name}
                        onChange={(value) => { setName(value); errors.clearField('name') }}
                        placeholder={placeholder}
                        field={errors.field('name')}
                    />
                    <label className="grid-span-full">
                        <span>{scopeLabel}</span>
                        <select
                            value={selected?.value ?? ''}
                            onChange={(event) => {
                                setScopeValue(event.target.value)
                                errors.clearField('zev')
                                errors.clearField('participant')
                            }}
                            {...scopeField.controlProps}
                        >
                            {!selected && !zevsQuery.isFetching && !zevsQuery.isError && (
                                <option value="">{t('account.tokens.scoped.noCommunities')}</option>
                            )}
                            {options.map((option) => (
                                <option key={option.value} value={option.value}>{option.label}</option>
                            ))}
                        </select>
                        <FormFieldError {...scopeField} />
                    </label>
                    <div className="grid-span-full">
                        <ExpirySelect
                            value={expiryDays}
                            onChange={(value) => { setExpiryDays(value); errors.clearField('expires_at') }}
                            field={errors.field('expires_at')}
                        />
                    </div>
                </fieldset>
                {errors.message && <Notice tone="error">{errors.message}</Notice>}
                <FormModalFooter
                    onCancel={onCancel}
                    isPending={create.isPending}
                    disabled={!selected}
                    submitLabel={t('account.tokens.scoped.create')}
                />
            </form>
        </FormModal>
    )
}
