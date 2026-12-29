import { useLayoutEffect, useRef } from 'react'

/**
 * For a list whose rows leave once they are dealt with: when the refresh after an action removes
 * the control that had the focus, move the focus to the list instead of losing it.
 * Spread `list` on an element with `tabIndex={-1}` and call `expectRemoval` when the action succeeds.
 */
export function useListFocus<T extends HTMLElement>(rows: unknown) {
    const list = useRef<T>(null)
    const expected = useRef(false)
    useLayoutEffect(() => {
        if (!expected.current) return
        expected.current = false
        if (!list.current || document.activeElement !== document.body) return
        list.current.focus({ preventScroll: true })
    }, [rows])
    return { list, expectRemoval: () => { expected.current = true } }
}
