import { useCallback, useLayoutEffect, useRef, type RefObject } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useMinWidth } from '../lib/useMinWidth'
import { allowNavigation } from './useDraftGuard'

type SelectionOrigin = { param: string; pathname: string; search: string; hash: string }

type Options = {
    param: string
    visibleId: string | null
    minWidth: number
    relatedParams?: readonly string[]
    relatedHash?: string
    suspended?: boolean
    navigationBypass?: RefObject<boolean>
}

/** Layout and navigation for a read-only record pane opened from a list (§6.2). */
export function useListPane({
    param, visibleId, minWidth, relatedParams, relatedHash, suspended = false, navigationBypass,
}: Options) {
    const location = useLocation()
    const navigate = useNavigate()
    const [measure, wide] = useMinWidth<HTMLDivElement>(minWidth)
    const list = useRef<HTMLDivElement>(null)
    const listHeading = useRef<HTMLHeadingElement>(null)
    const title = useRef<HTMLHeadingElement>(null)
    const hidden = visibleId !== null && !wide
    const committed = useRef({ location, visibleId, wide })
    const previousId = useRef<string | null>(null)
    const pendingFocus = useRef<string | null>(null)
    const listScroll = useRef<number | null>(null)

    useLayoutEffect(() => {
        committed.current = { location, visibleId, wide }
    }, [location, visibleId, wide])

    useLayoutEffect(() => {
        if (suspended) return
        const wasOpen = previousId.current
        previousId.current = visibleId
        const arrivedAtRecord = !wasOpen && document.activeElement === document.body
        if (visibleId && (pendingFocus.current === visibleId || arrivedAtRecord) && title.current) {
            pendingFocus.current = null
            title.current.focus({ preventScroll: true })
            if (hidden || arrivedAtRecord) title.current.closest('.detail-pane')?.scrollIntoView?.({ block: 'start' })
        } else if (!visibleId && wasOpen) {
            const opener = Array.from(list.current?.querySelectorAll<HTMLButtonElement>('[data-record-open]') ?? [])
                .find((button) => button.dataset.recordOpen === wasOpen)
            const focusTarget = opener ?? listHeading.current
            focusTarget?.focus({ preventScroll: true })
        }
        if (!visibleId && listScroll.current !== null) {
            if (window.scrollY !== listScroll.current) window.scrollTo(0, listScroll.current)
            listScroll.current = null
        }
    }, [visibleId, hidden, suspended])

    const updateSelection = useCallback((id: string | null, closeWithBack = false, onlyForId?: string) => {
        const current = committed.current
        const { pathname, search, hash, state } = current.location
        const params = new URLSearchParams(search)
        const selected = params.get(param)
        if (id === selected || (onlyForId && onlyForId !== selected)) return
        params.delete(param)
        relatedParams?.forEach((key) => params.delete(key))
        const remainingHash = hash === relatedHash ? '' : hash
        const listSearch = params.toString()
        const listUrl = { pathname, search: listSearch, hash: remainingHash }
        const fromList = id !== null && !current.visibleId && selected === null
        const listEntry: SelectionOrigin = { param, pathname, search: new URLSearchParams(search).toString(), hash }
        const openedFrom = (state as { listPaneFrom?: SelectionOrigin } | null)?.listPaneFrom
        if (id) {
            params.set(param, id)
            pendingFocus.current = id
            if (!current.visibleId && !current.wide) listScroll.current = window.scrollY
        }

        const change = () => {
            if (closeWithBack && openedFrom?.param === param && openedFrom.pathname === pathname &&
                openedFrom.search === listSearch && openedFrom.hash === remainingHash) {
                navigate(-1)
                return
            }
            navigate({ ...listUrl, search: params.toString() }, {
                replace: !fromList,
                preventScrollReset: true,
                state: { ...state, listPaneFrom: fromList ? listEntry : id ? openedFrom : undefined },
            })
        }
        if (navigationBypass) allowNavigation(navigationBypass, change)
        else change()
    }, [navigate, navigationBypass, param, relatedHash, relatedParams])

    const open = useCallback((id: string) => updateSelection(id), [updateSelection])
    return {
        measure, wide, hidden, list, listHeading, title, open,
        close: () => updateSelection(null, true),
        clear: (onlyForId?: string) => updateSelection(null, false, onlyForId),
    }
}
