import type { MfaChallenge, PrivacyNotices, PublicInvoice } from '../../types/api'
import { api, API_BASE_URL } from './client'

const publicApiBase = API_BASE_URL.replace(/\/+$/, '')

/** No cookies, token refresh or Referer containing the invoice or invitation secret. */
export async function fetchPrivacyNotice(): Promise<PrivacyNotices> {
    const response = await fetch(`${publicApiBase}/auth/privacy-notice/`, {
        credentials: 'omit',
        referrerPolicy: 'no-referrer',
    })
    if (!response.ok) throw new Error(response.statusText)
    return response.json()
}

/** A cached error must not retain the request, its bearer or a raw response. */
export class InvoiceRequestError extends Error {
    readonly status: number
    readonly waitSeconds?: number

    constructor(status: number, waitSeconds?: number) {
        super(`Invoice request failed (${status})`)
        this.status = status
        this.waitSeconds = waitSeconds
    }
}

/** Resolve the bearer on every read, including downloads. Never attach the
 * signed-in session or follow a redirect with the invoice credential. */
async function invoiceRequest(prefix: string, secret: string, resource: '' | 'pdf/' | 'charts/') {
    if (!/^[a-zA-Z0-9_-]+$/.test(prefix)) throw new Error('Invalid invoice prefix')
    const response = await fetch(`${publicApiBase}/public/invoices/${prefix}/${resource}`, {
        headers: { Authorization: `Bearer ${secret}` },
        credentials: 'omit',
        referrerPolicy: 'no-referrer',
        redirect: 'error',
        cache: 'no-store',
    })
    if (!response.ok) {
        // A 404 removes cached details immediately, even if the body is empty.
        if (response.status !== 429) throw new InvoiceRequestError(response.status)
        const data = await response.json().catch(() => null)
        const delay = data?.code === 'throttled' ? data.params?.wait_seconds : undefined
        throw new InvoiceRequestError(response.status, typeof delay === 'number' ? delay : undefined)
    }
    return response
}

export async function fetchPublicInvoice(prefix: string, secret: string): Promise<PublicInvoice> {
    const response = await invoiceRequest(prefix, secret, '')
    return response.json()
}

export async function fetchPublicInvoicePdf(prefix: string, secret: string): Promise<Blob> {
    const response = await invoiceRequest(prefix, secret, 'pdf/')
    const type = response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase()
    if (type && type !== 'application/pdf') throw new Error('Expected an invoice PDF')
    return response.blob()
}

/**
 * Ask for a sign-in link, identified by the invoice link itself.
 *
 * The server uses the participant's address. Once past throttling, a parsed
 * request returns 202 whether or not a message was sent.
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
    const { data } = await api.post('/public/magic-link/consume/', { token }, { signIn: true })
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
    const { data } = await api.post('/public/onboarding/consume/', { prefix, s: secret }, { signIn: true })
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
    const response = await invoiceRequest(prefix, secret, 'charts/')
    return response.json()
}
