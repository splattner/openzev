import type { ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { Menu } from '@mantine/core'
import { IconSvg } from './IconSvg'
import { useTranslation } from 'react-i18next'
import { useOptionalManagedZev, type CommunityEntry } from '../lib/managedZev'
import { hasUnsavedZevSettingsDraft } from '../lib/zevUnsavedGuard'
import { ConfirmDialog, useConfirmDialog } from './ConfirmDialog'

/**
 * The page's scope line, as the place to change community: the name above
 * the title opens the list of the account's communities. With one community
 * (or none) there is nothing to choose, and the name stays plain text.
 */
export function CommunitySwitcher({ name, label }: { name: ReactNode; label?: string }) {
    const managedZev = useOptionalManagedZev()
    if (!managedZev || (managedZev.entries ?? []).length < 2) {
        const entry = managedZev?.entries?.[0]
        return <>{name}{entry?.viaTeams && <Sources entry={entry} compact />}</>
    }
    return <CommunityMenu name={name} label={label} managedZev={managedZev} />
}

function Sources({ entry, compact }: { entry: CommunityEntry; compact?: boolean }) {
    const { t } = useTranslation()
    if (!entry.viaTeams) return null
    const labels = entry.viaTeams.map(source => compact
        ? t('teams.viaName', { name: source.name })
        : t('teams.via', { name: source.name, role: t(`pages.zevSettings.access.level.${source.role}`) }))
    if (entry.direct) labels.unshift(compact ? t('teams.direct') : t('teams.directLevel', { role: t(`pages.zevSettings.access.level.${entry.direct}`) }))
    return <>{compact && ' · '}{[...new Set(labels)].join(' · ')}</>
}

function CommunityMenu({ name, label, managedZev }: {
    label?: string
    name: ReactNode
    managedZev: NonNullable<ReturnType<typeof useOptionalManagedZev>>
}) {
    const { t } = useTranslation()
    const { dialog, confirm, handleConfirm, handleCancel } = useConfirmDialog()
    const { entries, selectedZevId, isSelectable, setSelectedZevId } = managedZev
    const currentName = entries.find((entry) => entry.id === selectedZevId)?.name

    // The open page publishes unsaved state through zevUnsavedGuard; confirm
    // before the switch drops it. Clean switches go through immediately.
    function requestSwitch(zevId: string) {
        if (zevId === selectedZevId) {
            return
        }
        if (!hasUnsavedZevSettingsDraft()) {
            setSelectedZevId(zevId)
            return
        }
        confirm({
            title: t('common.unsavedChanges.title'),
            message: t('pages.zevSettings.unsavedGuardSwitchMessage'),
            confirmText: t('common.unsavedChanges.discard'),
            cancelText: t('common.unsavedChanges.keepEditing'),
            isDangerous: true,
            onConfirm: () => {
                setSelectedZevId(zevId)
            },
        })
    }

    return (
        <>
            <Menu
                position="bottom-start"
                withinPortal
                shadow="md"
                offset={6}
            >
                <Menu.Target>
                    <button
                        type="button"
                        className="community-switch"
                        aria-label={label ?? (currentName ? t('nav.chooseZevCurrent', { name: currentName }) : t('nav.chooseZev'))}
                        title={label ?? t('nav.chooseZev')}
                    >
                        <IconSvg path="M3 21h18M5 21V5l9-2v18m0-13 5 2v11M9 8h1m-1 4h1m-1 4h1" />
                        <span className="community-switch-name">{name}</span>
                        <svg className="community-switch-caret" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                            <path d="m6 9 6 6 6-6" />
                        </svg>
                    </button>
                </Menu.Target>
                <Menu.Dropdown className="community-menu">
                    {entries.map((entry) => {
                        const isCurrent = entry.id === selectedZevId
                        return (
                            <Menu.Item
                                key={entry.id}
                                className={`community-menu-item${isCurrent ? ' is-current' : ''}`}
                                aria-current={isCurrent ? 'true' : undefined}
                                disabled={isCurrent || !isSelectable}
                                onClick={() => requestSwitch(entry.id)}
                                rightSection={isCurrent ? <CheckIcon /> : null}
                            >
                                <span className="community-menu-name">{entry.name}</span>
                                {entry.relation !== 'admin' && (
                                    <small className="community-menu-relation">{entry.viaTeams ? <Sources entry={entry} /> : t(`nav.relation.${entry.relation}`)}</small>
                                )}
                            </Menu.Item>
                        )
                    })}
                </Menu.Dropdown>
            </Menu>
            {/* The switcher sits in the scope line's paragraph; the dialog
                cannot nest there. */}
            {dialog && createPortal(
                <ConfirmDialog
                    {...dialog}
                    onConfirm={handleConfirm}
                    onCancel={handleCancel}
                />,
                document.body,
            )}
        </>
    )
}

function CheckIcon() {
    return (
        <svg className="community-menu-check" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M20 6 9 17l-5-5" />
        </svg>
    )
}
