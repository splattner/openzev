import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import axios from 'axios'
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
import { isAccessLost } from '../lib/api/errors'
import { formatDateTime, useOptionalAppSettings } from '../lib/appSettings'
import { notificationLink, notificationText } from '../lib/notifications'
import type { Notification } from '../types/api'
import { Notice, QueryErrorNotice } from './Notice'
import { IconSvg } from './IconSvg'
import { TablePaginationFooter } from './TablePaginationFooter'

const POLL_INTERVAL_MS = 60_000
const BADGE_CAP = 99
const PAGE_SIZE = 20 // Matches the backend page size.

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
    const [page, setPage] = useState(1)
    const [unreadOnly, setUnreadOnly] = useState(false)
    const rootRef = useRef<HTMLDivElement | null>(null)
    const triggerRef = useRef<HTMLButtonElement | null>(null)
    const panelId = useId()
    const headingRef = useRef<HTMLHeadingElement>(null)

    // A poll can remove or disable a nested control while its row, pagination
    // footer or retry notice stays mounted.
    const panelFocus = useRef<HTMLElement | null>(null)
    useLayoutEffect(() => {
        const focused = panelFocus.current
        if (!open) panelFocus.current = null
        else if (focused && (!focused.isConnected || focused.matches(':disabled')) &&
            (document.activeElement === document.body || document.activeElement === focused)) {
            headingRef.current?.focus()
        }
    })

    // Polled while the tab is visible (no websockets in this version).
    const countQuery = useQuery({
        queryKey: queryKeys.notifications.unreadCount(),
        queryFn: fetchUnreadNotificationCount,
        refetchInterval: POLL_INTERVAL_MS,
        refetchIntervalInBackground: false,
    })
    const listQuery = useQuery({
        queryKey: queryKeys.notifications.list(page, unreadOnly),
        queryFn: async () => {
            try {
                return await fetchNotifications({ page: page > 1 ? page : undefined, unread: unreadOnly || undefined })
            } catch (error) {
                // Replace an inaccessible cached page, even if a later retry
                // fails offline. Transient failures alone retain cached rows.
                if (page > 1 && axios.isAxiosError(error) && error.response?.status === 404) {
                    return { count: 0, results: [], next: null, previous: null }
                }
                if (isAccessLost(error)) return null
                throw error
            }
        },
        enabled: open,
        // Preserve the controls on page turns without showing stale clickable rows.
        placeholderData: (previous, query) => previous && query?.queryKey[3] === unreadOnly
            ? { ...previous, results: [] } : undefined,
        refetchInterval: query => query.state.status === 'success' && query.state.data?.results.length
            ? POLL_INTERVAL_MS : false,
    })

    function resetList() {
        setPage(1)
        setUnreadOnly(false)
    }

    const { lists, unreadCount, list: listKey } = queryKeys.notifications
    const readOne = useMutation({
        mutationFn: markNotificationRead,
        onSuccess: () => {
            void queryClient.invalidateQueries({ queryKey: lists })
            void queryClient.invalidateQueries({ queryKey: unreadCount() })
        },
    })
    const readAll = useMutation({
        mutationFn: () => markAllNotificationsRead(),
        onSuccess: async () => {
            // Retire old reads without fetching an unread page that no longer exists.
            await queryClient.cancelQueries({ queryKey: lists })
            void queryClient.invalidateQueries({ queryKey: lists, refetchType: 'none' })
            resetList()
            void queryClient.invalidateQueries({ queryKey: unreadCount() })
            void queryClient.invalidateQueries({ queryKey: listKey() })
        },
    })

    useEffect(() => {
        if (!open) return
        function dismissOutside(event: MouseEvent | FocusEvent) {
            if (rootRef.current && !rootRef.current.contains(event.target as Node)) setOpen(false)
        }
        function onKeyDown(event: KeyboardEvent) {
            if (event.key === 'Escape' && !event.defaultPrevented) {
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
    const list = listQuery.data
    const items = list?.results ?? []
    const multiplePages = !!list && list.count > PAGE_SIZE
    const loading = listQuery.isPending || listQuery.isPlaceholderData || (!items.length && listQuery.isFetching)
    const empty = listQuery.isSuccess && !loading && list !== null && !items.length
    // Reading elsewhere can remove the last row of a later page.
    useEffect(() => {
        if (open && empty && page > 1) {
            headingRef.current?.focus()
            setPage(1)
        }
    }, [open, empty, page])
    // The count can advance independently of the cached page.
    const listFailed = !loading && (list === null || listQuery.isError || (empty && page === 1 && unread > 0))
    const showCommunity = new Set(items.map((item) => item.zev)).size > 1

    function showPage(next: number) {
        headingRef.current?.focus()
        setPage(next)
    }

    function openNotification(notification: Notification, link: string | null) {
        if (notification.read_at === null) readOne.mutate(notification.id)
        setOpen(false)
        triggerRef.current?.focus()
        if (link === '/me/documents') {
            const queryKey = queryKeys.inbox.list('mine')
            void queryClient.cancelQueries({ queryKey })
            void queryClient.invalidateQueries({ queryKey })
        }
        if (link) navigate(link, { state: { fromNotification: true } })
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
                        if (!open) {
                            resetList()
                            void countQuery.refetch()
                        }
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
                <div className="notification-panel" id={panelId} role="dialog" aria-label={t('notifications.title')}
                    onFocusCapture={event => { panelFocus.current = event.target }}>
                    <div className="notification-panel-header">
                        <h2 ref={headingRef} tabIndex={-1}>{t('notifications.title')}</h2>
                        {unread > 0 && (
                            <button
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
                    {(unreadOnly || multiplePages) && (
                        <label className="checkbox-row notification-filter">
                            <input type="checkbox" checked={unreadOnly} onChange={event => {
                                setPage(1)
                                setUnreadOnly(event.target.checked)
                            }} />
                            {t('notifications.unreadOnly')}
                        </label>
                    )}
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
                    {empty && page === 1 && !listFailed && (
                        <p className="notification-panel-empty">{t('notifications.empty')}</p>
                    )}
                    {items.length > 0 && (
                        <ul className="notification-list" key={page}>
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
                                                {(showCommunity || notification.audience === 'manager') && <span>{notification.zev_name} · </span>}
                                                {formatDateTime(notification.created_at, settings)}
                                            </span>
                                        </Item>
                                    </li>
                                )
                            })}
                        </ul>
                    )}
                    {multiplePages && (
                        <div className="notification-pages">
                            <TablePaginationFooter pageIndex={page - 1} pageSize={PAGE_SIZE} rowCount={list.count}
                                loading={listQuery.isFetching} onPageChange={index => showPage(index + 1)} />
                        </div>
                    )}
                </div>
            )}
        </div>
    )
    return target ? createPortal(bell, target) : bell
}
