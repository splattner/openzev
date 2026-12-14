import { Fragment, useMemo, useRef, useState, type ComponentPropsWithRef, type ReactNode } from 'react'
import { Menu } from '@mantine/core'
import { ActionTooltip } from './ActionTooltip'
import { closePopupOnEscape } from '../lib/popupKeyboard'

export interface ActionMenuItem {
    key: string
    label: string
    icon?: ReactNode
    /** Name when rendered as a lone icon button. */
    iconButtonLabel?: string
    onClick: () => void
    disabled?: boolean
    /**
     * Why a disabled item cannot run yet, and how to make it possible; shown under the label.
     * Such an item stays reachable by keyboard and is announced as unavailable (`aria-disabled`).
     */
    hint?: string
    danger?: boolean
    section?: string
}

interface ActionMenuProps {
    label: string
    items: ActionMenuItem[]
    icon?: ReactNode
    iconOnly?: boolean
    /** Row-level size by default; `false` for a page toolbar, beside full-size buttons. */
    compact?: boolean
    /** Lets the caller find the trigger again, to return focus once a form it opened closes. */
    actionKey?: string
}

function ActionTrigger({ direct, ...props }: ComponentPropsWithRef<'button'> & { direct: boolean }) {
    return (
        <button
            {...props}
            aria-haspopup={direct ? undefined : props['aria-haspopup']}
            aria-expanded={direct ? undefined : props['aria-expanded']}
            aria-controls={direct ? undefined : props['aria-controls']}
        />
    )
}

export function ActionMenu({ label, items, icon, iconOnly = false, compact = true, actionKey }: ActionMenuProps) {
    const triggerRef = useRef<HTMLButtonElement>(null)
    const availableItems = useMemo(() => items.filter((item) => !item.disabled), [items])
    // An item that explains itself keeps the menu open-able even when nothing in it can run.
    const explainedItems = useMemo(() => items.filter((item) => item.disabled && item.hint), [items])
    const renderedItems = useMemo(() => {
        return items.map((item, index) => {
            const previousSection = index > 0 ? items[index - 1]?.section : undefined
            const showSection = item.section && item.section !== previousSection

            return {
                item,
                showSection,
                showDivider: index > 0 && showSection,
            }
        })
    }, [items])

    // Keep the trigger mounted when a refresh turns a menu into a direct action.
    // A lone item with a reason stays a menu, so the reason can be read.
    const single = iconOnly && items.length === 1 && explainedItems.length === 0 ? items[0] : undefined
    const iconLabel = single?.icon ? single.iconButtonLabel : undefined
    const onlyIcon = single ? !!iconLabel : iconOnly
    const buttonIcon = single ? single.icon : icon
    const disabled = single ? single.disabled : availableItems.length === 0 && explainedItems.length === 0
    const [opened, setOpened] = useState(false)
    if (single && opened) setOpened(false)
    const tooltip = onlyIcon ? (single ? iconLabel : label) : undefined

    // Capture on the trigger so an open menu takes precedence over its tooltip.
    return (
        <Menu
            opened={!single && opened}
            onChange={next => setOpened(!single && next)}
            position="bottom-end"
            withinPortal
            shadow="md"
            // Reserve the same viewport inset when positioning and sizing a wide menu.
            middlewares={{ shift: { padding: 5 }, size: { padding: 5 } }}
            transitionProps={{ transition: 'pop-top-right' }}
        >
            <ActionTooltip label={tooltip} disabled={disabled}>
                <Menu.Target>
                    <ActionTrigger
                        direct={!!single}
                        ref={triggerRef}
                        type="button"
                        className={`button button-secondary${compact ? ' button-compact' : ''}${single?.danger ? ' button-destructive' : ''}${onlyIcon ? ' button-icon' : ''}`}
                        disabled={disabled}
                        data-action-key={actionKey}
                        onKeyDownCapture={single ? undefined : closePopupOnEscape}
                        aria-label={tooltip}
                        onClick={single ? () => {
                            // Pointer activation does not focus a button in every browser.
                            triggerRef.current?.focus()
                            single.onClick()
                        } : undefined}
                    >
                        {buttonIcon ? <span className="menu-item-icon" aria-hidden="true">{buttonIcon}</span> : null}
                        {onlyIcon ? null : single?.label ?? label}
                    </ActionTrigger>
                </Menu.Target>
            </ActionTooltip>
            {!single && <Menu.Dropdown className="action-menu-dropdown">
                {renderedItems.map(({ item, showSection, showDivider }) => {
                    // Mantine skips disabled items in arrow-key navigation; one with a reason must
                    // stay focusable, so it is only marked unavailable and does nothing when chosen.
                    const explained = !!(item.disabled && item.hint)
                    const className = [
                        item.danger ? 'action-menu-item-danger' : '',
                        explained ? 'action-menu-item-unavailable' : '',
                    ].filter(Boolean).join(' ') || undefined
                    return (
                    <Fragment key={item.key}>
                        {showDivider && <Menu.Divider />}
                        {showSection && <Menu.Label>{item.section}</Menu.Label>}
                        <Menu.Item
                            disabled={explained ? undefined : item.disabled}
                            aria-disabled={explained || undefined}
                            closeMenuOnClick={explained ? false : undefined}
                            leftSection={item.icon ? <span className="menu-item-icon" aria-hidden="true">{item.icon}</span> : undefined}
                            className={className}
                            onClick={() => {
                                if (explained) return
                                // The menu unmounts with the focused item, so a dialog opened from it
                                // would remember nothing to return to; hand focus to the trigger first.
                                triggerRef.current?.focus()
                                item.onClick()
                            }}
                        >
                            {item.hint ? (
                                <>
                                    <span className="action-menu-item-label">{item.label}</span>
                                    <span className="action-menu-item-hint">{item.hint}</span>
                                </>
                            ) : item.label}
                        </Menu.Item>
                    </Fragment>
                    )
                })}
            </Menu.Dropdown>}
        </Menu>
    )
}
