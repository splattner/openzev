import { ResponsiveTableHead, ResponsiveTableSheet, SortableHeader, useTableSorting } from '../../components/tableSorting'
import { FontAwesomeIcon } from '@fortawesome/react-fontawesome'
import {
    faArrowRight,
    faAt,
    faBan,
    faBuilding,
    faCopy,
    faDownload,
    faEllipsis,
    faEnvelope,
    faFileZipper,
    faFileImport,
    faLink,
    faLinkSlash,
    faLocationDot,
    faPaperPlane,
    faPen,
    faPlus,
    faTrash,
    faUserSlash,
} from '@fortawesome/free-solid-svg-icons'
import type { TFunction } from 'i18next'
import { Fragment, useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { ActionTooltip } from '../../components/ActionTooltip'
import { Badge } from '../../components/Badge'
import { EmptyState } from '../../components/EmptyState'
import { NoMatches } from '../../components/ListFilterFeedback'
import { ActionMenu, type ActionMenuItem } from '../../components/ActionMenu'
import { PlugIcon } from '../../components/IconSvg'
import { ProgressIcon, ProgressLegend, type ProgressState } from '../../components/ProgressIcon'
import { RowExpansionButton, toggleOnRowClick } from '../../components/RowExpansionButton'
import { formatShortDate } from '../../lib/appSettings'
import { formatNumber, formatPercent } from '../../lib/numbers'
import type { AppSettings, Participant, PartyRoleName } from '../../types/api'
import type { ParticipantValidityState } from './types'
import type { ParticipantIssue } from './participantIssues'
import { ParticipantHistory } from './ParticipantHistory'

type ParticipantCardEntry = {
    participant: Participant
    /** What the participant still lacks (`participantIssues`). */
    issues: ParticipantIssue[]
    /** The party's roles held today (#761). */
    roles: PartyRoleName[]
    validityState: ParticipantValidityState
    displayName: string
    meterLabel?: string
    address: string
}

type ParticipantCardsSectionProps = {
    participantCards: ParticipantCardEntry[]
    filteredParticipants: ParticipantCardEntry[]
    settings: AppSettings
    onOpenCreateModal: () => void
    onOpenImport?: () => void
    onClearFilters: () => void
    /** Set when the default view is empty only because every participation has ended. */
    onShowEnded?: () => void
    /** A different tab containing matches for the current search. */
    showMatches?: { labelKey: string; onClick: () => void }
    onStartEdit: (participant: Participant) => void
    onDownloadContract: (participant: Participant) => void
    onExportData: (participant: Participant) => void
    /** Hand the latest issued contract to the participant's document inbox. */
    onDeliverContract: (participant: Participant) => void
    onSendOnboardingLink: (participantId: string) => void
    onCopyOnboardingLink: (participantId: string) => void
    onRevokeOnboardingLink: (participantId: string, displayName: string) => void
    onConfirmAnonymize: (participant: Participant) => void
    onConfirmDelete: (participant: Participant, displayName: string) => void
    /** Admin-only: attach an existing account, or detach the linked one. */
    canLinkAccount: boolean
    canUnlinkAccount: boolean
    onLinkAccount: (participant: Participant, displayName: string) => void
    onUnlinkAccount: (participant: Participant, displayName: string) => void
    accountActionPending: boolean
    onboardingLinkPending: boolean
    removalPending: boolean
    /** Participant id to highlight (deep link `?focus=`), if still visible. */
    focusParticipantId?: string | null
    /** A viewer reads only (#761): no create, edit, onboarding, linking or delete. */
    readOnly?: boolean
}

type StatusStep = 'email' | 'address' | 'meteringPoint' | 'invitation'

const STATUS_ICONS: Record<StatusStep, ReactNode> = {
    email: <FontAwesomeIcon icon={faAt} fixedWidth />,
    address: <FontAwesomeIcon icon={faLocationDot} fixedWidth />,
    meteringPoint: <PlugIcon />,
    invitation: <FontAwesomeIcon icon={faEnvelope} fixedWidth />,
}

type StatusEntry = {
    step: StatusStep
    state: ProgressState
    label: string
    /** How a writer fixes an issue: the edit dialog, or assigning a metering point. */
    fix?: 'edit' | 'meteringPoints'
}

function statusSteps(participant: Participant, issues: ParticipantIssue[], address: string, settings: AppSettings, t: TFunction): StatusEntry[] {
    const status = participant.onboarding_status ?? 'not_sent'
    const expiresAt = participant.onboarding_link_expires_at
    // The link's state, not portal access: setting a password revokes the link.
    return [
        issues.includes('noEmail')
            ? { step: 'email', state: 'issue', label: t('pages.participants.warnings.noEmail'), fix: 'edit' }
            : { step: 'email', state: 'done', label: participant.email },
        issues.includes('noAddress')
            ? { step: 'address', state: 'issue', label: t('pages.participants.warnings.noAddress'), fix: 'edit' }
            : { step: 'address', state: 'done', label: address },
        issues.includes('noMeteringPoint')
            ? { step: 'meteringPoint', state: 'issue', label: t('pages.participants.warnings.noMeteringPoint'), fix: 'meteringPoints' }
            : { step: 'meteringPoint', state: 'done', label: t('pages.participants.status.meteringPointAssigned') },
        {
            step: 'invitation',
            state: status === 'active' ? 'done' : 'open',
            label: t(`pages.participants.status.invitationState.${status}`, { date: expiresAt ? formatShortDate(expiresAt, settings) : '' }),
        },
    ]
}

function IssueControl({ entry, participant, readOnly, onStartEdit, children }: {
    entry: StatusEntry
    participant: Participant
    readOnly: boolean
    onStartEdit: (participant: Participant) => void
    children: ReactNode
}) {
    const { t } = useTranslation()
    const className = 'participant-fix'
    if (readOnly || !entry.fix) return <span className={className}>{children}</span>
    const label = `${entry.label} – ${t(`pages.participants.status.fix.${entry.fix}`)}`
    const control = entry.fix === 'meteringPoints'
        ? <Link className={className} to="/metering/points" aria-label={label}>{children}</Link>
        : <button type="button" className={className} onClick={() => onStartEdit(participant)} aria-label={label}>{children}</button>
    return <ActionTooltip label={label}>{control}</ActionTooltip>
}

export function ParticipantCardsSection({
    participantCards,
    filteredParticipants,
    settings,
    onOpenCreateModal,
    onOpenImport,
    onClearFilters,
    onShowEnded,
    showMatches,
    onStartEdit,
    onDownloadContract,
    onExportData,
    onDeliverContract,
    onSendOnboardingLink,
    onCopyOnboardingLink,
    onRevokeOnboardingLink,
    onConfirmAnonymize,
    onConfirmDelete,
    canLinkAccount,
    canUnlinkAccount,
    onLinkAccount,
    onUnlinkAccount,
    accountActionPending,
    onboardingLinkPending,
    removalPending,
    focusParticipantId,
    readOnly = false,
}: ParticipantCardsSectionProps) {
    const { t } = useTranslation()
    const [expandedIds, setExpandedIds] = useState<Set<string>>(() => new Set())

    function toggleHistory(id: string) {
        setExpandedIds((current) => {
            const next = new Set(current)
            if (!next.delete(id)) next.add(id)
            return next
        })
    }

    const sorting = useTableSorting(filteredParticipants, {
        participant: row => row.displayName,
        address: row => row.address,
        validity: row => row.participant.valid_from,
        status: row => row.issues.length,
        allocationWeight: row => Number(row.participant.allocation_weight || '1'),
    })
    // Use all current memberships, not just the visible rows.
    const currentTotalWeight = participantCards.reduce(
        (sum, { participant, validityState }) => validityState === 'current'
            ? sum + Number(participant.allocation_weight || '1')
            : sum,
        0,
    )

    const formattedTotal = formatNumber(currentTotalWeight, { maxDecimals: 4 })

    if (participantCards.length === 0) {
        return (
            <EmptyState
                titleKey="pages.participants.emptyState.title"
                descriptionKey={readOnly ? undefined : 'pages.participants.emptyState.description'}
                actions={[
                    ...(readOnly ? [] : [{
                        labelKey: 'pages.participants.emptyState.createAction',
                        onClick: onOpenCreateModal,
                        variant: 'primary' as const,
                        icon: faPlus,
                    }]),
                    ...(!readOnly && onOpenImport ? [{
                        labelKey: 'pages.participants.csv.action',
                        onClick: onOpenImport,
                        variant: 'secondary' as const,
                        icon: faFileImport,
                    }] : []),
                    { labelKey: 'pages.participants.emptyState.meteringPointsAction', to: '/metering/points', variant: 'secondary' },
                ]}
            />
        )
    }

    if (filteredParticipants.length === 0 && onShowEnded) {
        return (
            <EmptyState
                titleKey="pages.participants.noCurrent.title"
                descriptionKey="pages.participants.noCurrent.description"
                actions={[{ labelKey: 'pages.participants.noCurrent.showEnded', onClick: onShowEnded, variant: 'secondary' }]}
            />
        )
    }

    if (filteredParticipants.length === 0) {
        return (
            <NoMatches
                titleKey="pages.participants.noResults.title"
                descriptionKey="pages.participants.noResults.description"
                clearLabelKey="pages.participants.filters.clear"
                onClear={onClearFilters}
                showMatches={showMatches}
            />
        )
    }

    const labels = {
        participant: t('pages.participants.col.participant'),
        address: t('pages.participants.col.address'),
        validity: t('pages.participants.form.validFrom'),
        status: t('pages.participants.sortIssues'),
        allocationWeight: t('pages.participants.sortWeight'),
    }
    return (
        <>
            <ResponsiveTableSheet className="participant-rows" sort={sorting.cardSort(labels)}>
                {/* Explicit roles keep table semantics when narrow containers turn
                    the table into cards with display: block. */}
                <table role="table" tabIndex={-1}>
                    <ResponsiveTableHead role="rowgroup">
                        <tr role="row">
                            <SortableHeader {...sorting.header('participant')} role="columnheader" scope="col">{labels.participant}</SortableHeader>
                            <SortableHeader {...sorting.header('address')} role="columnheader" scope="col">{labels.address}</SortableHeader>
                            <SortableHeader {...sorting.header('validity')} role="columnheader" scope="col">{t('pages.participants.col.validity')}</SortableHeader>
                            <SortableHeader {...sorting.header('status')} role="columnheader" scope="col">{t('pages.participants.col.status')}</SortableHeader>
                            <SortableHeader {...sorting.header('allocationWeight')} role="columnheader" scope="col" className="numeric" title={t('pages.participants.weightShareHint')}>{t('pages.participants.form.allocationWeight')}</SortableHeader>
                            <th role="columnheader" scope="col" className="invoice-actions-cell">
                                <span className="visually-hidden">{t('pages.participants.col.actions')}</span>
                            </th>
                        </tr>
                    </ResponsiveTableHead>
                    <tbody role="rowgroup">
                        {sorting.rows.map(({ participant, issues, roles, validityState, displayName, meterLabel, address }) => {
                            const isCurrent = validityState === 'current'
                            const weight = Number(participant.allocation_weight || '1')
                            const formattedWeight = formatNumber(weight, { maxDecimals: 4 })
                            const formattedPercent = formatPercent(currentTotalWeight > 0 ? (weight / currentTotalWeight) * 100 : 0, { maxDecimals: 2 })
                            const street = [participant.address_line1, participant.address_line2].filter(Boolean).join(', ')
                            const place = [participant.postal_code, participant.city].filter(Boolean).join(' ')
                            const steps = statusSteps(participant, issues, address, settings, t)
                            const nameLabel = (
                                <>
                                    {participant.kind === 'organisation' && (
                                        <FontAwesomeIcon
                                            icon={faBuilding}
                                            fixedWidth
                                            title={t('pages.participants.kind.organisation')}
                                            className="invoice-row-kind"
                                        />
                                    )}
                                    <strong>{displayName}</strong>
                                </>
                            )
                            const menuItems: ActionMenuItem[] = []

                            const archived = !!participant.anonymized_at
                            if (!readOnly && !archived) {
                                menuItems.push({
                                    key: 'edit',
                                    label: t('common.edit'),
                                    icon: <FontAwesomeIcon icon={faPen} fixedWidth />,
                                    onClick: () => onStartEdit(participant),
                                })
                                menuItems.push({
                                    key: 'deliver-contract',
                                    label: t('inbox.deliverContract.action'),
                                    icon: <FontAwesomeIcon icon={faPaperPlane} fixedWidth />,
                                    onClick: () => onDeliverContract(participant),
                                })
                                menuItems.push({
                                    key: 'export-data',
                                    label: t('pages.participants.dataExport.action'),
                                    icon: <FontAwesomeIcon icon={faFileZipper} fixedWidth />,
                                    onClick: () => onExportData(participant),
                                })
                                menuItems.push({
                                    key: 'send-onboarding-link',
                                    label: t('pages.participants.sendOnboardingLink'),
                                    icon: <FontAwesomeIcon icon={faEnvelope} fixedWidth />,
                                    disabled: onboardingLinkPending || !participant.email,
                                    hint: participant.email ? undefined : t('pages.participants.sendOnboardingLinkNeedsEmail'),
                                    onClick: () => onSendOnboardingLink(participant.id),
                                })
                                menuItems.push({
                                    key: 'copy-onboarding-link',
                                    label: t('pages.participants.copyOnboardingLink'),
                                    icon: <FontAwesomeIcon icon={faCopy} fixedWidth />,
                                    disabled: onboardingLinkPending,
                                    onClick: () => onCopyOnboardingLink(participant.id),
                                })
                                if (participant.onboarding_status === 'sent' || participant.onboarding_status === 'active') {
                                    menuItems.push({
                                        key: 'revoke-onboarding-link',
                                        label: t('pages.participants.revokeOnboardingLink'),
                                        icon: <FontAwesomeIcon icon={faBan} fixedWidth />,
                                        disabled: onboardingLinkPending,
                                        danger: true,
                                        onClick: () => onRevokeOnboardingLink(participant.id, displayName),
                                    })
                                }

                                if (participant.user == null && canLinkAccount) {
                                    menuItems.push({
                                        key: 'link-account',
                                        label: t('pages.accounts.linkExisting'),
                                        icon: <FontAwesomeIcon icon={faLink} fixedWidth />,
                                        disabled: accountActionPending,
                                        onClick: () => onLinkAccount(participant, displayName),
                                    })
                                }
                                if (participant.user != null && canUnlinkAccount) {
                                    menuItems.push({
                                        key: 'unlink-account',
                                        label: t('pages.accounts.unlink'),
                                        icon: <FontAwesomeIcon icon={faLinkSlash} fixedWidth />,
                                        disabled: accountActionPending,
                                        onClick: () => onUnlinkAccount(participant, displayName),
                                    })
                                }

                                if (validityState === 'ended') {
                                    const blocker = participant.anonymization_blocker
                                    menuItems.push({
                                        key: 'anonymize',
                                        label: t('pages.participants.anonymize.action'),
                                        icon: <FontAwesomeIcon icon={faUserSlash} fixedWidth />,
                                        disabled: removalPending || !!blocker,
                                        hint: blocker ? t(`pages.participants.blockers.${blocker}`) : undefined,
                                        danger: true,
                                        onClick: () => onConfirmAnonymize(participant),
                                    })
                                }

                                menuItems.push({
                                    key: 'delete',
                                    label: t('common.delete'),
                                    icon: <FontAwesomeIcon icon={faTrash} fixedWidth />,
                                    disabled: removalPending || !!participant.deletion_blocker,
                                    hint: participant.deletion_blocker ? t(`pages.participants.blockers.${participant.deletion_blocker}`) : undefined,
                                    danger: true,
                                    onClick: () => onConfirmDelete(participant, displayName),
                                })
                            }

                            const expanded = expandedIds.has(participant.id)
                            const historyId = `participant-history-${participant.id}`
                            const onToggle = () => toggleHistory(participant.id)
                            // A flat and a parking space can have the same name and address.
                            const historyName = participant.metering_points?.length === 1
                                ? `${displayName} (${participant.metering_points[0].meter_id})`
                                : displayName
                            return <Fragment key={participant.id}>
                                <tr
                                    id={`participant-row-${participant.id}`}
                                    role="row"
                                    className={focusParticipantId === participant.id ? 'participant-row participant-row-focus' : 'participant-row'}
                                    onClick={toggleOnRowClick(onToggle)}
                                >
                                    <td role="cell" className="invoice-row-who">
                                        <span className="invoice-row-name">
                                            {/* Keep the icon inside the button so a long name wraps beside it. */}
                                            {readOnly || archived ? nameLabel : (
                                                <button type="button" className="participant-name-button" onClick={() => onStartEdit(participant)}>
                                                    {nameLabel}
                                                </button>
                                            )}
                                            {participant.name_addition && <span className="muted">{participant.name_addition}</span>}
                                        </span>
                                        {meterLabel && <span className="invoice-row-meta">{meterLabel}</span>}
                                        <span className="invoice-row-meta">
                                            {(roles.length > 0 || !isCurrent) && (
                                                <span className="participant-row-badges">
                                                    {roles.map((role) => (
                                                        <Badge key={role} tone="tag">{t(`pages.participants.roles.${role}`)}</Badge>
                                                    ))}
                                                    {!isCurrent && (
                                                        <Badge status={validityState} domain="participantValidity">
                                                            {t(`pages.participants.validity.${validityState}`)}
                                                        </Badge>
                                                    )}
                                                </span>
                                            )}
                                            {participant.email && <span>{participant.email}</span>}
                                            {participant.phone && <span>{participant.phone}</span>}
                                        </span>
                                        {issues.length > 0 && (
                                            <span className="invoice-row-issues">
                                                {steps.filter((entry) => entry.state === 'issue').map((entry) => (
                                                    <IssueControl key={entry.step} entry={entry} participant={participant} readOnly={readOnly} onStartEdit={onStartEdit}>
                                                        {entry.label}
                                                        {!readOnly && <FontAwesomeIcon icon={faArrowRight} fixedWidth aria-hidden="true" />}
                                                    </IssueControl>
                                                ))}
                                            </span>
                                        )}
                                    </td>
                                    <td role="cell" className="participant-row-address">
                                        {street && <span>{street}</span>}
                                        {place && <span className="muted">{place}</span>}
                                    </td>
                                    <td role="cell" className="participant-row-validity">
                                        <span>{formatShortDate(participant.valid_from, settings)}</span>
                                        <span className="muted">
                                            {'– '}
                                            {participant.valid_to ? formatShortDate(participant.valid_to, settings) : t('pages.participants.openEnded')}
                                        </span>
                                    </td>
                                    <td role="cell" className="invoice-row-progress">
                                        {participant.anonymized_at ? (
                                            <span>
                                                <Badge tone="neutral">{t('pages.participants.anonymize.status')}</Badge>
                                                <span className="muted"> {formatShortDate(participant.anonymized_at, settings)}</span>
                                            </span>
                                        ) : <ol className="invoice-progress" aria-label={t('pages.participants.col.status')}>
                                            {steps.map((entry) => (
                                                <li key={entry.step} className="invoice-progress-step" title={entry.label} data-step={entry.step} data-state={entry.state}>
                                                    <ProgressIcon icon={STATUS_ICONS[entry.step]} state={entry.state} />
                                                    <span className="visually-hidden">{entry.label}</span>
                                                </li>
                                            ))}
                                        </ol>}
                                    </td>
                                    <td role="cell" className="numeric invoice-row-total">
                                        <span
                                            data-testid="participant-weight"
                                            title={isCurrent
                                                ? t('pages.participants.weightShare', { percent: formattedPercent, weight: formattedWeight, total: formattedTotal })
                                                : t('pages.participants.weightShareUnavailableHint')}
                                        >
                                            {isCurrent ? formattedPercent : '—'}
                                        </span>
                                        <span className="participant-row-weight muted">
                                            {isCurrent ? `${formattedWeight} / ${formattedTotal}` : formattedWeight}
                                        </span>
                                    </td>
                                    <td role="cell" className="invoice-actions-cell">
                                        <div className="invoice-row-actions">
                                            {(!archived || participant.has_issued_contract) && (
                                                <button className="button button-outline button-compact" type="button" onClick={() => onDownloadContract(participant)}>
                                                    <FontAwesomeIcon icon={faDownload} fixedWidth />
                                                    {t('pages.participants.downloadContract')}
                                                </button>
                                            )}
                                            {menuItems.length > 0 && (
                                                <ActionMenu
                                                    label={t('pages.participants.moreActions')}
                                                    iconOnly
                                                    icon={<FontAwesomeIcon icon={faEllipsis} fixedWidth />}
                                                    items={menuItems}
                                                />
                                            )}
                                            <RowExpansionButton
                                                expanded={expanded}
                                                detailId={historyId}
                                                label={t(expanded ? 'pages.participants.history.hide' : 'pages.participants.history.show', { name: historyName })}
                                                onToggle={onToggle}
                                            />
                                        </div>
                                    </td>
                                </tr>
                                {expanded && (
                                    <tr role="row" className="participant-history-row">
                                        <td role="cell" colSpan={6} id={historyId}>
                                            <ParticipantHistory participant={participant} settings={settings} />
                                        </td>
                                    </tr>
                                )}
                            </Fragment>
                        })}
                    </tbody>
                </table>
            </ResponsiveTableSheet>
            <ProgressLegend
                steps={[
                    ...(Object.keys(STATUS_ICONS) as StatusStep[]).map((step) => ({
                        key: step,
                        icon: STATUS_ICONS[step],
                        label: t(`pages.participants.status.${step}`),
                    })),
                    ...(filteredParticipants.some(({ participant }) => participant.kind === 'organisation') ? [{
                        key: 'organisation',
                        icon: <FontAwesomeIcon icon={faBuilding} fixedWidth />,
                        label: t('pages.participants.kind.organisation'),
                    }] : []),
                ]}
                states={[
                    { state: 'done', label: t('pages.participants.status.done') },
                    { state: 'issue', label: t('pages.participants.status.missing') },
                ]}
            />
        </>
    )
}
