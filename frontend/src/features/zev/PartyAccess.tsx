import { useState, type FormEvent, type ReactNode } from 'react'
import type { TFunction } from 'i18next'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Badge } from '../../components/Badge'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faEnvelope, faUserMinus } from '@fortawesome/free-solid-svg-icons'
import { CivilDateInput } from '../../components/CivilDateInput'
import { FormFieldError } from '../../components/FormFieldError'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { useFormErrors } from '../../components/useFormErrors'
import { IssueText } from '../../components/IssueText'
import type { ActionMenuItem } from '../../components/ActionMenu'
import { ConfirmDialog, consumeReportedError, useConfirmDialog } from '../../components/ConfirmDialog'
import { createZevAccess, resendZevInvitation, revokeZevAccess, updateZevAccess } from '../../lib/api/zev'
import { formatApiError } from '../../lib/api/errors'
import { formatShortDate } from '../../lib/appSettings'
import { useAuth } from '../../lib/auth'
import { todayBusinessIso } from '../../lib/dates'
import { useToast } from '../../lib/toast'
import { useWriteScope } from '../../lib/useWriteScope'
import type { Party, ZevAccessGrant, ZevAccessGrantInput, ZevAccessRole } from '../../types/api'

const ROLES: ZevAccessRole[] = ['manager', 'viewer']

function accountName(entry: ZevAccessGrant): string {
    return `${entry.user.first_name} ${entry.user.last_name}`.trim() || entry.user.email
}

/**
 * Give, change and take away access to a ZEV (#761) — the mutations every row
 * of the People & access tab shares, with their toasts and confirmations.
 * ``dialog`` must be rendered once by the caller.
 */
export function useAccessActions(zevId: string, canManage: boolean) {
    const { t } = useTranslation()
    const { pushToast } = useToast()
    const { user, refreshUser } = useAuth()
    const queryClient = useQueryClient()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading } = useConfirmDialog()
    const failed = (error: unknown) => pushToast(formatApiError(error, t('pages.zevSettings.access.saveFailed')), 'error')
    const { scope, isCurrent, assertWritable } = useWriteScope(
        { selectedZevId: zevId, canWrite: canManage, accountId: user?.id },
        t('pages.zevSettings.access.saveFailed'),
    )

    /** After a change: reload access and parties, and the account itself when it was about us. */
    function afterChange(entry?: Pick<ZevAccessGrant, 'user'>, origin = zevId) {
        void queryClient.invalidateQueries({ queryKey: ['zev', 'access', origin] })
        void queryClient.invalidateQueries({ queryKey: ['zev', 'parties', origin] })
        if (entry && entry.user.id === user?.id) void refreshUser()
    }

    const give = useMutation({
        mutationFn: ({ input, submittingScope }: { input: ZevAccessGrantInput; submittingScope: typeof scope }) => {
            assertWritable(submittingScope)
            return createZevAccess(submittingScope.selectedZevId, input)
        },
        onSuccess: (created, { submittingScope }) => {
            const current = isCurrent(submittingScope)
            afterChange(current ? created : undefined, submittingScope.selectedZevId)
            if (!current) return
            if (!created.email_sent) pushToast(t('pages.zevSettings.access.emailFailed'), 'error')
            else pushToast(t(created.user.pending_invitation ? 'pages.zevSettings.access.invited' : 'pages.zevSettings.access.granted'), 'success')
        },
    })
    const changeRole = useMutation({
        mutationFn: ({ grant, next }: { grant: ZevAccessGrant; next: ZevAccessRole }) => updateZevAccess(zevId, grant.id, { role: next }),
        onSuccess: (updated) => {
            afterChange(updated)
            pushToast(t('pages.zevSettings.access.roleChanged'), 'success')
        },
        onError: failed,
    })
    const resend = useMutation({
        mutationFn: (grant: ZevAccessGrant) => resendZevInvitation(zevId, grant.id),
        onSuccess: (result) => pushToast(
            t(result.email_sent ? 'pages.zevSettings.access.resent' : 'pages.zevSettings.access.emailFailed'),
            result.email_sent ? 'success' : 'error',
        ),
        onError: failed,
    })
    const revoke = useMutation({
        mutationFn: (grant: ZevAccessGrant) => revokeZevAccess(zevId, grant.id),
        onSuccess: (_, grant) => {
            afterChange(grant)
            pushToast(t('pages.zevSettings.access.revoked'), 'success')
        },
        onError: failed,
    })

    function toggleRole(grant: ZevAccessGrant) {
        const next: ZevAccessRole = grant.role === 'manager' ? 'viewer' : 'manager'
        if (next === 'manager') {
            changeRole.mutate({ grant, next })
            return
        }
        confirm({
            title: t('pages.zevSettings.access.downgradeTitle'),
            message: t('pages.zevSettings.access.downgradeMessage', { name: accountName(grant) }),
            confirmText: t('pages.zevSettings.access.makeViewer'),
            onConfirm: () => consumeReportedError(changeRole.mutateAsync({ grant, next })),
        })
    }

    function confirmRevoke(grant: ZevAccessGrant) {
        confirm({
            title: t('pages.zevSettings.access.revokeTitle'),
            message: t('pages.zevSettings.access.revokeMessage', { name: accountName(grant) }),
            confirmText: t('pages.zevSettings.access.revoke'),
            isDangerous: true,
            onConfirm: () => consumeReportedError(revoke.mutateAsync(grant)),
        })
    }

    const dialogElement: ReactNode = dialog
        ? <ConfirmDialog {...dialog} isLoading={isLoading} onConfirm={handleConfirm} onCancel={handleCancel} />
        : null

    return {
        grantPending: give.isPending,
        grantAccess: (input: ZevAccessGrantInput, options: Parameters<typeof give.mutate>[1]) => {
            give.mutate({ input, submittingScope: scope }, options)
        },
        inviteManagingParty: (party: string) => {
            give.mutate({ input: { party, role: 'manager' }, submittingScope: scope }, {
                onError: (error) => { if (isCurrent(scope)) failed(error) },
            })
        },
        toggleRole,
        resend,
        confirmRevoke,
        dialog: dialogElement,
        busy: give.isPending || changeRole.isPending || resend.isPending || revoke.isPending,
    }
}

