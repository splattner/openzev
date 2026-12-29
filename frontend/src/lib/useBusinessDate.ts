import { useSyncExternalStore } from 'react'
import { businessDayStartMs, nextIsoDate, todayBusinessIso } from './dates'

const listeners = new Set<() => void>()
let timer: number | undefined

function scheduleMidnight() {
    window.clearTimeout(timer)
    const midnight = businessDayStartMs(nextIsoDate(todayBusinessIso()))
    timer = window.setTimeout(refresh, Math.max(0, midnight - Date.now()))
}

function refresh() {
    // A suspended tab can miss several midnights, including a clock change.
    scheduleMidnight()
    listeners.forEach(notify => notify())
}

function onVisibilityChange() {
    if (document.visibilityState === 'visible') refresh()
}

function subscribe(notify: () => void) {
    listeners.add(notify)
    if (listeners.size === 1) {
        scheduleMidnight()
        document.addEventListener('visibilitychange', onVisibilityChange)
        window.addEventListener('focus', refresh)
        window.addEventListener('pageshow', refresh)
    }
    return () => {
        listeners.delete(notify)
        if (listeners.size) return
        window.clearTimeout(timer)
        timer = undefined
        document.removeEventListener('visibilitychange', onVisibilityChange)
        window.removeEventListener('focus', refresh)
        window.removeEventListener('pageshow', refresh)
    }
}

/** Swiss civil date shared by page defaults and open menus (ADR 0026). */
export function useBusinessDate() {
    return useSyncExternalStore(subscribe, todayBusinessIso, todayBusinessIso)
}
