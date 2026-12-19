import { useMutation } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faEllipsis } from '@fortawesome/free-solid-svg-icons'
import { ActionMenu } from '../../components/ActionMenu'
import { Badge } from '../../components/Badge'
import { ConfirmDialog, consumeReportedError, useConfirmDialog } from '../../components/ConfirmDialog'
import { Disclosure } from '../../components/Disclosure'
import { Notice } from '../../components/Notice'
import { formatApiError } from '../../lib/api/errors'
import { closeOffer, endTeamAccess } from '../../lib/api/teams'
import { updateParty } from '../../lib/api/zev'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { useAuth } from '../../lib/auth'
import { useToast } from '../../lib/toast'
import { useWriteScope } from '../../lib/useWriteScope'
import type { AccessAccount, Party, TeamAccessOffer, ZevAccessGrant } from '../../types/api'
import type { AccessActions } from './PartyAccess'
import type { TeamOption } from './TeamPicker'
import { isStaleTeamAccess, useOfferTerms } from '../../lib/useOfferTerms'

interface TeamAccess extends TeamOption {
    grants: ZevAccessGrant[]
    links: Map<string, { name: string; party?: Party; roles: ZevAccessGrant[] }>
    members?: AccessAccount[]
}

/** A grant and multiple managing roles can point to the same roster. Keep dormant links too. */
export function groupTeamAccess(entries: ZevAccessGrant[], organisations: Party[]) {
    const groups = new Map<string, TeamAccess>()
    function group(id: string, name: string) {
        let team = groups.get(id)
        if (!team) {
            team = { id, name, grants: [], links: new Map() }
            groups.set(id, team)
        }
        return team
    }
    for (const party of organisations) {
        if (!party.team || !party.team_name) continue
        group(party.team, party.team_name).links.set(party.id, { name: party.display_name, party, roles: [] })
    }
    for (const entry of entries) {
        if (!entry.team) continue
        const team = group(entry.team.id, entry.team.name)
        team.members ??= entry.team.members
        if (entry.source !== 'role') team.grants.push(entry)
        else if (entry.party_role) {
            const { party, party_display_name } = entry.party_role
            const link = team.links.get(party) ?? { name: party_display_name, roles: [] as ZevAccessGrant[] }
            link.roles.push(entry)
            team.links.set(party, link)
        }
    }
    return [...groups.values()].sort((a, b) => a.name.localeCompare(b.name))
}

interface Props {
    zevId: string
    communityName?: string
    teams: TeamAccess[]
    canManage: boolean
    offers: TeamAccessOffer[]
    onRefresh: () => void
    offerError: boolean
    actions: AccessActions
    onChanged: () => void
}

export function TeamAccessSection({
    zevId, communityName, teams, canManage, actions, onChanged, offers, onRefresh, offerError,
}: Props) {
    const { t } = useTranslation()
    const { user } = useAuth()
    const { terms, expiry } = useOfferTerms()
    const { pushToast } = useToast()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading } = useConfirmDialog()
    const { scope, assertWritable, isCurrent } = useWriteScope(
        { selectedZevId: zevId, canWrite: canManage, accountId: user?.id }, t('common.error'),
    )
    function reportError(error: unknown, submitted: typeof scope) {
        if (!isCurrent(submitted)) return
        if (isStaleTeamAccess(error)) {
            onRefresh()
            onChanged()
            pushToast(t('teams.accessChanged'), 'error')
        } else pushToast(formatApiError(error, t('common.error')), 'error')
    }
    const unlink = useMutation({
        mutationFn: ({ party, submitted }: { party: Party; submitted: typeof scope }) => {
            assertWritable(submitted)
            return updateParty(party.id, { team: null })
        },
        onSuccess: (_, { submitted }) => {
            onChanged()
            if (isCurrent(submitted)) pushToast(t('teams.unlinked'), 'success')
        },
        onError: (error, { submitted }) => reportError(error, submitted),
    })
    function confirmEnd(title: string, message: string, end: () => Promise<void>) {
        confirm({
            title, confirmText: title, isDangerous: true, message,
            onConfirm: async () => {
                assertWritable(scope)
                try {
                    await end()
                    if (isCurrent(scope)) { onRefresh(); onChanged() }
                } catch (error) {
                    reportError(error, scope)
                }
            },
        })
    }
    function confirmUnlink(party: Party) {
        confirm({
            title: t('teams.unlink'), confirmText: t('teams.unlink'), isDangerous: true,
            message: t('teams.unlinkHint', { name: party.team_name, organisation: party.display_name }),
            onConfirm: () => consumeReportedError(unlink.mutateAsync({ party, submitted: scope })),
        })
    }

    if (!teams.length && !(canManage && (offers.length || offerError))) return null
    return (
        <section className="card page-stack team-card">
            <h3 className="m-0">{t('teams.title')}</h3>
            {canManage && offerError && <Notice tone="warning" onRetry={onRefresh}>{t('common.refreshError')}</Notice>}
            {canManage && offers.map(offer => {
                const name = teams.find(team => team.id === offer.team)?.name ?? offer.team
                return (
                    <div key={offer.id} className="team-access-source">
                        <div>
                            <strong>{name}</strong>
                            <div>{terms(offer)}</div>
                            <small className="muted">{t('teams.waiting', { date: expiry(offer) })}</small>
                        </div>
                        <button type="button" className="button button-secondary button-compact"
                            onClick={() => confirmEnd(t('teams.cancelOffer'), t('teams.cancelHint', { name }),
                                () => closeOffer(offer.team, offer.id))}>
                            {t('teams.cancelOffer')}
                        </button>
                    </div>
                )
            })}
            {teams.map(team => (
                <TeamAccessCard key={team.id} team={team} canManage={canManage} actions={actions}
                    pending={offers.some(o => o.team === team.id)} confirmUnlink={confirmUnlink}
                    endAll={() => confirmEnd(t('teams.disconnect'),
                        t('teams.disconnectHint', { team: team.name, community: communityName ?? zevId }),
                        () => endTeamAccess(team.id, zevId))} />
            ))}
            {canManage && dialog && <ConfirmDialog {...dialog} isLoading={isLoading} onConfirm={handleConfirm} onCancel={handleCancel} />}
        </section>
    )
}