export type AccessActions = ReturnType<typeof useAccessActions>

export interface AccessDescription {
    /** What the person may do in OpenZEV, as quiet text: no controls. */
    status: ReactNode
    /** The one visible action, when there is access to give or an invitation to send. */
    primary: ReactNode
    /** Everything else, for the row's "…" menu. */
    menuItems: ActionMenuItem[]
}

interface DescribeAccessParams {
    t: TFunction
    settings: Parameters<typeof formatShortDate>[1]
    /** The access list rows of this person's logins (grants and role-derived entries). */
    entries: ZevAccessGrant[]
    /** The party the row shows, so access can be given to it; absent for a bare login. */
    party?: Party | null
    canManage: boolean
    actions: AccessActions
    /** The row is the holder of the issuer or representative role, which makes its login a manager. */
    managingRole?: boolean
    /** An address the row already shows (the contact's email, or a login used as the name), so a login with the same address is not repeated. */
    shownEmail?: string
    /** Open the give-access form for this party (the form decides the level). */
    onGive: (partyId: string) => void
}

/**
 * What a person on the People & access tab may do in OpenZEV, split for the
 * row it belongs to: the status as text, the one action that matters (give
 * access / invite) and the rest for the "…" menu — manager access a role
 * gives, a grant with its actions, or no access.
 */
