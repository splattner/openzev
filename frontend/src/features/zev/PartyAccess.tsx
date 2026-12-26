import { useRef, useState, type FormEvent, type ReactNode } from 'react'
import type { TFunction } from 'i18next'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { TeamPicker, teamIdError, type TeamOption } from './TeamPicker'
import { Badge } from '../../components/Badge'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faEnvelope, faUserMinus } from '@fortawesome/free-solid-svg-icons'
import { CivilDateInput } from '../../components/CivilDateInput'
import { FormFieldError } from '../../components/FormFieldError'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { allowNavigation } from '../../components/useDraftGuard'
import { Notice } from '../../components/Notice'
import { useFormErrors } from '../../components/useFormErrors'
import { IssueText } from '../../components/IssueText'
import type { ActionMenuItem } from '../../components/ActionMenu'
import { ConfirmDialog, consumeReportedError, useConfirmDialog } from '../../components/ConfirmDialog'
import { createZevAccess, resendZevInvitation, revokeZevAccess, updateZevAccess } from '../../lib/api/zev'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatApiError } from '../../lib/api/errors'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { useAuth } from '../../lib/auth'
import { todayBusinessIso } from '../../lib/dates'
import { useToast } from '../../lib/toast'
import { useWriteScope } from '../../lib/useWriteScope'
import type { AccessAccount, Party, TeamAccessOffer, ZevAccessGrant, ZevAccessGrantInput, ZevAccessRole } from '../../types/api'

const ROLES: ZevAccessRole[] = ['manager', 'viewer']