function TeamAccessCard({ team, canManage, actions, pending, confirmUnlink, endAll }: {
    team: TeamAccess
    canManage: boolean
    actions: AccessActions
    pending: boolean
    endAll: () => void
    confirmUnlink: (party: Party) => void
}) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const links = [...team.links.entries()]
    const active = [...team.grants, ...links.flatMap(([, link]) => link.roles)].filter(entry => entry.is_active)
    const level = active.some(entry => entry.role === 'manager') ? 'manager' : 'viewer'
    return (
        <div className="zev-parties-block">
            <div className="actions-row actions-row-wrap actions-row-between">
                <div className="actions-row actions-row-wrap">
                    <strong>{team.name}</strong>
                    {active.length > 1 && <Badge tone="tag">{t(`pages.zevSettings.access.level.${level}`)}</Badge>}
                </div>
                {canManage && (pending || links.length + team.grants.length > 1) && (
                    <button type="button" className="button button-secondary button-compact" onClick={endAll}>
                        {t('teams.disconnect')}
                    </button>
                )}
            </div>
            {team.grants.map(grant => (
                <div key={grant.id} className="team-access-source">
                    <span>
                        {t('teams.grant', { role: t(`pages.zevSettings.access.level.${grant.role}`) })}
                        {!grant.is_active && ` · ${t('pages.zevSettings.access.starts', { date: formatShortDate(grant.valid_from, settings) })}`}
                        {grant.valid_to && ` · ${t('pages.zevSettings.access.until', { date: formatShortDate(grant.valid_to, settings) })}`}
                    </span>
                    {canManage && <ActionMenu iconOnly icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
                        label={t('teams.grantActions', { name: team.name })} items={[
                            ...(grant.is_active ? [] : [{
                                key: 'start', label: t('teams.earlier'), disabled: actions.busy || pending,
                                hint: pending ? t('teams.pendingOffer') : undefined,
                                onClick: () => actions.startToday(grant),
                            }]),
                            {
                                key: 'role', onClick: () => actions.toggleRole(grant),
                                disabled: actions.busy || (grant.role === 'viewer' && pending),
                                hint: grant.role === 'viewer' && pending ? t('teams.pendingOffer') : undefined,
                                label: t(grant.role === 'manager'
                                    ? 'pages.zevSettings.access.makeViewer' : 'pages.zevSettings.access.makeManager'),
                            },
                            { key: 'revoke', label: t('pages.zevSettings.access.revoke'), disabled: actions.busy,
                                danger: true, onClick: () => actions.confirmRevoke(grant) },
                        ]} />}
                </div>
            ))}
            {links.map(([id, { name, roles, party }]) => (
                <div key={id} className="team-access-source">
                    <div>
                        {!roles.length && <span>{name} · {t('teams.inactiveLink')}</span>}
                        {roles.map(entry => entry.party_role && (
                            <div key={entry.id}>
                                {t('teams.through', { name })} · {t(`pages.participants.roles.${entry.party_role.role}`)}
                                {entry.valid_to && ` · ${t('pages.zevSettings.access.until', { date: formatShortDate(entry.valid_to, settings) })}`}
                            </div>
                        ))}
                    </div>
                    {canManage && party && (
                        <button type="button" className="button button-secondary button-compact"
                            onClick={() => confirmUnlink(party)}>{t('teams.unlink')}</button>
                    )}
                </div>
            ))}
            {canManage && team.members && team.members.length > 0 && (
                <Disclosure summary={t('teams.members', { count: team.members.length })}>
                    <ul role="list" className="team-members">
                        {team.members.map(member => (
                            <li key={member.id}>
                                <span>{member.email}{member.pending_invitation && ` · ${t('pages.zevSettings.access.pending')}`}</span>
                            </li>
                        ))}
                    </ul>
                </Disclosure>
            )}
        </div>
    )
}
