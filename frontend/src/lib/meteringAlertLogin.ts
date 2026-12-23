/** Only the Data Quality query can survive sign-in, never an arbitrary return URL. */
export function meteringAlertDestination(search: unknown): string {
    const params = new URLSearchParams(typeof search === 'string' ? search : '')
    return params.has('zev') ? `/metering/quality?${params}` : '/'
}

const OAUTH_ALERT = 'openzev.oauth.meteringAlert'

// OAuth leaves the app, so navigation state alone cannot carry the link.
export function rememberOAuthAlert(search: unknown) {
    try {
        if (typeof search === 'string') sessionStorage.setItem(OAUTH_ALERT, search)
        else sessionStorage.removeItem(OAUTH_ALERT)
    } catch {
        // Storage may be unavailable. Sign-in must still work.
    }
}

export function consumeOAuthAlert(): string {
    try {
        const search = sessionStorage.getItem(OAUTH_ALERT)
        sessionStorage.removeItem(OAUTH_ALERT)
        return meteringAlertDestination(search)
    } catch {
        return '/'
    }
}
