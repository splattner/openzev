import axios, { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import i18next from 'i18next'
import type { CsrfToken } from '../../types/api'

declare module 'axios' {
  interface AxiosRequestConfig {
    skipAuthReplay?: boolean
    sessionPost?: boolean
  }
}

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

const apiUrl = typeof window === 'undefined' ? null : new URL(API_BASE_URL, window.location.href)
const sameHost = apiUrl && apiUrl.protocol === location.protocol && apiUrl.hostname === location.hostname

export const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  xsrfHeaderName: 'X-CSRFToken',
})

// Request-localized messages, including invitations, follow the selected app language.
api.interceptors.request.use((config) => {
  if (i18next.language && !config.headers.has('Accept-Language')) {
    config.headers.set('Accept-Language', i18next.language)
  }
  return config
})

export const csrfPath = '/auth/csrf/'
const bootstrapTimeout = 10_000
export const sessionTimeout = 30_000
// A lock holder may still need both the bootstrap and a credential exchange.
const lockTimeout = bootstrapTimeout + sessionTimeout + 5_000
let csrfPromise: Promise<string> | null = null
let refreshPromise: Promise<void> | null = null
let sessionChange: Promise<unknown> | null = null
let requestVersion = 0
let signedInVersion: number | undefined
type AuthRequest = InternalAxiosRequestConfig & { _retry?: boolean; _sessionVersion?: string }

// A counter shared by tabs on this origin. Never store an account identifier,
// token or credential. Re-read it inside the lock, before using shared cookies.
const sessionKey = 'openzev.sessionVersion'

function sharedVersion(advance = false): number {
  try {
    const version = Number(localStorage.getItem(sessionKey)) || 0
    if (!advance) return version
    localStorage.setItem(sessionKey, String(version + 1))
    return version + 1
  } catch {
    return 0 // Storage disabled. The in-tab guard still applies.
  }
}

/** Bind setup and profile recovery to the session that accepted the credential. */
export function captureSignIn(): () => boolean {
  const version = signedInVersion ?? sharedVersion()
  return () => version === sharedVersion()
}

function currentVersion(): string {
  return `${requestVersion}:${sharedVersion()}`
}

function bootstrapCsrf(): Promise<string> {
  // Share only the in-flight GET. Sign-in rotates the secret, including
  // when another tab signs in, so never cache a resolved token.
  csrfPromise ??= api.get<CsrfToken>(csrfPath, { withXSRFToken: false, timeout: bootstrapTimeout })
    .then(({ data }) => {
      if (typeof data?.csrfToken !== 'string' || !data.csrfToken) throw new AxiosError('Missing CSRF token')
      return data.csrfToken
    })
    .finally(() => { csrfPromise = null })
  return csrfPromise
}

// A second tab shares cookies, but not this client's promises. Serialize
// responses that set or clear them across tabs when Web Locks is available.
async function writeSession<T>(send: () => Promise<T>): Promise<T> {
  const locks = globalThis.navigator?.locks
  if (!locks) return send()
  const signal = AbortSignal.timeout?.(lockTimeout)
  try {
    return await locks.request('openzev-session', { signal }, send)
  } catch (error) {
    if (signal?.aborted && !axios.isAxiosError(error)) throw new AxiosError('Session lock timed out')
    throw error
  }
}

export async function postSession<T = unknown>(url: string, data?: object, phase: 'begin' | 'complete' = 'complete') {
  const previous = sessionChange ?? refreshPromise
  const logout = url === '/auth/logout/'
  const version = sharedVersion()
  requestVersion++
  const change = (async () => {
    if (previous) await previous.catch(() => undefined)
    return writeSession(async () => {
      if (logout && version !== sharedVersion()) throw new AxiosError('Session changed before logout')
      const response = await api.post<T>(url, data, { sessionPost: true, timeout: sessionTimeout })
      const challenge = (response.data as { mfa_required?: boolean } | undefined)?.mfa_required
      if (phase === 'complete' && !challenge) {
        const nextVersion = sharedVersion(true)
        signedInVersion = logout ? undefined : nextVersion
      }
      return response
    })
  })()
  sessionChange = change
  try {
    return await change
  } finally {
    if (sessionChange === change) sessionChange = null
  }
}

api.interceptors.request.use(async (config: AuthRequest) => {
  // Requests started during a switch still carry the outgoing cookies.
  // Never refresh or replay them, even if their 401 arrives after the switch.
  config._sessionVersion = sessionChange ? undefined : currentVersion()
  if (!apiUrl || !config.method || ['get', 'head', 'options'].includes(config.method)) return config

  const target = new URL(api.getUri({ baseURL: config.baseURL, url: config.url }), window.location.href)
  if (target.origin !== apiUrl.origin) {
    if (config.sessionPost) throw new AxiosError('Unexpected sign-in origin')
    config.withXSRFToken = false
    return config
  }
  if (config.sessionPost || !sameHost) {
    config.withXSRFToken = false
    config.headers.set('X-CSRFToken', await bootstrapCsrf())
  } else if (config.withXSRFToken !== false) {
    // Sign-in can replace the cookie after startup. Prefer the host-only name.
    config.xsrfCookieName = /(?:^|;[ \t]*)__Host-csrftoken=/.test(document.cookie) ? '__Host-csrftoken' : 'csrftoken'
    if (apiUrl.origin !== window.location.origin) config.withXSRFToken = true
  }
  return config
})

export function sessionEnded(response: AxiosResponse): boolean {
  return response.headers?.['x-openzev-session-ended'] === 'true'
}

async function refreshAccessToken(version: string): Promise<void> {
  await writeSession(async () => {
    if (version !== currentVersion()) throw new AxiosError('Session changed before refresh')
    await api.post('/auth/token/refresh/', null, { timeout: sessionTimeout })
  })
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const status = error.response?.status
    const originalRequest = error.config as AuthRequest | undefined

    if (
      status !== 401 ||
      !originalRequest ||
      originalRequest._retry ||
      originalRequest._sessionVersion !== currentVersion() ||
      originalRequest.sessionPost ||
      originalRequest.url === csrfPath ||
      originalRequest.url?.includes('/auth/token/')
    ) {
      throw error
    }

    originalRequest._retry = true

    if (!refreshPromise) {
      refreshPromise = refreshAccessToken(originalRequest._sessionVersion).finally(() => {
        refreshPromise = null
      })
    }

    try {
      await refreshPromise
    } catch (refreshError) {
      // Preserve the terminal impersonation signal for the caller, including
      // stop when the access cookie expired before it reached the view.
      if (axios.isAxiosError<{ code?: string }>(refreshError)
          && refreshError.response?.data?.code === 'impersonation_session_expired') {
        throw refreshError
      }
      // An offline refresh cannot confirm that a browser session has ended.
      if (originalRequest.method === 'get' && originalRequest.url === '/auth/me/') throw refreshError
      throw error
    }

    // Single-attempt requests only refresh credentials for subsequent calls.
    if (originalRequest.skipAuthReplay || originalRequest._sessionVersion !== currentVersion()) throw error
    return api.request(originalRequest)
  },
)
