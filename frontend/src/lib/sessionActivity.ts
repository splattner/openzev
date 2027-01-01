import { api, endLocalSession } from './api/client'

const path = '/auth/me/sessions/activity/'

/** Only real, foreground interaction sends activity. The server owns both clocks. */
export function observeSession(seconds: number, onWarning?: (visible: boolean) => void, canUseActivity = () => true) {
    const controller = new AbortController()
    const { signal } = controller
    let nextActivity = 0
    let expiryTimer: number
    let checkTimer: number
    let warningTimer: number
    let pending = false
    let queuedActivity = false
    let deadline: number

    function expire() {
        if (signal.aborted) return
        dispose()
        endLocalSession()
    }

    function schedule(remaining: number) {
        window.clearTimeout(expiryTimer)
        window.clearTimeout(checkTimer)
        window.clearTimeout(warningTimer)
        const ms = Math.max(0, remaining * 1000)
        onWarning?.(ms <= 120_000)
        if (ms > 120_000) warningTimer = window.setTimeout(() => onWarning?.(true), ms - 120_000)
        deadline = Date.now() + ms
        // Another tab may have extended this login. Give the check time to
        // finish, but never wait for the network to hide private data.
        if (ms > 10_000) checkTimer = window.setTimeout(check, ms - 10_000)
        expiryTimer = window.setTimeout(expire, ms)
    }

    async function update(active: boolean) {
        if (signal.aborted) return
        if (Date.now() >= deadline) return expire()
        if (!canUseActivity()) return
        // A foreground interaction can arrive while the visibility check is in flight.
        if (pending) {
            if (active) queuedActivity = true
            return
        }
        pending = true
        const started = Date.now()
        try {
            const { data } = await api.request<{ remaining_seconds: number }>({
                url: path, method: active ? 'post' : 'get', signal, timeout: 5000,
            })
            if (signal.aborted) return
            if (Date.now() >= deadline) return expire()
            schedule(data.remaining_seconds - (Date.now() - started) / 1000)
        } catch {
            // The client handles terminal 401s. Transport failures leave the
            // last confirmed deadline intact, including when completely offline.
        } finally {
            pending = false
            if (queuedActivity && !document.hidden) void update(true)
            queuedActivity = false
        }
    }

    function check() { void update(false) }
    function onVisibility() { if (!document.hidden) check() }
    function activity(event: Event) {
        if (!event.isTrusted || document.hidden || Date.now() < nextActivity) return
        // A pointerdown on Stop or Sign out precedes the click. Reporting it
        // races the request that retires this login and can trigger a stale 401.
        if (event.target instanceof Element && event.target.closest('[data-ends-session]')) return
        nextActivity = Date.now() + 30_000
        void update(true)
    }

    const events = ['pointerdown', 'keydown', 'wheel', 'touchstart']
    function dispose() {
        controller.abort()
        window.clearTimeout(warningTimer)
        onWarning?.(false)
        window.clearTimeout(expiryTimer)
        window.clearTimeout(checkTimer)
        for (const name of events) window.removeEventListener(name, activity, true)
        document.removeEventListener('visibilitychange', onVisibility)
    }

    for (const name of events) window.addEventListener(name, activity, { capture: true, passive: true })
    document.addEventListener('visibilitychange', onVisibility)
    schedule(seconds)
    return dispose
}
