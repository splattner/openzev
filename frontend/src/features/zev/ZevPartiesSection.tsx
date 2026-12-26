import { SortableHeader, useTableSorting } from '../../components/tableSorting'
import { useId, useRef, useState, type FormEvent, type ReactNode, type RefObject } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Badge } from '../../components/Badge'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import { faEllipsis, faPen, faPlus, faTrash } from '@fortawesome/free-solid-svg-icons'
import { FormFieldError } from '../../components/FormFieldError'
import { FormModal } from '../../components/FormModal'
import { FormModalFooter } from '../../components/FormModalFooter'
import { Notice } from '../../components/Notice'
import { useFormErrors } from '../../components/useFormErrors'
import { CivilDateInput } from '../../components/CivilDateInput'
import { ActionMenu, type ActionMenuItem } from '../../components/ActionMenu'
import { ConfirmDialog, consumeReportedError, useConfirmDialog } from '../../components/ConfirmDialog'
import { Disclosure } from '../../components/Disclosure'
import { EmptyState } from '../../components/EmptyState'
import { IssueLegend, IssueText } from '../../components/IssueText'
import { PageState } from '../../components/PageState'
import {
    assignPartyRole,
    createParty,
    deleteParty,
    endPartyRole,
    fetchBuildings,
    fetchParties,
    fetchPartyRoles,
    fetchZevAccess,
    setPartyRoleBuilding,
    updateParty,
} from '../../lib/api/zev'
import { formatApiError } from '../../lib/api/errors'
import { fetchTeamOffers } from '../../lib/api/teams'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatShortDate, useAppSettings } from '../../lib/appSettings'
import { useAuth } from '../../lib/auth'
import { todayBusinessIso } from '../../lib/dates'
import { useToast } from '../../lib/toast'
import { useWriteScope } from '../../lib/useWriteScope'
import type { AccessAccount, Building, Party, PartyInput, PartyRoleName, ZevAccessGrant, ZevPartyRole } from '../../types/api'
import { describeAccess, GiveAccessModal, useAccessActions, type AccessDescription } from './PartyAccess'
import { TeamAccessSection, groupTeamAccess } from './TeamAccessSection'
import { PartyFormModal } from './PartyFormModal'

interface Props {
    zevId: string
    communityName?: string
    sharedTeam?: string | null
    clearSharedTeam?: () => void
    /** Change roles and contacts. A viewer (or a disabled ZEV) only reads. */
    canManage: boolean
}

const NEW_CONTACT = '__new__'

type AccessFor = (partyId: string, managingRole?: boolean) => AccessDescription

/** A role row is current on ``day`` when its window covers it. */
function activeOn(row: ZevPartyRole, day: string): boolean {
    return row.valid_from <= day && (row.valid_to === null || row.valid_to >= day)
}

/**
 * Manage the ZEV's issuer, representative, landowners and contacts. When a role changes hands,
 * end the previous term the day before the new one starts (ZEV parties §8.3).
 */