export function describeAccess({
    t, settings, entries, party = null, canManage, actions, managingRole = false, shownEmail, onGive,
}: DescribeAccessParams): AccessDescription {
    const active = entries.filter((entry) => entry.is_active || entry.valid_from > todayBusinessIso())
    const byRole = active.filter((entry) => entry.source === 'role')
    const grants = active.filter((entry) => entry.source !== 'role')
    const login = active[0]?.user.email ?? party?.accounts[0]?.email
    const canInvite = Boolean(party && (party.accounts.length > 0 || party.email))

    const status = (
        <div className="party-access">
            {byRole.length > 0 && (
                <span className="party-access-line">
                    {/* On the issuer's and representative's own rows the heading already says the login manages. */}
                    {!managingRole && <Badge tone="tag">{t('pages.zevSettings.access.managesByRole')}</Badge>}
                    {login && login !== shownEmail && <span className="muted">{login}</span>}
                </span>
            )}
            {grants.map((grant) => (
                <span key={grant.id} className="party-access-line">
                    <Badge tone="tag">{t(`pages.zevSettings.access.level.${grant.role}`)}</Badge>
                    {grant.user.pending_invitation && <IssueText tone="warning">{t('pages.zevSettings.access.pending')}</IssueText>}
                    <span className="muted">
                        {grant.user.email !== shownEmail && grant.user.email}
                        {grant.valid_to && `${grant.user.email !== shownEmail ? ' · ' : ''}${t('pages.zevSettings.access.until', { date: formatShortDate(grant.valid_to, settings) })}`}
                    </span>
                </span>
            ))}
            {active.length === 0 && (
                <span className="party-access-line">
                    <span className="muted">
                        {party && party.accounts.length === 0 && !party.email
                            ? t('pages.zevSettings.access.noLoginNoEmail')
                            : managingRole
                                ? t('pages.zevSettings.access.noLoginRole')
                                : t('pages.zevSettings.access.none')}
                    </span>
                </span>
            )}
        </div>
    )

    const menuItems: ActionMenuItem[] = []
    if (canManage) {
        for (const grant of grants) {
            // With several logins on one person, the menu says which one an item is about.
            const section = grants.length > 1 ? grant.user.email : undefined
            menuItems.push({
                key: `level-${grant.id}`,
                label: t(grant.role === 'manager' ? 'pages.zevSettings.access.makeViewer' : 'pages.zevSettings.access.makeManager'),
                disabled: actions.busy,
                onClick: () => actions.toggleRole(grant),
                section,
            })
            if (grant.user.pending_invitation) {
                menuItems.push({
                    key: `resend-${grant.id}`,
                    label: t('pages.zevSettings.access.resend'),
                    icon: <FontAwesomeIcon icon={faEnvelope} fixedWidth />,
                    disabled: actions.busy,
                    onClick: () => actions.resend.mutate(grant),
                    section,
                })
            }
            menuItems.push({
                key: `revoke-${grant.id}`,
                label: t('pages.zevSettings.access.revoke'),
                icon: <FontAwesomeIcon icon={faUserMinus} fixedWidth />,
                danger: true,
                disabled: actions.busy,
                onClick: () => actions.confirmRevoke(grant),
                section,
            })
        }
    }

    let primary: ReactNode = null
    if (canManage && active.length === 0 && canInvite && party) {
        primary = (
            <button
                type="button"
                className="button button-secondary button-compact"
                disabled={actions.busy}
                onClick={() => (managingRole ? actions.inviteManagingParty(party.id) : onGive(party.id))}
            >
                {t(managingRole || party.accounts.length === 0 ? 'pages.zevSettings.access.invite' : 'pages.zevSettings.access.add')}
            </button>
        )
    }

    return { status, primary, menuItems }
}

interface GiveAccessModalProps {
    parties: Party[]
    actions: AccessActions
    onDone: () => void
    /** A person whose row opened the form: access goes to them, only the level is left to choose. */
    initialPartyId?: string
}

