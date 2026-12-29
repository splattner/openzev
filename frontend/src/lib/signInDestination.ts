import { singleParam } from './linkParams'
import { billingRangeFromParams } from './billingPeriod'

/** Rebuild known email destinations. Never navigate directly to a supplied return URL. */
export function signInDestination(value: unknown): string {
    if (typeof value !== 'string') return '/'
    const separator = value.indexOf('?')
    const path = separator < 0 ? value : value.slice(0, separator)
    const params = new URLSearchParams(separator < 0 ? '' : value.slice(separator + 1))
    if (path === '/me/documents') return '/me/documents'
    if (path === '/account' && singleParam(params, 'tab') === 'teams') return '/account?tab=teams'
    if (path === '/metering/quality') {
        const zev = singleParam(params, 'zev')
        const range = billingRangeFromParams(singleParam(params, 'period_start'), singleParam(params, 'period_end'))
        if (zev && range) {
            return '/metering/quality?' + new URLSearchParams({ zev, period_start: range.from, period_end: range.to })
        }
    }
    return '/'
}

const OAUTH_DESTINATION = 'openzev.oauth.destination'

// OAuth leaves the app, so navigation state alone cannot carry the link.
export function rememberOAuthDestination(destination: string) {
    try {
        sessionStorage.setItem(OAUTH_DESTINATION, signInDestination(destination))
    } catch {
        // Storage may be unavailable. Sign-in must still work.
    }
}

export function consumeOAuthDestination(fallback = '/'): string {
    try {
        const destination = sessionStorage.getItem(OAUTH_DESTINATION)
        sessionStorage.removeItem(OAUTH_DESTINATION)
        return signInDestination(destination ?? fallback)
    } catch {
        return signInDestination(fallback)
    }
}