function accountName(entry: ZevAccessGrant): string {
    if (!entry.user) return entry.team?.name ?? ''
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
    const { settings } = useAppSettings()
    const queryClient = useQueryClient()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading } = useConfirmDialog()
    const failed = (error: unknown) => pushToast(formatApiError(error, t('pages.zevSettings.access.saveFailed')), 'error')
    const { scope, isCurrent, assertWritable } = useWriteScope(
        { selectedZevId: zevId, canWrite: canManage, accountId: user?.id },
        t('pages.zevSettings.access.saveFailed'),
    )

    /** After a change: reload access and parties, and the account itself when it was about us. */
    function afterChange(entry?: Pick<ZevAccessGrant, 'user' | 'team'>, origin = zevId) {
        void queryClient.invalidateQueries({ queryKey: ['team-offers', origin] })
        void queryClient.invalidateQueries({ queryKey: ['zev', 'access', origin] })
        void queryClient.invalidateQueries({ queryKey: ['zev', 'parties', origin] })
        if (entry?.team) void queryClient.invalidateQueries({ queryKey: queryKeys.teams(user?.id) })
        if (entry && (entry.team || entry.user?.id === user?.id)) {
            void refreshUser()
            void queryClient.invalidateQueries({ queryKey: ['zev', 'list'] })
        }
    }

    function offered(submitted: typeof scope) {
        void queryClient.invalidateQueries({ queryKey: queryKeys.teamOffers(submitted.selectedZevId, submitted.accountId) })
        void queryClient.invalidateQueries({ queryKey: queryKeys.teams(submitted.accountId) })
        if (isCurrent(submitted)) pushToast(t('teams.sent'), 'success')
    }

    const give = useMutation({
        mutationFn: ({ input, submittingScope }: { input: ZevAccessGrantInput; submittingScope: typeof scope }) => {
            assertWritable(submittingScope)
            return createZevAccess(submittingScope.selectedZevId, input)
        },
        onSuccess: (created, { submittingScope }) => {
            const current = isCurrent(submittingScope)
            if ('offer' in created) return offered(submittingScope)
            afterChange(current ? created : undefined, submittingScope.selectedZevId)
            if (!current) return
            if (created.email_sent === false) pushToast(t('pages.zevSettings.access.emailFailed'), 'error')
            else pushToast(t(created.user?.pending_invitation ? 'pages.zevSettings.access.invited' : 'pages.zevSettings.access.granted'), 'success')
        },
    })
    const changeRole = useMutation({
        mutationFn: ({ grant, next, submitted }: { grant: ZevAccessGrant; next?: ZevAccessRole; submitted: typeof scope }) => {
            assertWritable(submitted)
            return updateZevAccess(submitted.selectedZevId, grant.id, next ? { role: next } : { start_today: true })
        },
        onSuccess: (updated, { next, submitted }) => {
            if ('offer' in updated) return offered(submitted)
            const current = isCurrent(submitted)
            afterChange(current ? updated : undefined, submitted.selectedZevId)
            if (!current) return
            pushToast(t(next ? 'pages.zevSettings.access.roleChanged' : 'teams.started'), 'success')
        },
        onError: (error, { submitted }) => { if (isCurrent(submitted)) failed(error) },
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
        if (next === 'manager' && !grant.team && grant.is_active) {
            changeRole.mutate({ grant, next, submitted: scope })
            return
        }
        const name = accountName(grant)
        const promote = next === 'manager'
        const question = promote
            ? t(grant.team ? 'pages.zevSettings.access.promoteTeam' : 'pages.zevSettings.access.promoteUser', { name })
            : t('pages.zevSettings.access.downgradeMessage', { name })
        const start = grant.is_active ? '' : t('teams.keepStart', { date: formatShortDate(grant.valid_from, settings) })
        confirm({
            title: t(promote ? 'pages.zevSettings.access.makeManager' : 'pages.zevSettings.access.downgradeTitle'),
            message: [question, start, grant.team && promote && t('teams.awaitConsent')].filter(Boolean).join(' '),
            confirmText: t(promote ? 'pages.zevSettings.access.makeManager' : 'pages.zevSettings.access.makeViewer'),
            onConfirm: () => consumeReportedError(changeRole.mutateAsync({ grant, next, submitted: scope })),
        })
    }

    function startToday(grant: ZevAccessGrant) {
        confirm({
            title: t(grant.team ? 'teams.earlier' : 'teams.start'),
            confirmText: t(grant.team ? 'teams.sendOffer' : 'teams.start'),
            message: t(grant.team ? 'teams.earlierHint' : 'pages.zevSettings.access.startToday', {
                name: accountName(grant), date: formatShortDate(grant.valid_from, settings),
            }),
            onConfirm: () => consumeReportedError(changeRole.mutateAsync({ grant, submitted: scope })),
        })
    }

    function confirmRevoke(grant: ZevAccessGrant) {
        confirm({
            title: t('pages.zevSettings.access.revokeTitle'),
            message: t('pages.zevSettings.access.revokeMessage', { name: accountName(grant) }),
            confirmText: t('pages.zevSettings.access.revoke'),
            isDangerous: true,
            onConfirm: () => {
                assertWritable(scope)
                return consumeReportedError(revoke.mutateAsync(grant))
            },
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
        startToday,
        resend,
        confirmRevoke,
        dialog: dialogElement,
        busy: give.isPending || changeRole.isPending || resend.isPending || revoke.isPending,
    }
}

export type AccessActions = ReturnType<typeof useAccessActions>

export interface AccessDescription {
    /** What the person may do in openZEV, as quiet text: no controls. */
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
    entries: (ZevAccessGrant & { user: AccessAccount })[]
    /** The party the row shows, so access can be given to it; absent for a bare login. */
    party?: Party | null
    canManage: boolean
    actions: AccessActions
    /** The row is the holder of the issuer or representative role, which makes its login a manager. */
    managingRole?: boolean
    teamEntries: ZevAccessGrant[]
    /** An address the row already shows (the contact's email, or a login used as the name), so a login with the same address is not repeated. */
    shownEmail?: string
    /** Open the give-access form for this party (the form decides the level). */
    onGive: (partyId: string) => void
}

/**
 * What a person on the People & access tab may do in openZEV, split for the
 * row it belongs to: the status as text, the one action that matters (give
 * access / invite) and the rest for the "…" menu — manager access a role
 * gives, a grant with its actions, or no access.
 */
export function describeAccess({
    t, settings, entries, party = null, canManage, actions, managingRole = false, teamEntries, shownEmail, onGive,
}: DescribeAccessParams): AccessDescription {
    const active = entries.filter((entry) => entry.is_active || entry.valid_from > todayBusinessIso())
    const byRole = active.filter((entry) => entry.source === 'role')
    const grants = active.filter((entry) => entry.source !== 'role')
    // A manager can see which team paths would survive revoking a person's grant.
    const accounts = new Set([...active.map(entry => entry.user.id), ...(party?.accounts ?? []).map(account => account.id)])
    const teamPaths = teamEntries.filter(entry => entry.is_active && (
        (party && entry.party_role?.party === party.id) || (canManage && entry.team?.members?.some(member => accounts.has(member.id)))
    ))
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
                    {teamPaths.length > 0 && <span className="muted">{t('teams.direct')}</span>}
                    {grant.user.pending_invitation && <IssueText tone="warning">{t('pages.zevSettings.access.pending')}</IssueText>}
                    <span className="muted">
                        {[
                            grant.user.email !== shownEmail && grant.user.email,
                            !grant.is_active && t('pages.zevSettings.access.starts', { date: formatShortDate(grant.valid_from, settings) }),
                            grant.valid_to && t('pages.zevSettings.access.until', { date: formatShortDate(grant.valid_to, settings) }),
                        ].filter(Boolean).join(' · ')}
                    </span>
                </span>
            ))}
            {teamPaths.map(entry => (
                <span key={entry.id} className="party-access-line">
                    {t('teams.via', { name: entry.team?.name, role: t(`pages.zevSettings.access.level.${entry.role}`) })}
                    {entry.party_role && <span className="muted">{t(`pages.participants.roles.${entry.party_role.role}`)}</span>}
                </span>
            ))}
            {active.length === 0 && teamPaths.length === 0 && (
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
            if (!grant.is_active) menuItems.push({
                key: `start-${grant.id}`, label: t('teams.start'), section,
                disabled: actions.busy, onClick: () => actions.startToday(grant),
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
    initialTeam?: string
    communityName?: string
    offers: TeamAccessOffer[]
    knownTeams: TeamOption[]
    grantedTeams: string[]
    /** A person whose row opened the form: access goes to them, only the level is left to choose. */
    initialPartyId?: string
}

/** Access for someone not on the page yet: a party of the ZEV or any email address. */
export function GiveAccessModal({
    parties, actions, onDone, initialPartyId, initialTeam, knownTeams, grantedTeams, communityName, offers,
}: GiveAccessModalProps) {
    const { t } = useTranslation()
    const [target, setTarget] = useState<'party' | 'email' | 'team'>(initialTeam ? 'team' : initialPartyId ? 'party' : 'email')
    const [partyId, setPartyId] = useState(initialPartyId ?? '')
    const [team, setTeam] = useState(initialTeam ?? '')
    const [duration, setDuration] = useState<'open' | 'date' | 'role'>('open')
    const [organisationId, setOrganisation] = useState('')
    const [email, setEmail] = useState('')
    const [role, setRole] = useState<ZevAccessRole>('viewer')
    const [validTo, setValidTo] = useState('')
    const saved = useRef(false)
    const pending = actions.grantPending
    const errors = useFormErrors()
    const partyField = errors.field('party')
    const emailField = errors.field('email')
    const teamField = errors.field('team')
    const roleField = errors.field('role')
    const untilField = errors.field('valid_to')
    const organisationField = errors.field('organisation')
    const available = parties.filter(p => p.kind === 'organisation' && !p.team && !offers.some(o => o.organisation === p.id))
    const followsRole = target === 'team' && duration === 'role'
    const needsDate = target === 'team' && duration === 'date'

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
        const teamError = target === 'team' && teamIdError(team)
        if (teamError) {
            errors.setFieldErrors({ team: t(teamError) })
            return
        }
        if (target === 'team') {
            const id = team.trim().toLowerCase()
            if (offers.some(offer => offer.team === id)) {
                errors.setFieldErrors({ team: t('teams.pendingOffer') })
                return
            }
            if (!followsRole && grantedTeams.includes(id)) {
                errors.setFieldErrors({ team: t('teams.alreadyGranted') })
                return
            }
            if (followsRole && !available.some(p => p.id === organisationId)) {
                errors.setFieldErrors({ organisation: t('pages.zevSettings.access.partyRequired') })
                return
            }
            if (needsDate && !validTo) {
                errors.setFieldErrors({ valid_to: t('teams.dateRequired') })
                return
            }
        }
        const recipient = target === 'team' ? { team: team.trim() }
            : target === 'party' ? { party: partyId } : { email: email.trim() }
        const terms = followsRole ? { organisation: organisationId }
            : { valid_to: target !== 'team' || needsDate ? validTo || null : null }
        actions.grantAccess(
            { ...recipient, role, ...terms },
            {
                onSuccess: () => allowNavigation(saved, onDone),
                onError: (error) => errors.showApiError(error, t('pages.zevSettings.access.saveFailed'), [target, 'role', 'valid_to', 'organisation']),
            },
        )
    }

    return (
        <FormModal isOpen navigationBypassRef={saved} title={t(target === 'team' ? 'teams.give' : 'pages.zevSettings.access.formTitle')} onClose={onDone} saving={pending}>
            <form id={errors.formId} className="page-stack" noValidate onSubmit={submit}>
                <fieldset className="form-grid" disabled={pending}>
                    {target === 'team' && communityName && <strong className="grid-span-full">{communityName}</strong>}
                    {!initialTeam && <label className={target === 'team' ? 'grid-span-full' : undefined}>
                        <span>{t('pages.zevSettings.access.targetLabel')}</span>
                        <select value={target} onChange={event => {
                            setTarget(event.target.value as typeof target)
                            setRole('viewer')
                            setDuration('open')
                            setValidTo('')
                            errors.reset()
                        }}>
                            <option value="email">{t('pages.zevSettings.access.targetEmail')}</option>
                            <option value="party">{t('pages.zevSettings.access.targetParty')}</option>
                            <option value="team">{t('teams.team')}</option>
                        </select>
                    </label>}
                    {target === 'team' ? (
                        <TeamPicker knownTeams={knownTeams} exclude={offers.map(row => row.team)}
                            value={team} field={teamField}
                            onChange={id => { setTeam(id); errors.clearField('team') }} />
                    ) : target === 'party' ? (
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
                            onChange={event => {
                                setRole(event.target.value as ZevAccessRole)
                                if (followsRole) setDuration('open')
                                errors.reset()
                            }}
                            {...roleField.controlProps}
                        >
                            {ROLES.map(value => (
                                <option key={value} value={value}>{t(`pages.zevSettings.access.level.${value}`)}</option>
                            ))}
                        </select>
                        <FormFieldError {...roleField} />
                    </label>
                    {target === 'team' && (
                        <label>
                            <span>{t('teams.duration')}</span>
                            <select value={duration} onChange={event => {
                                setDuration(event.target.value as typeof duration)
                                if (event.target.value === 'role' && available.length === 1) setOrganisation(available[0].id)
                                errors.reset()
                            }}>
                                <option value="open">{t('teams.open')}</option>
                                <option value="date">{t('teams.date')}</option>
                                {role === 'manager' && available.length > 0 && (
                                    <option value="role">{t('teams.follow')}</option>
                                )}
                            </select>
                        </label>
                    )}
                    {followsRole && (
                        <label className="grid-span-full">
                            <span>{t('pages.participants.kind.organisation')}</span>
                            <select value={organisationId} {...organisationField.controlProps}
                                onChange={event => { setOrganisation(event.target.value); errors.clearField('organisation') }}>
                                <option value="">{t('pages.zevSettings.parties.selectParty')}</option>
                                {available.map(party => <option key={party.id} value={party.id}>{party.display_name}</option>)}
                            </select>
                            <FormFieldError {...organisationField} />
                        </label>
                    )}
                    {(target !== 'team' || needsDate) && <label>
                        <span>{t(needsDate ? 'teams.date' : 'pages.zevSettings.access.validToLabel')}</span>
                        <CivilDateInput
                            ariaLabel={t(needsDate ? 'teams.date' : 'pages.zevSettings.access.validToLabel')}
                            value={validTo || null}
                            onChange={(iso) => { setValidTo(iso ?? ''); errors.clearField('valid_to') }}
                            minDate={todayBusinessIso()}
                            disabled={pending}
                            error={untilField.error}
                            errorId={untilField.errorId}
                            announceError={false}
                        />
                        {!needsDate && <small className="muted">{t('pages.zevSettings.access.validToHint')}</small>}
                    </label>}
                </fieldset>
                {target === 'team'
                    ? <p className="muted m-0">{t(followsRole ? 'teams.linkHint' : 'teams.trust')} {t('teams.awaitConsent')}</p>
                    : <p className="muted m-0">{t('pages.zevSettings.access.inviteHint')}</p>}
                {errors.message && <Notice tone="error">{errors.message}</Notice>}
                <FormModalFooter
                    onCancel={onDone}
                    isPending={pending}
                    submitLabel={t(target === 'team' ? 'teams.sendOffer' : 'pages.zevSettings.access.give')}
                />
            </form>
        </FormModal>
    )
}
