import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { canResumeSignup } from '../lib/communityAccess'
import { useQueryClient } from '@tanstack/react-query'
import { usePageNavigation } from '../lib/usePageNavigation'
import { AppTabs } from '../components/AppTabs'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../lib/auth'
import { useToast } from '../lib/toast'
import { queryKeys } from '../lib/api/queryKeys'
import { ConfirmDialog, useConfirmDialog } from '../components/ConfirmDialog'
import { DraftNavigationContext, useDraftConfirm, useDraftNavigationScope } from '../components/useDraftGuard'
import { ACCOUNT_TABS, resolveAccountTab, type AccountTab } from '../features/account/accountTabs'
import { TeamsSection } from '../features/account/TeamsSection'
import { TokensSection } from '../features/account/TokensSection'
import { LinkedAccountsCard } from '../features/account/LinkedAccountsCard'
import { PasswordCard } from '../features/account/PasswordCard'
import { ProfileCard } from '../features/account/ProfileCard'
import { SessionsCard } from '../features/account/SessionsCard'
import { TwoFactorSection } from '../features/account/TwoFactorSection'
import { PageHeader } from '../components/PageHeader'
import { Notice } from '../components/Notice'

/**
 * The signed-in user's own account, in four tabs: Profile (who you are),
 * Security (how you sign in), Tokens & keys (API keys, analytics and energy
 * data tokens) and Teams (membership and administration).
 * The tab lives in `?tab=` so a link — the enrolment
 * gate's, an OAuth return — can land on the right one.
 */
