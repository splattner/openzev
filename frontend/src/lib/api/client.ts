import axios, { AxiosError, type AxiosResponse, type InternalAxiosRequestConfig } from 'axios'
import i18next from 'i18next'
import type { CsrfToken } from '../../types/api'
import { withSessionLock, writerTimeout } from './sessionLock'

declare module 'axios' {
  interface AxiosRequestConfig {
    skipAuthReplay?: boolean
    sessionPost?: boolean
    /** Serialize the cookie write. A switch also binds subsequent reads to the new login. */
    sessionWrite?: 'switch' | 'replace'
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

// This opaque display handle only restricts a request. It cannot authenticate one.
let pageSession: string | undefined
let sessionEpoch = 0

export function bindPageSession(context?: string) {
  if (context && context === pageSession) return
  pageSession = context
  sessionEpoch += 1
  refreshPromise = null
}

export function currentPageSession() {
  return pageSession
}

export function endLocalSession(reason?: 'changed') {
  bindPageSession()
  window.dispatchEvent(new CustomEvent('openzev:session-ended', { detail: reason }))
}

const refreshPath = '/auth/token/refresh/'

// Request-localized messages, including invitations, follow the selected app language.
api.interceptors.request.use((config: AuthRequest) => {
  if (i18next.language && !config.headers.has('Accept-Language')) {
    config.headers.set('Accept-Language', i18next.language)
  }
  const url = config.url ?? ''
  config._epoch = sessionEpoch
  if (pageSession && url.startsWith('/') && !url.startsWith('//') && !config.headers.has('X-OpenZEV-Session')) {
    config.headers.set('X-OpenZEV-Session', pageSession)
  }

  // Serialize cookie writers across tabs. Hold the lock only during transport,
  // never across a 401 interceptor (which needs the same lock for refresh).
  if (config.sessionWrite) {
    const adapter = axios.getAdapter(config.adapter)
    config.adapter = request => withSessionLock(() => {
      if (url === refreshPath && config._epoch !== sessionEpoch) throw new axios.CanceledError()
      request.timeout = Math.min(request.timeout || writerTimeout, writerTimeout)
      request.adapter = adapter
      return adapter(request)
    })
  }
  return config
})

export const csrfPath = '/auth/csrf/'
const bootstrapTimeout = 10_000
export const sessionTimeout = writerTimeout
let csrfPromise: Promise<string> | null = null
let refreshPromise: Promise<void> | null = null
let sessionChange: Promise<unknown> | null = null
let requestVersion = 0
let signedInVersion: number | undefined
type AuthRequest = InternalAxiosRequestConfig & { _retry?: boolean; _sessionVersion?: string; _epoch?: number }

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

export async function postSession<T = unknown>(url: string, data?: object, phase: 'begin' | 'complete' = 'complete', context?: string) {
  const previous = sessionChange ?? refreshPromise
  const logout = url === '/auth/logout/'
  const version = sharedVersion()
  requestVersion++
  const change = (async () => {
    if (previous) await previous.catch(() => undefined)
    return withSessionLock(async () => {
      if (logout && version !== sharedVersion()) throw new AxiosError('Session changed before logout')
      const response = await api.post<T>(url, data, {
        sessionPost: true, timeout: sessionTimeout,
        headers: context ? { 'X-OpenZEV-Session': context } : undefined,
      })
      const challenge = (response.data as { mfa_required?: boolean } | undefined)?.mfa_required
      if (phase === 'complete' && !challenge) {
        bindPageSession(response.headers?.['x-openzev-session'])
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
  const epoch = sessionEpoch
  try {
    await withSessionLock(async () => {
      if (version !== currentVersion() || epoch !== sessionEpoch) throw new AxiosError('Session changed before refresh')
      await api.post(refreshPath, null, { timeout: sessionTimeout })
    })
  } catch (error) {
    // Fallback for browsers without Web Locks. A losing response never sets
    // cookies. Wait for the winning response before replaying any operation.
    if (!axios.isAxiosError(error) || error.response?.data?.code !== 'refresh_conflict') throw error
    for (const delay of [100, 300, 900]) {
      await new Promise(resolve => setTimeout(resolve, delay))
      if (epoch !== sessionEpoch) throw error
      // Do not recurse into this same refresh on a 401 from the check.
      const response = await api.get('/auth/me/sessions/activity/', {
        validateStatus: () => true, timeout: 5000,
      }).catch(() => null)
      if (epoch !== sessionEpoch) throw error
      if (response?.status === 200) return
      if (response?.status === 401 && response.data?.code === 'session_changed') {
        if (pageSession) endLocalSession('changed')
        throw error
      }
    }
    throw error
  }
}

api.interceptors.response.use(
  (response) => {
    if (response.config.sessionWrite === 'switch' && !response.data?.mfa_required) {
      // The following identity read must match the login we just completed,
      // including if another tab replaces the cookies before it reaches us.
      bindPageSession(response.headers['x-openzev-session'])
    }
    return response
  },
  async (error: AxiosError<{ code?: string }>) => {
    const status = error.response?.status
    const originalRequest = error.config as AuthRequest | undefined
    if (status !== 401 || !originalRequest || originalRequest._epoch !== sessionEpoch) throw error
    if (error.response?.data?.code === 'session_changed') {
      if (pageSession) endLocalSession('changed')
      throw error
    }
    if (originalRequest._sessionVersion !== currentVersion() || originalRequest.sessionPost ||
        originalRequest.url === csrfPath || originalRequest._retry || originalRequest.url?.includes('/auth/token/') ||
        originalRequest.url === '/auth/logout/') throw error

    originalRequest._retry = true
    if (!refreshPromise) {
      refreshPromise = refreshAccessToken(originalRequest._sessionVersion).finally(() => {
        if (originalRequest._epoch === sessionEpoch) refreshPromise = null
      })
    }

    try {
      await refreshPromise
    } catch (refreshError) {
      if (pageSession && sessionEpoch === originalRequest._epoch &&
          axios.isAxiosError(refreshError) && refreshError.response?.status === 401) endLocalSession()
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
    if (originalRequest.skipAuthReplay || originalRequest._epoch !== sessionEpoch || originalRequest._sessionVersion !== currentVersion()) throw error
    return api.request(originalRequest)
  },
)