/** Access for someone not on the page yet: a party of the ZEV or any email address. */
export function GiveAccessModal({ parties, actions, onDone, initialPartyId }: GiveAccessModalProps) {
    const { t } = useTranslation()
    const [target, setTarget] = useState<'party' | 'email'>(initialPartyId ? 'party' : 'email')
    const [partyId, setPartyId] = useState(initialPartyId ?? '')
    const [email, setEmail] = useState('')
    const [role, setRole] = useState<ZevAccessRole>('viewer')
    const [validTo, setValidTo] = useState('')
    const pending = actions.grantPending
    const errors = useFormErrors()
    const partyField = errors.field('party')
    const emailField = errors.field('email')
    const roleField = errors.field('role')
    const untilField = errors.field('valid_to')

    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (pending) return
        errors.reset()
        if (target === 'email' && !email.trim()) {
            errors.setFieldErrors({ email: t('pages.zevSettings.access.emailRequired') })
            return
        }
        if (target === 'party' && !partyId) {
            errors.setFieldErrors({ party: t('pages.zevSettings.access.partyRequired') })
            return
        }
        actions.grantAccess(
            { ...(target === 'party' ? { party: partyId } : { email: email.trim() }), role, valid_to: validTo || null },
            {
                onSuccess: onDone,
                onError: (error) => errors.showApiError(error, t('pages.zevSettings.access.saveFailed'), [target, 'role', 'valid_to']),
            },
        )
    }

    return (
        <FormModal isOpen title={t('pages.zevSettings.access.formTitle')} onClose={onDone} saving={pending}>
            <form id={errors.formId} className="page-stack" noValidate onSubmit={submit}>
                <fieldset className="form-grid" disabled={pending}>
                    <label>
                        <span>{t('pages.zevSettings.access.targetLabel')}</span>
                        <select value={target} onChange={(event) => { setTarget(event.target.value as 'party' | 'email'); errors.clearField(target) }}>
                            <option value="email">{t('pages.zevSettings.access.targetEmail')}</option>
                            <option value="party">{t('pages.zevSettings.access.targetParty')}</option>
                        </select>
                    </label>
                    {target === 'party' ? (
                        <label>
                            <span>{t('pages.zevSettings.access.partyLabel')}</span>
                            <select
                                value={partyId}
                                onChange={(event) => { setPartyId(event.target.value); errors.clearField('party') }}
                                {...partyField.controlProps}
                            >
                                <option value="">{t('pages.zevSettings.parties.selectParty')}</option>
                                {parties.map((party) => (
                                    <option key={party.id} value={party.id} disabled={party.accounts.length === 0 && !party.email}>
                                        {party.display_name}
                                        {' — '}
                                        {party.accounts[0]?.email
                                            ?? (party.email
                                                ? t('pages.zevSettings.access.partyInvite', { email: party.email })
                                                : t('pages.zevSettings.access.partyNoEmail'))}
                                    </option>
                                ))}
                            </select>
                            <FormFieldError {...partyField} />
                        </label>
                    ) : (
                        <label>
                            <span>{t('pages.zevSettings.access.emailLabel')}</span>
                            <input
                                type="email"
                                value={email}
                                onChange={(event) => { setEmail(event.target.value); errors.clearField('email') }}
                                autoComplete="off"
                                {...emailField.controlProps}
                            />
                            <FormFieldError {...emailField} />
                        </label>
                    )}
                    <label>
                        <span>{t('pages.zevSettings.access.roleLabel')}</span>
                        <select
                            value={role}
                            onChange={(event) => { setRole(event.target.value as ZevAccessRole); errors.clearField('role') }}
                            {...roleField.controlProps}
                        >
                            {ROLES.map((value) => (
                                <option key={value} value={value}>{t(`pages.zevSettings.access.level.${value}`)}</option>
                            ))}
                        </select>
                        <FormFieldError {...roleField} />
                    </label>
                    <label>
                        <span>{t('pages.zevSettings.access.validToLabel')}</span>
                        <CivilDateInput
                            ariaLabel={t('pages.zevSettings.access.validToLabel')}
                            value={validTo || null}
                            onChange={(iso) => { setValidTo(iso ?? ''); errors.clearField('valid_to') }}
                            minDate={todayBusinessIso()}
                            disabled={pending}
                            error={untilField.error}
                            errorId={untilField.errorId}
                            announceError={false}
                        />
                        <small className="muted">{t('pages.zevSettings.access.validToHint')}</small>
                    </label>
                </fieldset>
                <p className="muted m-0">{t('pages.zevSettings.access.inviteHint')}</p>
                {errors.message && <Notice tone="error">{errors.message}</Notice>}
                <FormModalFooter
                    onCancel={onDone}
                    isPending={pending}
                    submitLabel={t('pages.zevSettings.access.give')}
                />
            </form>
        </FormModal>
    )
}