export function ZevPartiesSection({ zevId, canManage, communityName, sharedTeam, clearSharedTeam }: Props) {
    const { t } = useTranslation()
    const { pushToast } = useToast()
    const queryClient = useQueryClient()
    const { user, refreshUser } = useAuth()
    const { settings } = useAppSettings()
    const { dialog, confirm, handleConfirm, handleCancel, isLoading: dialogLoading } = useConfirmDialog()

    const [editingParty, setEditingParty] = useState<Party | null>(null)
    const [partyModalOpen, setPartyModalOpen] = useState(false)
    // Where a contact created from a role picker should be selected afterwards.
    const [pickAfterCreate, setPickAfterCreate] = useState<((id: string) => void) | null>(null)
    // A party ID for a row action, null for the general action, undefined when closed.
    const [givingAccessTo, setGivingAccessTo] = useState<string | null | undefined>(undefined)
    const accessActions = useAccessActions(zevId, canManage)
    const { scope, isCurrent, assertWritable } = useWriteScope(
        { selectedZevId: zevId, canWrite: canManage, accountId: user?.id },
        t('pages.zevSettings.parties.saveFailed'),
    )

    const partiesQuery = useQuery({
        queryKey: queryKeys.zev.parties(zevId),
        queryFn: () => fetchParties(zevId),
        enabled: Boolean(zevId),
    })
    const rolesQuery = useQuery({
        queryKey: queryKeys.zev.partyRoles(zevId, true),
        queryFn: () => fetchPartyRoles(zevId, { includeEnded: true }),
        enabled: Boolean(zevId),
    })

    const buildingsQuery = useQuery({
        queryKey: queryKeys.zev.buildings(zevId),
        queryFn: () => fetchBuildings(zevId),
        enabled: Boolean(zevId),
    })

    // Which contacts can already sign in to this ZEV, and how (the access list's rows).
    const offers = useQuery({
        queryKey: queryKeys.teamOffers(zevId, user?.id),
        queryFn: () => fetchTeamOffers(zevId),
        enabled: canManage,
    })
    const accessQuery = useQuery({
        queryKey: [...queryKeys.zev.access(zevId, false), user?.id, canManage],
        queryFn: () => fetchZevAccess(zevId),
        enabled: Boolean(zevId),
    })

    function afterChange(origin = zevId) {
        void queryClient.invalidateQueries({ queryKey: ['zev', 'parties', origin] })
        void queryClient.invalidateQueries({ queryKey: ['zev', 'partyRoles', origin] })
        void queryClient.invalidateQueries({ queryKey: ['zev', 'access', origin] })
        void queryClient.invalidateQueries({ queryKey: queryKeys.zev.list() })
        void queryClient.invalidateQueries({ queryKey: ['zev', 'participants'] })
    }

    const saveParty = useMutation({
        mutationFn: (input: PartyInput) => (editingParty ? updateParty(editingParty.id, input) : createParty({ ...input, zev: zevId })),
        onSuccess: (saved) => {
            setPartyModalOpen(false)
            setEditingParty(null)
            pickAfterCreate?.(saved.id)
            setPickAfterCreate(null)
            afterChange()
            pushToast(t('pages.zevSettings.parties.saved'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error, t('pages.zevSettings.parties.saveFailed')), 'error'),
    })

    const removeParty = useMutation({
        mutationFn: (party: Party) => deleteParty(party.id),
        onSuccess: () => {
            afterChange()
            pushToast(t('pages.zevSettings.parties.deleted'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error, t('pages.zevSettings.parties.saveFailed')), 'error'),
    })

    const assign = useMutation({
        mutationFn: (input: { party: string; role: PartyRoleName; valid_from: string; building?: string | null }) => assignPartyRole({ ...input, zev: zevId }),
        onSuccess: () => {
            afterChange()
            void refreshUser()
            pushToast(t('pages.zevSettings.parties.roleAssigned'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error, t('pages.zevSettings.parties.saveFailed')), 'error'),
    })

    const setBuilding = useMutation({
        mutationFn: ({ row, building, submittingScope }: { row: ZevPartyRole; building: string | null; submittingScope: typeof scope }) => {
            assertWritable(submittingScope)
            return setPartyRoleBuilding(row.id, building)
        },
        onSuccess: (_, { submittingScope }) => {
            afterChange(submittingScope.selectedZevId)
            void queryClient.invalidateQueries({ queryKey: queryKeys.zev.buildings(submittingScope.selectedZevId) })
            if (isCurrent(submittingScope)) pushToast(t('pages.zevSettings.parties.landownerBuildingSaved'), 'success')
        },
    })

    const end = useMutation({
        mutationFn: ({ row, lastDay }: { row: ZevPartyRole; lastDay: string }) => endPartyRole(row.id, lastDay),
        onSuccess: () => {
            afterChange()
            void refreshUser()
            pushToast(t('pages.zevSettings.parties.roleEnded'), 'success')
        },
        onError: (error) => pushToast(formatApiError(error, t('pages.zevSettings.parties.saveFailed')), 'error'),
    })

    /**
     * The issuer and the representative manage the ZEV through their role
     * (ADR 0028, amended), so handing one over is an access change too: say
     * who gets manager access — or that nobody does — before applying it.
     */
    function assignManagingRole(role: 'issuer' | 'representative', partyId: string, validFrom: string): Promise<unknown> {
        const party = (partiesQuery.data ?? []).find((candidate) => candidate.id === partyId)
        const name = party?.display_name ?? ''
        const logins = [
            ...(party?.accounts ?? []).map(account => account.email),
            party?.team_name && t('teams.named', { name: party.team_name }),
        ].filter(Boolean).join(', ')
        return new Promise((resolve, reject) => {
            confirm({
                title: t(`pages.zevSettings.parties.${role}Title`),
                message: logins
                    ? t('pages.zevSettings.parties.grantsAccess', { name, accounts: logins })
                    : t('pages.zevSettings.parties.noLogin', { name }),
                confirmText: t('pages.zevSettings.parties.apply'),
                // The mutation shows its own error; the dialog closes either way.
                onConfirm: () => assign.mutateAsync({ party: partyId, role, valid_from: validFrom }).then(resolve, reject),
            })
        })
    }

    /** Ending a landowner takes effect at once and changes who later documents name: say so before applying it. */
    function confirmEnd(row: ZevPartyRole, lastDay: string): Promise<unknown> {
        return new Promise((resolve, reject) => {
            confirm({
                title: t('pages.zevSettings.parties.endLandownerTitle'),
                message: t('pages.zevSettings.parties.endLandownerMessage', {
                    name: row.party_display_name,
                    date: formatShortDate(lastDay, settings),
                }),
                confirmText: t('pages.zevSettings.parties.end'),
                onConfirm: () => end.mutateAsync({ row, lastDay }).then(resolve, reject),
            })
        })
    }

    function openNewContact(onCreated?: (id: string) => void) {
        setEditingParty(null)
        setPickAfterCreate(() => onCreated ?? null)
        setPartyModalOpen(true)
    }

    function confirmDelete(party: Party) {
        confirm({
            title: t('pages.zevSettings.parties.deleteTitle'),
            message: t('pages.zevSettings.parties.deleteMessage', { name: party.display_name }),
            confirmText: t('common.delete'),
            isDangerous: true,
            onConfirm: () => consumeReportedError(removeParty.mutateAsync(party)),
        })
    }

    const parties = partiesQuery.data ?? []
    const roles = rolesQuery.data ?? []
    const busy = assign.isPending || end.isPending || setBuilding.isPending
    const contacts = parties.filter((party) => party.participations.length === 0)
    const entries = (accessQuery.data ?? []).filter((entry): entry is ZevAccessGrant & { user: AccessAccount } => !!entry.user)
    const teamEntries = (accessQuery.data ?? []).filter(entry => entry.team)
    const organisations = parties.filter(party => party.kind === 'organisation')
    const teams = groupTeamAccess(teamEntries, organisations)
    const today = todayBusinessIso()
    const entriesOf = (party: Party | undefined) => {
        const ids = new Set((party?.accounts ?? []).map((account) => account.id))
        return entries.filter((entry) => ids.has(entry.user.id))
    }
    const partyById = new Map(parties.map((party) => [party.id, party]))
    /** Access, split for the row of the party it belongs to (#761: one place for a person and its login). */
    const accessFor: AccessFor = (partyId, managingRole = false) => describeAccess({
        t,
        settings,
        teamEntries,
        entries: entriesOf(partyById.get(partyId)),
        party: partyById.get(partyId),
        canManage,
        actions: accessActions,
        managingRole,
        onGive: setGivingAccessTo,
    })
    // Everyone with access who is not on the page yet: participants given
    // access, and logins given access by email (a bookkeeper, staff).
    const shownPartyIds = new Set([
        ...roles.filter((row) => activeOn(row, today) || (row.role === 'landowner' && row.valid_from > today)).map((row) => row.party),
        ...contacts.map((party) => party.id),
    ])
    const shownAccountIds = new Set(
        parties.filter((party) => shownPartyIds.has(party.id)).flatMap((party) => party.accounts.map((account) => account.id)),
    )
    const otherParties = parties.filter((party) => !shownPartyIds.has(party.id) && entriesOf(party).length > 0)
    otherParties.forEach((party) => party.accounts.forEach((account) => shownAccountIds.add(account.id)))
    const bareLogins = [...new Map(
        entries.filter((entry) => !shownAccountIds.has(entry.user.id)).map((entry) => [entry.user.id, entry]),
    ).values()]
    const listedParties = [...contacts, ...otherParties]
    const sorting = useTableSorting([...listedParties, ...bareLogins], {
        person: row => 'user' in row ? `${row.user.first_name} ${row.user.last_name}`.trim() || row.user.email : row.display_name,
        access: row => 'user' in row ? entries.filter(entry => entry.user.id === row.user.id).length : entriesOf(row).length,
    })
    const nobodyElse = listedParties.length + bareLogins.length === 0

    return (
        <PageState
            isLoading={partiesQuery.isLoading || rolesQuery.isLoading || accessQuery.isLoading}
            isError={partiesQuery.isError || rolesQuery.isError || accessQuery.isError}
            onRetry={() => { void partiesQuery.refetch(); void rolesQuery.refetch(); void accessQuery.refetch() }}
        >
        <section className="card page-stack">
            <div>
                <h3 className="mt-0">{t('pages.zevSettings.parties.title')}</h3>
                <p className="muted m-0">{t('pages.zevSettings.parties.description')}</p>
            </div>

            {(['issuer', 'representative'] as const).map((role) => (
                <SingleHolderRole
                    key={role}
                    role={role}
                    rows={roles.filter((row) => row.role === role)}
                    parties={parties}
                    canManage={canManage}
                    busy={busy}
                    onAssign={(party, validFrom) => assignManagingRole(role, party, validFrom)}
                    onNewContact={openNewContact}
                    accessFor={accessFor}
                />
            ))}

            <Landowners
                rows={roles.filter((row) => row.role === 'landowner')}
                parties={parties}
                canManage={canManage}
                busy={busy}
                buildings={buildingsQuery.data ?? []}
                onAssign={(party, validFrom, building) => assign.mutateAsync({ party, role: 'landowner', valid_from: validFrom, building })}
                onSetBuilding={(row, building) => setBuilding.mutateAsync({ row, building, submittingScope: scope })}
                savingBuilding={setBuilding.isPending}
                onEnd={confirmEnd}
                onNewContact={openNewContact}
                accessFor={accessFor}
            />
        </section>

        <TeamAccessSection key={`teams-${zevId}-${user?.id}-${canManage}`} zevId={zevId} teams={teams}
            communityName={communityName} offers={offers.data ?? []} offerError={offers.isError} canManage={canManage} actions={accessActions}
            onRefresh={() => void offers.refetch()}
            onChanged={() => {
                afterChange()
                void queryClient.invalidateQueries({ queryKey: queryKeys.teams(user?.id) })
                void refreshUser()
            }} />

        {nobodyElse ? (
            <>
                <EmptyState
                    titleKey="pages.zevSettings.parties.noContacts"
                    descriptionKey="pages.zevSettings.parties.contactsHint"
                    actions={canManage ? [
                        { labelKey: 'pages.zevSettings.parties.addContact', variant: 'primary', icon: faPlus, onClick: () => openNewContact() },
                        { labelKey: 'pages.zevSettings.access.add', variant: 'secondary', onClick: () => setGivingAccessTo(null) },
                    ] : undefined}
                />
            </>
        ) : (
            <section className="table-card people-rows">
                <div className="people-rows-header">
                    <div>
                        <h3>{t('pages.zevSettings.parties.contacts')}</h3>
                        <p className="muted">{t('pages.zevSettings.parties.contactsHint')}</p>
                    </div>
                    {canManage && (
                        <div className="actions-row actions-row-wrap">
                            <button type="button" className="button button-secondary" onClick={() => setGivingAccessTo(null)}>
                                {t('pages.zevSettings.access.add')}
                            </button>
                            <button type="button" className="button button-primary" onClick={() => openNewContact()}>
                                <FontAwesomeIcon icon={faPlus} fixedWidth />
                                {t('pages.zevSettings.parties.addContact')}
                            </button>
                        </div>
                    )}
                </div>
                <table role="table">
                    <thead role="rowgroup">
                        <tr role="row">
                            <SortableHeader {...sorting.header('person')} role="columnheader" scope="col">{t('pages.zevSettings.parties.col.person')}</SortableHeader>
                            <SortableHeader {...sorting.header('access')} role="columnheader" scope="col">{t('pages.zevSettings.parties.col.access')}</SortableHeader>
                            <th role="columnheader" scope="col" className="people-actions-cell">
                                <span className="visually-hidden">{t('pages.zevSettings.parties.col.actions')}</span>
                            </th>
                        </tr>
                    </thead>
                    <tbody role="rowgroup">
                        {sorting.rows.map((person) => {
                            if ('user' in person) {
                                const entry = person
                                const loginName = `${entry.user.first_name} ${entry.user.last_name}`.trim()
                                const described = describeAccess({
                                    t, settings, teamEntries, entries: entries.filter((item) => item.user.id === entry.user.id), canManage,
                                    actions: accessActions, shownEmail: loginName ? undefined : entry.user.email, onGive: () => undefined,
                                })
                                return (
                                    <PersonRows
                                        key={`login-${entry.user.id}`}
                                        cells={{
                                            who: <span className="people-row-name"><strong>{loginName || entry.user.email}</strong></span>,
                                            access: described.status,
                                            actions: <RowMenu items={described.menuItems} />,
                                        }}
                                    />
                                )
                            }
                            const party = person
                            const editable = canManage && party.participations.length === 0
                            const described = describeAccess({
                                t, settings, entries: entriesOf(party), party, canManage, actions: accessActions,
                                teamEntries,
                                shownEmail: party.email, onGive: setGivingAccessTo,
                            })
                            const menuItems = [...described.menuItems]
                            if (editable && party.roles.length === 0 && entriesOf(party).length === 0) {
                                menuItems.push({
                                    key: 'delete',
                                    label: t('common.delete'),
                                    iconButtonLabel: t('common.deleteNamed', { name: party.display_name }),
                                    icon: <FontAwesomeIcon icon={faTrash} fixedWidth />,
                                    danger: true,
                                    disabled: removeParty.isPending,
                                    onClick: () => confirmDelete(party),
                                })
                            }
                            return (
                                <PersonRows
                                    key={party.id}
                                    cells={{
                                        who: (
                                            <>
                                                <span className="people-row-name">
                                                    <strong>{party.display_name}</strong>
                                                    {party.name_addition && <span className="muted">{party.name_addition}</span>}
                                                    <span className="people-row-tags">
                                                        {party.participations.length > 0 && (
                                                            <Badge tone="tag">{t('pages.zevSettings.parties.participant')}</Badge>
                                                        )}
                                                        {[...new Set(party.roles.map((row) => row.role))].map((role) => (
                                                            <Badge key={role} tone="tag">{t(`pages.participants.roles.${role}`)}</Badge>
                                                        ))}
                                                    </span>
                                                </span>
                                                <span className="people-row-meta muted">
                                                    {party.email && <span>{party.email}</span>}
                                                    {(party.address_line1 || party.city) && (
                                                        <span>{[party.address_line1, [party.postal_code, party.city].filter(Boolean).join(' ')].filter(Boolean).join(', ')}</span>
                                                    )}
                                                </span>
                                            </>
                                        ),
                                        access: described.status,
                                        actions: (
                                            <>
                                                {editable && (
                                                    <button
                                                        type="button"
                                                        className="button button-secondary button-compact"
                                                        aria-label={t('common.edit')}
                                                        title={t('common.edit')}
                                                        onClick={() => { setEditingParty(party); setPartyModalOpen(true) }}
                                                    >
                                                        <FontAwesomeIcon icon={faPen} fixedWidth />
                                                    </button>
                                                )}
                                                {described.primary}
                                                <RowMenu items={menuItems} />
                                            </>
                                        ),
                                    }}
                                />
                            )
                        })}

                    </tbody>
                </table>
            </section>
        )}

        <IssueLegend />

        {canManage && (sharedTeam || givingAccessTo !== undefined) && (
            <GiveAccessModal
                key={zevId}
                communityName={communityName}
                initialTeam={sharedTeam ?? undefined}
                knownTeams={teams}
                offers={offers.data ?? []}
                grantedTeams={teams.filter(team => team.grants.length > 0).map(team => team.id)}
                parties={parties}
                actions={accessActions}
                initialPartyId={givingAccessTo ?? undefined}
                onDone={() => { setGivingAccessTo(undefined); if (sharedTeam) clearSharedTeam?.() }}
            />
        )}
        <PartyFormModal
            isOpen={partyModalOpen}
            party={editingParty}
            isPending={saveParty.isPending}
            onClose={() => { setPartyModalOpen(false); setEditingParty(null); setPickAfterCreate(null) }}
            onSubmit={(input) => saveParty.mutate(input)}
        />
        {dialog && (
            <ConfirmDialog {...dialog} isLoading={dialogLoading} onConfirm={handleConfirm} onCancel={handleCancel} />
        )}
        {accessActions.dialog}
        </PageState>
    )
}

/** Secondary row actions, when any apply. */
function RowMenu({ items }: { items: ActionMenuItem[] }) {
    const { t } = useTranslation()
    if (items.length === 0) return null
    return (
        <ActionMenu
            label={t('pages.zevSettings.parties.moreActions')}
            iconOnly
            icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
            items={items}
        />
    )
}

/** One person of the contacts table. */
function PersonRows({ cells }: { cells: { who: ReactNode; access: ReactNode; actions: ReactNode } }) {
    return (
        <tr role="row" className="people-row">
            <td role="cell" className="people-row-who">{cells.who}</td>
            <td role="cell" className="people-row-access">{cells.access}</td>
            <td role="cell" className="people-actions-cell">
                <div className="people-row-actions">{cells.actions}</div>
            </td>
        </tr>
    )
}

interface PickerProps {
    parties: Party[]
    value: string
    onChange: (id: string) => void
    onNewContact: (onCreated: (id: string) => void) => void
    error?: string | null
    pickerRef?: RefObject<HTMLSelectElement | null>
}

/** Every person of the ZEV, plus "New contact…" which opens the contact form. */
function PartyPicker({ parties, value, onChange, onNewContact, error, pickerRef }: PickerProps) {
    const { t } = useTranslation()
    const errorId = useId()
    return (
        <label>
            <span>{t('pages.zevSettings.parties.party')}</span>
            <select
                ref={pickerRef}
                value={value}
                onChange={(event) => (event.target.value === NEW_CONTACT ? onNewContact(onChange) : onChange(event.target.value))}
                aria-invalid={Boolean(error)}
                aria-describedby={error ? errorId : undefined}
            >
                <option value="">{t('pages.zevSettings.parties.selectParty')}</option>
                {parties.map((party) => (
                    <option key={party.id} value={party.id}>{party.display_name}</option>
                ))}
                <option value={NEW_CONTACT}>{t('pages.zevSettings.parties.newContactOption')}</option>
            </select>
            {error && <small className="field-error" id={errorId} role="alert">{error}</small>}
        </label>
    )
}

interface AssignFormProps {
    parties: Party[]
    busy: boolean
    title: string
    submitLabel: string
    onAssign: (party: string, validFrom: string, building?: string | null) => Promise<unknown>
    onNewContact: (onCreated: (id: string) => void) => void
    onDone: () => void
    /** Offer "which building does it own?" (landowners only, #890). */
    buildings?: Building[]
}

function AssignForm({ parties, busy, title, submitLabel, onAssign, onNewContact, onDone, buildings }: AssignFormProps) {
    const { t } = useTranslation()
    const [party, setParty] = useState('')
    const [validFrom, setValidFrom] = useState(todayBusinessIso())
    const [building, setBuilding] = useState('')
    const [error, setError] = useState<string | null>(null)
    const pickerRef = useRef<HTMLSelectElement>(null)

    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault()
        if (!party) {
            setError(t('pages.zevSettings.access.partyRequired'))
            pickerRef.current?.focus()
            return
        }
        if (!validFrom) return
        void onAssign(party, validFrom, buildings ? building || null : undefined).then(onDone, () => undefined)
    }

    return (
        <form className="form-grid zev-access-form" noValidate onSubmit={submit}>
            <h4 className="zev-access-form-title grid-span-full">{title}</h4>
            <PartyPicker
                parties={parties}
                value={party}
                onChange={(id) => { setParty(id); setError(null) }}
                onNewContact={onNewContact}
                error={error}
                pickerRef={pickerRef}
            />
            <label>
                <span>{t('pages.zevSettings.parties.validFrom')}</span>
                <CivilDateInput value={validFrom || null} onChange={(iso) => setValidFrom(iso ?? '')} clearable={false} />
            </label>
            {buildings && buildings.length > 0 && (
                <label>
                    <span>{t('pages.zevSettings.parties.landownerBuilding')}</span>
                    <select value={building} onChange={(event) => setBuilding(event.target.value)}>
                        <option value="">{t('pages.zevSettings.parties.buildingNotSpecified')}</option>
                        {buildings.map((candidate) => (
                            <option key={candidate.id} value={candidate.id}>{candidate.name}</option>
                        ))}
                    </select>
                </label>
            )}
            <div className="actions-row actions-row-wrap">
                <button type="submit" className="button button-primary" disabled={busy}>{submitLabel}</button>
                <button type="button" className="button button-secondary" onClick={onDone}>{t('common.cancel')}</button>
            </div>
        </form>
    )
}

interface SingleHolderRoleProps {
    role: 'issuer' | 'representative'
    rows: ZevPartyRole[]
    parties: Party[]
    canManage: boolean
    busy: boolean
    onAssign: (party: string, validFrom: string) => Promise<unknown>
    onNewContact: (onCreated: (id: string) => void) => void
    /** The holder's access in openZEV, shown on its row. */
    accessFor: AccessFor
}

/** The issuer or the representative: today's holder, what is scheduled, the history, and the change action. */
function SingleHolderRole({ role, rows, parties, canManage, busy, onAssign, onNewContact, accessFor }: SingleHolderRoleProps) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const [changing, setChanging] = useState(false)
    const today = todayBusinessIso()
    const current = rows.find((row) => activeOn(row, today))
    const upcoming = rows.filter((row) => row.valid_from > today).sort((a, b) => a.valid_from.localeCompare(b.valid_from))
    const past = rows.filter((row) => row.valid_to !== null && row.valid_to < today).sort((a, b) => b.valid_from.localeCompare(a.valid_from))
    const windowText = (row: ZevPartyRole) => [
        t('pages.zevSettings.access.since', { date: formatShortDate(row.valid_from, settings) }),
        row.valid_to ? t('pages.zevSettings.access.until', { date: formatShortDate(row.valid_to, settings) }) : null,
    ].filter(Boolean).join(' · ')
    const changeKey = `pages.zevSettings.parties.${current || upcoming.length ? 'change' : 'set'}.${role}`
    const access = current ? accessFor(current.party, true) : null

    return (
        <div className="zev-parties-block">
            <div className="zev-parties-block-header">
                <div>
                    <h4>{t(`pages.zevSettings.parties.${role}Title`)}</h4>
                    <p className="muted">{t(`pages.zevSettings.parties.${role}Hint`)}</p>
                </div>
                {canManage && !changing && (
                    <button type="button" className="button button-secondary button-compact" onClick={() => setChanging(true)}>
                        {t(changeKey)}
                    </button>
                )}
            </div>
            {current && access ? (
                <>
                    <RoleRow
                        name={current.party_display_name}
                        windowText={windowText(current)}
                        status={access.status}
                        actions={<>{access.primary}<RowMenu items={access.menuItems} /></>}
                    />
                </>
            ) : role === 'issuer' ? (
                // Documents carry only the community's name until someone issues them: a problem with its fix beside it.
                <IssueText tone="warning" onClick={canManage ? () => setChanging(true) : undefined}>
                    {t('pages.zevSettings.parties.issuerNone')}
                </IssueText>
            ) : (
                <p className="muted">{t('pages.zevSettings.parties.representativeNone')}</p>
            )}
            {upcoming.map((row) => (
                <p key={row.id} className="zev-parties-holder">
                    <Badge tone="info">{t('pages.zevSettings.parties.upcoming')}</Badge>
                    <strong>{row.party_display_name}</strong>
                    <span className="muted">{windowText(row)}</span>
                </p>
            ))}
            {changing && (
                <AssignForm
                    parties={parties}
                    busy={busy}
                    title={t(changeKey)}
                    submitLabel={t('pages.zevSettings.parties.apply')}
                    onAssign={onAssign}
                    onNewContact={onNewContact}
                    onDone={() => setChanging(false)}
                />
            )}
            {changing && <p className="muted zev-access-form-hint">{t('pages.zevSettings.parties.changeHint')}</p>}
            {past.length > 0 && (
                <Disclosure summary={t('pages.zevSettings.parties.showHistory')}>
                    <ul className="zev-parties-history">
                        {past.map((row) => (
                            <li key={row.id}>
                                <span>{row.party_display_name}</span>
                                <span className="muted">{windowText(row)}</span>
                            </li>
                        ))}
                    </ul>
                </Disclosure>
            )}
        </div>
    )
}

/** A holder of a role: name and dates, the login's status, and the row's actions. No box of its own: the sheet is the container. */
function RoleRow({ name, windowText, tags, status, actions }: {
    name: string
    windowText: string
    tags?: ReactNode
    status: ReactNode
    actions: ReactNode
}) {
    return (
        <div className="zev-role-row">
            <div className="zev-role-who">
                <strong>{name}</strong>
                {tags}
                <span className="muted">{windowText}</span>
            </div>
            <div className="zev-role-actions">{actions}</div>
            <div className="zev-role-access">{status}</div>
        </div>
    )
}

interface LandownersProps {
    rows: ZevPartyRole[]
    parties: Party[]
    canManage: boolean
    busy: boolean
    buildings: Building[]
    onAssign: (party: string, validFrom: string, building?: string | null) => Promise<unknown>
    onSetBuilding: (row: ZevPartyRole, building: string | null) => Promise<unknown>
    savingBuilding: boolean
    onEnd: (row: ZevPartyRole, lastDay: string) => Promise<unknown>
    onNewContact: (onCreated: (id: string) => void) => void
    /** The landowner's access in openZEV, shown on its row (a landowner gets none by its role). */
    accessFor: AccessFor
}

function Landowners({ rows, parties, canManage, busy, buildings, onAssign, onSetBuilding, savingBuilding, onEnd, onNewContact, accessFor }: LandownersProps) {
    const { t } = useTranslation()
    const { settings } = useAppSettings()
    const [adding, setAdding] = useState(false)
    const [ending, setEnding] = useState<string | null>(null)
    const [settingBuilding, setSettingBuilding] = useState<ZevPartyRole | null>(null)
    const [lastDay, setLastDay] = useState(todayBusinessIso())
    const today = todayBusinessIso()
    const listed = rows
        .filter((row) => row.valid_to === null || row.valid_to >= today)
        .sort((a, b) => a.party_display_name.localeCompare(b.party_display_name))

    return (
        <div className="zev-parties-block">
            <div className="zev-parties-block-header">
                <div>
                    <h4>{t('pages.zevSettings.parties.landownersTitle')}</h4>
                    <p className="muted">{t('pages.zevSettings.parties.landownersHint')}</p>
                </div>
                {canManage && !adding && (
                    <button type="button" className="button button-secondary button-compact" onClick={() => setAdding(true)}>
                        <FontAwesomeIcon icon={faPlus} fixedWidth />
                        {t('pages.zevSettings.parties.addLandowner')}
                    </button>
                )}
            </div>
            {adding && (
                <AssignForm
                    parties={parties}
                    busy={busy}
                    title={t('pages.zevSettings.parties.addLandowner')}
                    submitLabel={t('pages.zevSettings.parties.add')}
                    buildings={buildings}
                    onAssign={onAssign}
                    onNewContact={onNewContact}
                    onDone={() => setAdding(false)}
                />
            )}
            {listed.length === 0 && <p className="muted">{t('pages.zevSettings.parties.noLandowners')}</p>}
            {listed.length > 0 && (
                <ul className="zev-role-list">
                    {listed.map((row) => {
                        const access = accessFor(row.party)
                        const open = canManage && row.valid_to === null
                        const menuItems: ActionMenuItem[] = [...access.menuItems]
                        if (open) {
                            menuItems.unshift({
                                key: 'end',
                                label: t('pages.zevSettings.parties.end'),
                                onClick: () => { setLastDay(today); setEnding(row.id) },
                            })
                        }
                        return (
                            <li key={row.id}>
                                <RoleRow
                                    name={row.party_display_name}
                                    tags={row.building_name ? <Badge tone="tag">{row.building_name}</Badge> : undefined}
                                    windowText={[
                                        t('pages.zevSettings.access.since', { date: formatShortDate(row.valid_from, settings) }),
                                        row.valid_to ? t('pages.zevSettings.access.until', { date: formatShortDate(row.valid_to, settings) }) : null,
                                    ].filter(Boolean).join(' · ')}
                                    status={access.status}
                                    actions={
                                        <>
                                            {open && buildings.length > 0 && (
                                                <button
                                                    type="button"
                                                    className="button button-secondary button-compact"
                                                    onClick={() => setSettingBuilding(row)}
                                                >
                                                    {t(row.building ? 'pages.zevSettings.parties.changeBuilding' : 'pages.zevSettings.parties.setBuilding')}
                                                </button>
                                            )}
                                            {access.primary}
                                            <RowMenu items={menuItems} />
                                        </>
                                    }
                                />
                                {open && ending === row.id && (
                                    <form
                                        className="zev-role-inline-form"
                                        onSubmit={(event) => {
                                            event.preventDefault()
                                            void onEnd(row, lastDay).then(() => setEnding(null), () => undefined)
                                        }}
                                    >
                                        <label className="zev-parties-inline-date">
                                            <span>{t('pages.zevSettings.parties.lastDay')}</span>
                                            <CivilDateInput value={lastDay || null} onChange={(iso) => setLastDay(iso ?? '')} clearable={false} />
                                        </label>
                                        <button type="submit" className="button button-secondary button-compact" disabled={busy || !lastDay}>
                                            {t('pages.zevSettings.parties.end')}
                                        </button>
                                        <button type="button" className="button button-secondary button-compact" onClick={() => setEnding(null)}>
                                            {t('common.cancel')}
                                        </button>
                                    </form>
                                )}
                            </li>
                        )
                    })}
                </ul>
            )}
            {canManage && settingBuilding && (
                <LandownerBuildingModal
                    row={settingBuilding}
                    buildings={buildings}
                    pending={savingBuilding}
                    onSave={(building) => onSetBuilding(settingBuilding, building)}
                    onClose={() => setSettingBuilding(null)}
                />
            )}
        </div>
    )
}

function LandownerBuildingModal({ row, buildings, pending, onSave, onClose }: {
    row: ZevPartyRole
    buildings: Building[]
    pending: boolean
    onSave: (building: string | null) => Promise<unknown>
    onClose: () => void
}) {
    const { t } = useTranslation()
    const [building, setBuilding] = useState(row.building ?? '')
    const errors = useFormErrors()
    const buildingField = errors.field('building')

    return (
        <FormModal
            isOpen
            title={t(row.building ? 'pages.zevSettings.parties.changeBuilding' : 'pages.zevSettings.parties.setBuilding')}
            onClose={onClose}
            size="xs"
            saving={pending}
        >
            <form id={errors.formId} className="page-stack" onSubmit={(event) => {
                event.preventDefault()
                if (pending) return
                errors.reset()
                void onSave(building || null).then(
                    onClose,
                    (error) => errors.showApiError(error, t('pages.zevSettings.parties.saveFailed'), ['building']),
                )
            }}>
                <label>
                    <span>{t('pages.zevSettings.parties.landownerBuilding')}</span>
                    <select
                        value={building}
                        disabled={pending}
                        onChange={(event) => { setBuilding(event.target.value); errors.clearField('building') }}
                        {...buildingField.controlProps}
                    >
                        <option value="">{t('pages.zevSettings.parties.buildingNotSpecified')}</option>
                        {buildings.map((candidate) => (
                            <option key={candidate.id} value={candidate.id}>{candidate.name}</option>
                        ))}
                    </select>
                    <FormFieldError {...buildingField} />
                </label>
                {errors.message && <Notice tone="error">{errors.message}</Notice>}
                <FormModalFooter onCancel={onClose} isPending={pending} submitLabel={t('common.save')} />
            </form>
        </FormModal>
    )
}
