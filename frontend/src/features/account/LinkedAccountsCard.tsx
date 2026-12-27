import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Skeleton } from '@mantine/core'
import { useReducedMotion } from '@mantine/hooks'
import { useTranslation } from 'react-i18next'
import { QueryErrorNotice } from '../../components/Notice'
import { deleteSocialAccount, fetchOAuthProviders, fetchSocialAccounts, oauthLinkInitiate } from '../../lib/api/auth'
import { apiErrorPayload, formatApiError, onAuthError } from '../../lib/api/errors'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { useToast } from '../../lib/toast'

interface Props {
    readOnly: boolean
    /** Asks the page to confirm before unlinking (it owns the dialog). */
    onUnlink: (options: { provider: string; onConfirm: () => void }) => void
}

/** External sign-in providers (OAuth) linked to this account. */
export function LinkedAccountsCard({ onUnlink, readOnly }: Props) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const animate = !useReducedMotion()
    const { pushToast } = useToast()
    const queryClient = useQueryClient()
    const [linkingProvider, setLinkingProvider] = useState<string | null>(null)

    const socialAccountsQuery = useQuery({ queryKey: queryKeys.auth.socialAccounts(), queryFn: fetchSocialAccounts })
    const oauthProvidersQuery = useQuery({ queryKey: queryKeys.auth.oauthProviders(), queryFn: fetchOAuthProviders })

    const unlinkMutation = useMutation({
        mutationFn: (id: number) => deleteSocialAccount(id),
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.socialAccounts() })
            pushToast(t('account.unlinkSuccess'), 'success')
        },
        onError: onAuthError((error) => pushToast(formatApiError(error, t('common.error')), 'error')),
    })

    async function handleLink(providerSlug: string) {
        setLinkingProvider(providerSlug)
        try {
            const { redirect_url } = await oauthLinkInitiate(providerSlug)
            window.location.assign(redirect_url)
        } catch (error) {
            setLinkingProvider(null)
            if (apiErrorPayload(error)?.code !== 'reauth_cancelled') pushToast(formatApiError(error, t('auth.oauth.errors.initFailed')), 'error')
        }
    }

    const providers = oauthProvidersQuery.data ?? []
    const linkedAccounts = socialAccountsQuery.data
    const lookup = oauthProvidersQuery.data === undefined ? oauthProvidersQuery
        : providers.length > 0 && linkedAccounts === undefined ? socialAccountsQuery : null

    return (
        <div className="card">
            <h2>{t('account.linkedAccountsSection')}</h2>

            {lookup?.isPaused && <p role="status" className="muted">{t('common.offlineLoad')}</p>}
            {lookup?.isLoading && (
                <div style={{ display: 'grid', gap: '0.5rem' }}>
                    <Skeleton className="skeleton-block" animate={animate} height={14} width="60%" />
                    <Skeleton className="skeleton-block" animate={animate} height={14} width="40%" />
                </div>
            )}

            {oauthProvidersQuery.isError && (
                <QueryErrorNotice query={oauthProvidersQuery} messageKey="account.providersLoadError" />
            )}

            {oauthProvidersQuery.isSuccess && oauthProvidersQuery.data.length === 0 && (
                <p className="muted">{t('account.noProviders')}</p>
            )}

            {providers.length > 0 && socialAccountsQuery.isError && (
                <QueryErrorNotice query={socialAccountsQuery} messageKey="account.linkedAccountsLoadError" />
            )}

            {linkedAccounts && providers.map((provider) => {
                const linked = linkedAccounts.find((sa) => sa.provider_name === provider.name)
                return (
                    <div
                        key={provider.name}
                        className="actions-row actions-row-wrap actions-row-between"
                        style={{
                            overflowWrap: 'anywhere',
                            padding: '0.75rem 0',
                            borderBottom: '1px solid var(--border)',
                        }}
                    >
                        <div>
                            <strong>{provider.display_name}</strong>
                            {linked && (
                                <small className="muted" style={{ display: 'block' }}>
                                    {t('account.linkedSince', { date: formatShortDate(linked.created_at, settings) })}
                                </small>
                            )}
                        </div>
                        {linked ? (
                            <button
                                type="button"
                                className="button button-danger button-compact"
                                disabled={readOnly || unlinkMutation.isPending}
                                onClick={() =>
                                    onUnlink({ provider: provider.display_name, onConfirm: () => unlinkMutation.mutate(linked.id) })
                                }
                            >
                                {t('account.unlinkAccount')}
                            </button>
                        ) : (
                            <button
                                type="button"
                                className="button button-secondary button-compact"
                                disabled={readOnly || linkingProvider !== null}
                                onClick={() => void handleLink(provider.name)}
                            >
                                {linkingProvider === provider.name
                                    ? t('common.loading')
                                    : t('account.linkAccount', { provider: provider.display_name })}
                            </button>
                        )}
                    </div>
                )
            })}
        </div>
    )
}
