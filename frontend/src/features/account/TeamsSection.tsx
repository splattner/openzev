import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faEllipsis } from '@fortawesome/free-solid-svg-icons'
import { ActionMenu, type ActionMenuItem } from '../../components/ActionMenu'
import { ConfirmDialog, consumeReportedError, useConfirmDialog } from '../../components/ConfirmDialog'
import { CopyButton } from '../../components/CopyButton'
import { FormFieldError } from '../../components/FormFieldError'
import { useFormErrors } from '../../components/useFormErrors'
import { EmptyState } from '../../components/EmptyState'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { PageState } from '../../components/PageState'
import { formatApiError } from '../../lib/api/errors'
import { changeTeam, fetchTeams, type TeamChange } from '../../lib/api/teams'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { todayBusinessIso } from '../../lib/dates'
import { isStaleTeamAccess, useOfferTerms } from '../../lib/useOfferTerms'
import { useAuth } from '../../lib/auth'
import { useToast } from '../../lib/toast'
import type { Team, TeamCommunity, TeamMember, TeamRole } from '../../types/api'

type Editor = { action: 'create' } | { action: 'invite' | 'rename'; team: Team }

export function TeamsSection() {
    const { t } = useTranslation()
    const { user, refreshUser } = useAuth()
    const admin = user?.role === 'admin'
    const { pushToast } = useToast()
    const cache = useQueryClient()
    const query = useQuery({ queryKey: queryKeys.teams(user?.id), queryFn: fetchTeams })
    const [editor, setEditor] = useState<Editor>()
    const errors = useFormErrors()
    const nameField = errors.field('name')
    const emailKey = editor?.action === 'create' ? 'admin_email' : 'email'
    const emailField = errors.field(emailKey)
    const { confirm, dialog, handleConfirm, handleCancel, isLoading } = useConfirmDialog()

    function refreshAccess() {
        void cache.invalidateQueries({ queryKey: ['teams'] })
        void cache.invalidateQueries({ queryKey: ['team-offers'] })
        // Leaving can remove our last readable community. Refresh memberships first.
        void cache.invalidateQueries({ queryKey: queryKeys.zev.list(), refetchType: 'none' })
        void cache.invalidateQueries({ queryKey: ['zev', 'access'] })
        void cache.invalidateQueries({ queryKey: ['zev', 'parties'] })
        void refreshUser()
    }

    const change = useMutation({
        mutationFn: changeTeam,
        onError: (error, input) => {
            if (input.action === 'invite' || input.action === 'create' || input.action === 'rename') {
                errors.showApiError(error, t('common.error'), ['name', 'email', 'admin_email', 'role'])
            } else if (isStaleTeamAccess(error)) refreshAccess()
        },
        onSuccess: (result) => {
            setEditor(undefined)
            refreshAccess()
            if (result.email_sent === false) pushToast(t('teams.emailFailed'), 'error')
            else pushToast(t('teams.updated'), 'success')
        },
    })

    function ask(input: TeamChange, title: string, message: string) {
        confirm({
            title, message, confirmText: title,
            isDangerous: ['delete', 'remove', 'disconnect', 'decline'].includes(input.action),
            onConfirm: () => consumeReportedError(change.mutateAsync(input)),
        })
    }

    function leave(team: Team) {
        if (!team.membership_id) return
        ask({ action: 'remove', team: team.id, member: team.membership_id },
            t('teams.leave'), t('teams.leaveHint', { name: team.name }))
    }

    function memberActions(team: Team, member: TeamMember) {
        const ids = { team: team.id, member: member.id }
        const role = member.role === 'admin' ? 'member' : 'admin'
        const values = { email: member.user.email, name: team.name }
        const items: ActionMenuItem[] = [{
            key: 'role', label: t(`teams.make.${role}`),
            onClick: () => ask(
                { action: 'role', ...ids, role }, t(`teams.make.${role}`),
                t(role === 'admin' ? 'teams.promote' : 'teams.demote', values),
            ),
        }]
        if (member.user.pending_invitation) {
            items.push({
                key: 'resend', label: t('pages.zevSettings.access.resend'),
                onClick: () => change.mutate({ action: 'resend', ...ids }),
            })
        }
        items.push(member.id === team.membership_id ? {
            key: 'leave', label: t('teams.leave'), danger: true, onClick: () => leave(team),
        } : {
            key: 'remove', label: t('teams.remove'), danger: true,
            onClick: () => ask({ action: 'remove', ...ids }, t('teams.remove'), t('teams.removeHint', values)),
        })
        const lastAdmin = member.role === 'admin' && member.active &&
            !team.members?.some(other => other.id !== member.id && other.role === 'admin' && other.active)
        return items.map(item => ({
            ...item, disabled: change.isPending || lastAdmin, hint: lastAdmin ? t('teams.lastAdmin') : undefined,
        }))
    }

    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (!editor || change.isPending) return
        errors.reset()
        const data = new FormData(event.currentTarget)
        const name = String(data.get('name') ?? '').trim()
        const email = String(data.get('email') ?? '').trim()
        if (editor.action === 'create') change.mutate({ action: 'create', name, admin_email: email })
        else if (editor.action === 'rename') change.mutate({ action: 'rename', name, team: editor.team.id })
        else change.mutate({ action: 'invite', email, role: data.get('role') as TeamRole, team: editor.team.id })
    }

    function open(next: Editor) {
        errors.reset()
        change.reset()
        setEditor(next)
    }

    function close() {
        setEditor(undefined)
        change.reset()
    }

    const stale = change.isError && isStaleTeamAccess(change.error)
    const error = change.isError && <Notice tone="error">
        {stale ? t('teams.accessChanged') : formatApiError(change.error, t('common.error'))}
    </Notice>
    return (
        <div className="page-stack">
            <div className="actions-row actions-row-wrap actions-row-between">
                <p className="muted m-0">{t('teams.description')}</p>
                {admin && <button type="button" className="button button-primary" onClick={() => open({ action: 'create' })}>
                    {t('teams.create')}
                </button>}
            </div>
            {query.data && query.data.length > 0 && <p className="muted m-0">{t('teams.share')}</p>}
            {!editor && error}
            <PageState isLoading={query.isLoading} isError={query.isError && !query.data} onRetry={() => void query.refetch()}>
                {query.isRefetchError && <Notice tone="warning" onRetry={() => void query.refetch()}>{t('common.refreshError')}</Notice>}
                {query.data?.length === 0 && <EmptyState titleKey="teams.empty" descriptionKey={admin ? undefined : 'teams.emptyHint'} />}
                {query.data?.map(team => (
                    <section key={team.id} className="card page-stack team-card">
                        <div className="actions-row actions-row-wrap actions-row-between">
                            <h3 id={`team-${team.id}`} className="m-0">{team.name}</h3>
                            {!team.can_edit && team.membership_id && (
                                <button type="button" className="button button-secondary button-compact"
                                    disabled={change.isPending} onClick={() => leave(team)}>{t('teams.leave')}</button>
                            )}
                            {team.can_edit && <div className="actions-row actions-row-wrap">
                                <button type="button" className="button button-secondary button-compact"
                                    onClick={() => open({ action: 'invite', team })}>{t('teams.invite')}</button>
                                {admin && <ActionMenu iconOnly icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
                                    label={t('teams.actions', { name: team.name })} items={[
                                        { key: 'rename', label: t('teams.rename'), onClick: () => open({ action: 'rename', team }) },
                                        {
                                            key: 'delete', label: t('teams.delete'), danger: true,
                                            onClick: () => ask(
                                                { action: 'delete', team: team.id }, t('teams.delete'),
                                                t('teams.deleteHint', { name: team.name }),
                                            ),
                                        },
                                    ]} />}
                            </div>}
                        </div>
                        <div>
                            <span id={`team-id-${team.id}`}>{t('teams.id')}</span>
                            <div className="copy-row mt-05">
                                <code className="grouped-reference">{team.id}</code>
                                <CopyButton value={`${window.location.origin}/zev-settings/people?team=${team.id}`}
                                    label={t('teams.copyLink')} labelId={`team-${team.id}`} />
                            </div>
                        </div>
                        {team.communities?.map(row => (
                            <CommunityRow key={row.zev} row={row} team={team} admin={admin} busy={change.isPending} ask={ask}
                                rejected={stale && change.variables?.action === 'accept' && change.variables.offer === row.offer?.id} />
                        ))}
                        {team.can_edit && <ul className="team-members" role="list">
                            {team.members?.map(member => (
                                <MemberRow key={member.id} member={member} items={memberActions(team, member)} />
                            ))}
                        </ul>}
                    </section>
                ))}
            </PageState>
            {editor && (
                <FormModal isOpen size="xs" title={t(`teams.${editor.action}`)} saving={change.isPending} onClose={close}>
                    <form id={errors.formId} className="page-stack" onSubmit={submit}>
                        <fieldset disabled={change.isPending} className="dialog-fieldset">
                            {editor.action !== 'invite' && (
                                <label>
                                    {t('teams.name')}
                                    <input name="name" required maxLength={120} {...nameField.controlProps}
                                        onChange={() => errors.clearField('name')}
                                        defaultValue={editor.action === 'rename' ? editor.team.name : ''} />
                                    <FormFieldError {...nameField} />
                                </label>
                            )}
                            {editor.action !== 'rename' && (
                                <label>
                                    {t(editor.action === 'create' ? 'teams.adminEmail' : 'account.email')}
                                    <input name="email" type="email" autoComplete="off" required {...emailField.controlProps}
                                        onChange={() => errors.clearField(emailKey)} />
                                    <FormFieldError {...emailField} />
                                </label>
                            )}
                            {editor.action === 'invite' && <>
                                <label>
                                    {t('teams.role')}
                                    <select name="role" defaultValue="member" {...errors.field('role').controlProps}
                                        onChange={() => errors.clearField('role')}>
                                        <option value="member">{t('teams.roles.member')}</option>
                                        <option value="admin">{t('teams.roles.admin')}</option>
                                    </select>
                                    <FormFieldError {...errors.field('role')} />
                                </label>
                                <p className="muted m-0">{t('teams.inviteHint', { name: editor.team.name })}</p>
                                {editor.team.communities?.filter(row => row.grant || row.links.length).map(row => (
                                    <CommunitySources key={row.zev} row={row} />
                                ))}
                            </>}
                            {editor.action !== 'rename' && <p className="muted m-0">{t('teams.signInHint')}</p>}
                        </fieldset>
                        {errors.message && <Notice tone="error">{errors.message}</Notice>}
                        <FormModalFooter onCancel={close} isPending={change.isPending}
                            submitLabel={t(`teams.${editor.action}`)} />
                    </form>
                </FormModal>
            )}
            {dialog && <ConfirmDialog {...dialog} isLoading={isLoading} onConfirm={handleConfirm} onCancel={handleCancel} />}
        </div>
    )
}