export function AccountProfilePage() {
    const { t } = useTranslation()
    const { searchParams, updateParams } = usePageNavigation()
    const { user, isImpersonating } = useAuth()
    const { pushToast } = useToast()
    const queryClient = useQueryClient()
    const oauthHandled = useRef(false)
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()

    const [nameDraft, setNameDraft] = useState({ dirty: false, saving: false })
    const bypass = useRef(false)
    const draft = useDraftConfirm({ ...nameDraft, confirm, bypass })
    const register = useDraftNavigationScope({
        shouldBlock: ({ currentLocation, nextLocation }) =>
            currentLocation.pathname !== nextLocation.pathname && !bypass.current && draft.isActive(),
        ask: draft.ask,
    })

    const activeTab = resolveAccountTab(searchParams)

    // Handle oauth_linked / oauth_error query params (the OAuth link callback
    // redirects here). resolveAccountTab has already opened Security for them.
    useEffect(() => {
        if (oauthHandled.current) return
        oauthHandled.current = true
        const linked = searchParams.get('oauth_linked')
        const oauthError = searchParams.get('oauth_error')
        if (linked === 'true') {
            void queryClient.invalidateQueries({ queryKey: queryKeys.auth.socialAccounts() })
            pushToast(t('account.linkSuccess'), 'success')
            updateParams(params => {
                params.delete('oauth_linked')
                params.set('tab', 'security')
            })
        } else if (oauthError) {
            const messages = new Map([
                ['email_not_verified', 'account.linkEmailNotVerified'],
                ['privileged_mfa_required', 'mfaGate.signInAgain'],
                ['session_revoked', 'reauth.expired'],
                ['invalid_state', 'reauth.expired'],
                ['mfa_claim_missing', 'auth.oauth.errors.mfa_claim_missing'],
            ])
            pushToast(t(messages.get(oauthError) ?? 'auth.oauth.errors.generic', { code: oauthError }), 'error')
            updateParams(params => {
                params.delete('oauth_error')
                params.set('tab', 'security')
            })
        }
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [])

    function setActiveTab(tab: AccountTab) {
        updateParams(params => params.set('tab', tab), { replace: false })
    }

    const content = (
        <div className="page-stack">
            <PageHeader title={t('account.title')} description={t('account.titleDescription')}
                actions={canResumeSignup(user) && (
                    <Link to="/?setup=zev" className="button button-primary">{t('auth.verify.zevTitle')}</Link>
                )}
            />
            {isImpersonating && <Notice tone="warning">{t('account.impersonationRestrictions')}</Notice>}

            <AppTabs
                value={activeTab}
                onChange={(value) => setActiveTab(ACCOUNT_TABS.includes(value as AccountTab) ? (value as AccountTab) : 'profile')}
                // Panels stay mounted (hidden) on purpose: recovery codes and a freshly
                // created API key are shown exactly once, in component state, and would
                // be lost the moment the user clicked another tab.
                keepMounted
            >
                <AppTabs.List aria-label={t('account.title')}>
                    <AppTabs.Tab value="profile">{t('account.tabs.profile')}</AppTabs.Tab>
                    <AppTabs.Tab value="security">{t('account.tabs.security')}</AppTabs.Tab>
                    <AppTabs.Tab value="tokens">{t('account.tabs.tokens')}</AppTabs.Tab>
                    <AppTabs.Tab value="teams">{t('teams.title')}</AppTabs.Tab>
                </AppTabs.List>

                <AppTabs.Panel value="teams">
                    {activeTab === 'teams' && <TeamsSection key={user?.id} />}
                </AppTabs.Panel>

                <AppTabs.Panel value="profile">
                    <div style={{ maxWidth: '520px' }}>
                        <ProfileCard key={user?.id} onDraft={setNameDraft} />
                    </div>
                </AppTabs.Panel>

                <AppTabs.Panel value="security">
                    <fieldset className="form-grid" aria-label={t('account.tabs.security')} style={{ gap: '2rem', maxWidth: '1000px', alignItems: 'start' }}>
                        <div style={{ display: 'grid', gap: '2rem' }}>
                            <fieldset className="dialog-fieldset" disabled={isImpersonating}>
                                <PasswordCard key={user?.id} />
                            </fieldset>
                            <LinkedAccountsCard
                                readOnly={isImpersonating}
                                onUnlink={({ provider, onConfirm }) =>
                                    confirm({
                                        title: t('account.unlinkConfirmTitle'),
                                        message: t('account.unlinkConfirmMessage', { provider }),
                                        confirmText: t('account.unlinkAccount'),
                                        isDangerous: true,
                                        onConfirm,
                                    })
                                }
                            />
                            <fieldset className="dialog-fieldset" disabled={isImpersonating}>
                                <SessionsCard
                                    onRevoke={(onConfirm) =>
                                        confirm({
                                            title: t('account.sessions.confirmTitle'),
                                            message: t('account.sessions.confirmMessage'),
                                            confirmText: t('account.sessions.signOutOthers'),
                                            isDangerous: true,
                                            onConfirm,
                                        })
                                    }
                                />
                            </fieldset>
                        </div>
                        <TwoFactorSection
                            readOnly={isImpersonating}
                            onRemoveTotp={(onConfirm, last) =>
                                confirm({
                                    title: t('account.mfa.removeConfirmTitle'),
                                    message: `${t('account.mfa.removeConfirmMessage')}${last ? ` ${t('account.mfa.lastFactorWarning')}` : ''}`,
                                    confirmText: t('account.mfa.remove'),
                                    isDangerous: true,
                                    onConfirm,
                                })
                            }
                            onRemovePasskey={(passkey, onConfirm, last) =>
                                confirm({
                                    title: t('account.passkeys.removeConfirmTitle'),
                                    message: `${t('account.passkeys.removeConfirmMessage', { name: passkey.name })}${last ? ` ${t('account.mfa.lastFactorWarning')}` : ''}`,
                                    confirmText: t('account.mfa.remove'),
                                    isDangerous: true,
                                    onConfirm,
                                })
                            }
                            onRegenerateCodes={(onConfirm) =>
                                confirm({
                                    title: t('account.mfa.regenerateConfirmTitle'),
                                    message: t('account.mfa.regenerateConfirmMessage'),
                                    confirmText: t('account.mfa.regenerateCodes'),
                                    isDangerous: true,
                                    onConfirm,
                                })
                            }
                        />
                    </fieldset>
                </AppTabs.Panel>

                <AppTabs.Panel value="tokens">
                    <div style={{ maxWidth: '1000px' }}>
                        <TokensSection
                            onRevoke={({ name, kind, onConfirm }) =>
                                confirm({
                                    title: t('account.tokens.revokeConfirmTitle'),
                                    message: t(`account.tokens.revokeConfirmMessage.${kind}`, { name }),
                                    confirmText: t('account.apiKeys.revoke'),
                                    isDangerous: true,
                                    onConfirm,
                                })
                            }
                            onRotate={({ name, onConfirm }) =>
                                confirm({
                                    title: t('account.tokens.rotateConfirmTitle'),
                                    message: t('account.tokens.rotateConfirmMessage', { name }),
                                    confirmText: t('account.tokens.rotate'),
                                    isDangerous: false,
                                    onConfirm,
                                })
                            }
                        />
                    </div>
                </AppTabs.Panel>
            </AppTabs>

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
    return <DraftNavigationContext.Provider value={register}>{content}</DraftNavigationContext.Provider>
}
