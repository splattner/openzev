import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { ActionTooltip } from './ActionTooltip'
import { useTranslation } from 'react-i18next'
import {
    fetchNotifications,
    fetchUnreadNotificationCount,
    markAllNotificationsRead,
    markNotificationRead,
} from '../lib/api/notifications'
import { queryKeys } from '../lib/api/queryKeys'
import { formatDateTime, useOptionalAppSettings } from '../lib/appSettings'
import { notificationLink, notificationText } from '../lib/notifications'
import type { Notification } from '../types/api'
import { Notice, QueryErrorNotice } from './Notice'
import { IconSvg } from './IconSvg'

const POLL_INTERVAL_MS = 60_000
const BADGE_CAP = 99

function BellIcon() {
    return <IconSvg path="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9m4.3 13a1.94 1.94 0 0 0 3.4 0" />
}

/** The shell's bell: an unread count, and a panel of recent notifications that lead to what they are about. */
export function NotificationBell({ target = null }: { target?: HTMLElement | null }) {
    const { t } = useTranslation()
    const settings = useOptionalAppSettings() ?? undefined
    const navigate = useNavigate()
    const queryClient = useQueryClient()
    const [open, setOpen] = useState(false)
    const rootRef = useRef<HTMLDivElement | null>(null)
    const triggerRef = useRef<HTMLButtonElement | null>(null)
    const panelId = useId()
    const headingRef = useRef<HTMLHeadingElement>(null)

    // A background count refresh can remove the focused button without a click.
    const markAllRef = useCallback((button: HTMLButtonElement | null) => {
        if (!button) return
        return () => {
            if (document.activeElement === button) headingRef.current?.focus()
        }
    }, [])

    // Polled while the tab is visible (no websockets in this version).
    const countQuery = useQuery({
        queryKey: queryKeys.notifications.unreadCount(),
        queryFn: fetchUnreadNotificationCount,
        refetchInterval: POLL_INTERVAL_MS,
        refetchIntervalInBackground: false,
    })
    const listQuery = useQuery({
        queryKey: queryKeys.notifications.list(),
        queryFn: () => fetchNotifications(),
        enabled: open,
    })

    const invalidate = () => queryClient.invalidateQueries({ queryKey: queryKeys.notifications.all })
    const readOne = useMutation({ mutationFn: markNotificationRead, onSuccess: invalidate })
    const readAll = useMutation({ mutationFn: () => markAllNotificationsRead(), onSuccess: invalidate })

    useEffect(() => {
        if (!open) return
        function dismissOutside(event: MouseEvent | FocusEvent) {
            if (rootRef.current && !rootRef.current.contains(event.target as Node)) setOpen(false)
        }
        function onKeyDown(event: KeyboardEvent) {
            if (event.key === 'Escape') {
                setOpen(false)
                triggerRef.current?.focus()
            }
        }
        document.addEventListener('mousedown', dismissOutside)
        document.addEventListener('focusin', dismissOutside)
        document.addEventListener('keydown', onKeyDown)
        return () => {
            document.removeEventListener('mousedown', dismissOutside)
            document.removeEventListener('focusin', dismissOutside)
            document.removeEventListener('keydown', onKeyDown)
        }
    }, [open])

    const unread = countQuery.data ?? 0
    const items = listQuery.data?.results ?? []
    const loading = listQuery.isPending || (!items.length && listQuery.isFetching)
    const empty = listQuery.isSuccess && !items.length && !listQuery.isFetching
    // The count can advance independently of the cached page.
    const listFailed = !loading && (listQuery.isError || (empty && unread > 0))
    const showCommunity = new Set(items.map((item) => item.zev)).size > 1

    function openNotification(notification: Notification, link: string | null) {
        if (notification.read_at === null) readOne.mutate(notification.id)
        setOpen(false)
        if (link) navigate(link)
    }

    const triggerLabel = unread > 0 ? t('notifications.triggerUnread', { count: unread }) : t('notifications.trigger')
    const bell = (
        <div className="notification-bell" ref={rootRef}>
            <ActionTooltip label={triggerLabel} disabled={open}>
                <button
                    ref={triggerRef}
                    type="button"
                    className="notification-bell-trigger"
                    aria-expanded={open}
                    aria-controls={panelId}
                    aria-label={triggerLabel}
                    onClick={() => {
                        if (readAll.isError) readAll.reset()
                        setOpen((previous) => !previous)
                    }}
                >
                    <BellIcon />
                    {unread > 0 && (
                        <span className="notification-bell-badge" aria-hidden="true">
                            {unread > BADGE_CAP ? `${BADGE_CAP}+` : unread}
                        </span>
                    )}
                </button>
            </ActionTooltip>
            {open && (
                <div className="notification-panel" id={panelId} role="dialog" aria-label={t('notifications.title')}>
                    <div className="notification-panel-header">
                        <h2 ref={headingRef} tabIndex={-1}>{t('notifications.title')}</h2>
                        {unread > 0 && (
                            <button
                                ref={markAllRef}
                                type="button"
                                className="button button-secondary button-compact"
                                disabled={readAll.isPending}
                                onClick={() => {
                                    headingRef.current?.focus()
                                    readAll.mutate()
                                }}
                            >
                                {t('notifications.markAllRead')}
                            </button>
                        )}
                    </div>
                    {readAll.isError && unread > 0 && (
                        <Notice tone="error">{t('notifications.markAllReadError')}</Notice>
                    )}
                    {listFailed && (
                        <QueryErrorNotice
                            query={listQuery}
                            messageKey="notifications.loadError"
                            hasContent={items.length > 0}
                            beforeRetry={() => {
                                headingRef.current?.focus()
                                void countQuery.refetch()
                            }}
                        />
                    )}
                    {loading && (
                        <p className="notification-panel-empty" role="status">{t('common.loading')}</p>
                    )}
                    {empty && unread === 0 && (
                        <p className="notification-panel-empty">{t('notifications.empty')}</p>
                    )}
                    {items.length > 0 && (
                        <ul className="notification-list">
                            {items.map((notification) => {
                                const isUnread = notification.read_at === null
                                const link = notificationLink(notification)
                                const actionable = isUnread || !!link
                                const Item = actionable ? 'button' : 'div'
                                return (
                                    <li key={notification.id}>
                                        <Item
                                            type={actionable ? 'button' : undefined}
                                            className={`notification-item${isUnread ? ' is-unread' : ''}`}
                                            onClick={actionable ? () => openNotification(notification, link) : undefined}
                                        >
                                            <span className="notification-item-text">
                                                {isUnread && (
                                                    <span className="visually-hidden">{t('notifications.unreadMarker')} </span>
                                                )}
                                                {notificationText(t, notification, settings)}
                                            </span>
                                            <span className="notification-item-meta">
                                                {(showCommunity || notification.type === 'metering.gap') && <span>{notification.zev_name} · </span>}
                                                {formatDateTime(notification.created_at, settings)}
                                            </span>
                                        </Item>
                                    </li>
                                )
                            })}
                        </ul>
                    )}
                </div>
            )}
        </div>
    )
    return target ? createPortal(bell, target) : bell
}