function MemberRow({ member, items }: { member: TeamMember; items: ActionMenuItem[] }) {
    const { t } = useTranslation()
    return (
        <li>
            <div>
                <strong>{member.user.email}</strong>
                <div className="muted">
                    {t(`teams.roles.${member.role}`)}
                    {!member.active && <> · {t(member.user.pending_invitation
                        ? 'pages.zevSettings.access.pending' : 'teams.disabled')}</>}
                </div>
            </div>
            <ActionMenu iconOnly icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
                label={t('teams.memberActions', { email: member.user.email })} items={items} />
        </li>
    )
}

function CommunitySources({ row }: { row: TeamCommunity }) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const grant = row.grant
    return (
        <div>
            <strong>{row.name}</strong>
            {row.is_disabled && <span className="muted"> · {t('teams.communityDisabled')}</span>}
            {grant && <div>
                {t('teams.grant', { role: t(`pages.zevSettings.access.level.${grant.role}`) })}
                {grant.valid_from > todayBusinessIso() && <> · {t('pages.zevSettings.access.starts', {
                    date: formatShortDate(grant.valid_from, settings),
                })}</>}
                {grant.valid_to && <> · {t('pages.zevSettings.access.until', {
                    date: formatShortDate(grant.valid_to, settings),
                })}</>}
            </div>}
            {row.links.map((link, index) => <div key={index}>
                {link.roles.length ? t('teams.through', { name: link.name }) : `${link.name} · ${t('teams.inactiveLink')}`}
            </div>)}
        </div>
    )
}

