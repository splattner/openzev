import { useEffect, useRef, type RefObject } from 'react'
import { useLocation, useNavigationType } from 'react-router-dom'

/** Stable ref for a new step that replaces content without changing the route. */
export function focusOnMount(element: HTMLElement | null) {
    element?.focus()
}

/**
 * On a pathname change, focus the heading or main. Preserve focus inside the page or a dialog
 * and ignore redirects before the first interaction or navigation (SPEC-2026-04 §7.1).
 */
export function useRouteFocus(mainRef: RefObject<HTMLElement | null>, drawerOpen: boolean) {
    const { pathname, state, key } = useLocation()
    const navigationType = useNavigationType()
    // A bell action can push the same path or replace it after resolving scope.
    const fromBell = navigationType !== 'POP' && state?.fromNotification === true
    const lastBellKey = useRef<string | null>(null)
    const lastPathname = useRef(pathname)
    const hasUserInput = useRef(false)
    const hasNavigated = useRef(fromBell)

    useEffect(() => {
        const markInput = () => { hasUserInput.current = true }
        document.addEventListener('pointerdown', markInput, true)
        document.addEventListener('keydown', markInput, true)
        return () => {
            document.removeEventListener('pointerdown', markInput, true)
            document.removeEventListener('keydown', markInput, true)
        }
    }, [])

    useEffect(() => {
        // Navigation closes the drawer in a separate render. Keep the change pending while main is inert.
        const bellNavigation = fromBell && key !== lastBellKey.current
        if (drawerOpen || (lastPathname.current === pathname && !bellNavigation)) return
        if (bellNavigation) lastBellKey.current = key
        lastPathname.current = pathname
        if (navigationType === 'REPLACE' && !hasUserInput.current && !hasNavigated.current) return
        hasNavigated.current = true
        const main = mainRef.current
        if (!main) return
        const active = document.activeElement
        if (active && active !== document.body && active !== main && active.isConnected && main.contains(active) &&
            !(bellNavigation && active.matches('.notification-bell-trigger'))) return
        if (active?.closest('dialog, [role="dialog"], [role="alertdialog"], [aria-modal="true"]')) return
        const heading = main.querySelector<HTMLElement>('h1')
        ;(heading ?? main).focus()
    }, [pathname, navigationType, mainRef, drawerOpen, fromBell, key])
}
