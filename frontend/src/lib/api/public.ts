import type { MfaChallenge, PrivacyNotices, PublicInvoice } from '../../types/api'
import { api, API_BASE_URL } from './client'

/** No cookies, token refresh or Referer containing the invoice or invitation secret. */
export async function fetchPrivacyNotice(): Promise<PrivacyNotices> {
    const response = await fetch(`${API_BASE_URL}/auth/privacy-notice/`, {
        credentials: 'omit',
        referrerPolicy: 'no-referrer',
    })
    if (!response.ok) throw new Error(response.statusText)
    return response.json()
}

/**
 * Invalid, revoked and disabled invoice links all return 404 to avoid disclosing which links
 * exist. This also avoids a session refresh on the public page.
 */
export async function fetchPublicInvoice(prefix: string, secret: string): Promise<PublicInvoice> {
    const { data } = await api.get<PublicInvoice>(`/public/invoices/${prefix}/`, {
        params: { s: secret },
    })
    return data
}

/** The PDF for that invoice. A plain URL: the browser fetches it directly. */
export function publicInvoicePdfUrl(prefix: string, secret: string): string {
    return `${API_BASE_URL}/public/invoices/${prefix}/pdf/?s=${encodeURIComponent(secret)}`
}

/**
 * Ask for a sign-in link, identified by the invoice link itself.
 *
 * There is deliberately no email parameter: the destination comes from the
 * participant record, never from the caller. That is what makes account
 * enumeration impossible here rather than merely hard — and it is why the
 * response is always 202, whatever the outcome.
 */
export async function requestMagicLink(prefix: string, secret: string): Promise<void> {
    await api.post('/public/magic-link/request/', { prefix, s: secret })
}

export interface LinkChallenge {
    mfaRequired: true
    mfaToken: string
    methods: MfaChallenge['methods']
}

/** Either the link produced a session directly, or the linked account has a
 * second factor and completing sign-in needs submitMfaChallenge() first —
 * see spec 2026-09-two-factor-authentication.md §5.4, doors 5 and 6. */
export type LinkConsumeResult<T extends object = object> =
    | ({ mfaRequired: false } & T)
    | LinkChallenge

/** Trade a one-time link for a session. Throws on an expired or used link. */
export async function consumeMagicLink(token: string): Promise<LinkConsumeResult> {
    const { data } = await api.post('/public/magic-link/consume/', { token })
    if (data?.mfa_required) {
        return { mfaRequired: true, mfaToken: data.mfa_token, methods: data.methods }
    }
    return { mfaRequired: false }
}

export interface OnboardingConsumeResult {
    zev_name: string
    participant_name: string
}

/**
 * Sign in as the participant an onboarding link was sent to.
 *
 * One step, unlike the invoice magic link: the credential is the link
 * itself, so there is nothing left to prove by requesting a second one.
 * Unlike a magic link, this can be called again later — the link is not
 * spent by using it, only by being revoked.
 */
export async function consumeOnboardingLink(
    prefix: string,
    secret: string,
): Promise<LinkConsumeResult<OnboardingConsumeResult>> {
    const { data } = await api.post('/public/onboarding/consume/', { prefix, s: secret })
    if (data?.mfa_required) {
        return { mfaRequired: true, mfaToken: data.mfa_token, methods: data.methods }
    }
    return { mfaRequired: false, zev_name: data.zev_name, participant_name: data.participant_name }
}

export interface PublicInvoiceChart {
    key: 'energy' | 'hourly' | 'flow'
    title: string
    description: string
    svg: string
}

/**
 * The server supplies headings in the invoice language to match labels embedded in the SVGs. A
 * chart with no data is omitted.
 */
export interface PublicInvoiceCharts {
    title: string
    intro: string
    charts: PublicInvoiceChart[]
}

/** Fetch charts separately so a full period of allocation work cannot delay the invoice figures. */
export async function fetchPublicInvoiceCharts(
    prefix: string,
    secret: string,
): Promise<PublicInvoiceCharts> {
    const { data } = await api.get<PublicInvoiceCharts>(
        `/public/invoices/${prefix}/charts/`,
        { params: { s: secret } },
    )
    return data
}