function CommunityRow({ row, team, admin, busy, rejected, ask }: {
    row: TeamCommunity
    team: Team
    admin: boolean
    busy: boolean
    rejected: boolean
    ask: (input: TeamChange, title: string, message: string) => void
}) {
    const { t } = useTranslation()
    const { terms, expiry } = useOfferTerms()
    const { offer } = row
    return (
        <div className="page-stack">
            <div className="actions-row actions-row-wrap actions-row-between">
                <CommunitySources row={row} />
                {(admin || !row.is_disabled) && (row.grant || row.links.length > 0) && (
                    <button type="button" className="button button-secondary button-compact" disabled={busy}
                        onClick={() => ask({ action: 'disconnect', team: team.id, zev: row.zev },
                            t('teams.disconnect'), t('teams.disconnectHint', { team: team.name, community: row.name }))}>
                        {t('teams.disconnect')}
                    </button>
                )}
            </div>
            {offer && (
                <div className="actions-row actions-row-wrap actions-row-between">
                    <div>
                        <div>{t('teams.offered', { email: offer.requester, terms: terms(offer) })}</div>
                        <small className="muted">
                            {t(row.is_disabled || rejected ? 'teams.unavailable' : 'teams.waiting', { date: expiry(offer) })}
                        </small>
                    </div>
                    <div className="actions-row actions-row-wrap">
                        {!admin && !row.is_disabled && !rejected && (
                            <button type="button" className="button button-primary button-compact" disabled={busy}
                                onClick={() => ask({ action: 'accept', team: team.id, offer: offer.id }, t('teams.accept'),
                                    t('teams.acceptHint', { name: row.name, team: team.name, terms: terms(offer) }))}>
                                {t('teams.accept')}
                            </button>
                        )}
                        <button type="button" className="button button-secondary button-compact" disabled={busy}
                            onClick={() => ask({ action: 'decline', team: team.id, offer: offer.id },
                                t('teams.decline'), t('teams.cancelHint', { name: row.name }))}>
                            {t('teams.decline')}
                        </button>
                    </div>
                </div>
            )}
        </div>
    )
}
