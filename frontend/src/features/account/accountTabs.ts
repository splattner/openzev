export type AccountTab = 'profile' | 'security' | 'tokens' | 'teams'

export const ACCOUNT_TABS: AccountTab[] = ['profile', 'security', 'tokens', 'teams']

/**
 * A valid tab parameter wins. OAuth callbacks default to Security.
 * Other visits default to Profile.
 */
export function resolveAccountTab(params: URLSearchParams): AccountTab {
    // `api-keys` was this tab's name before it also held analytics and energy data tokens.
    const requested = params.get('tab') === 'api-keys' ? 'tokens' : params.get('tab')
    if (ACCOUNT_TABS.includes(requested as AccountTab)) return requested as AccountTab
    if (params.has('oauth_linked') || params.has('oauth_error')) return 'security'
    return 'profile'
}
