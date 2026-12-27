import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import i18next from 'i18next'

declare module 'axios' {
  interface AxiosRequestConfig {
    skipAuthReplay?: boolean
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

// Login can set the cookie after this module loaded. Prefer the host-only
// secret even if a legacy cookie is still present during the upgrade.
api.interceptors.request.use(config => {
  if (!apiUrl || config.withXSRFToken === false) return config
  config.xsrfCookieName = /(?:^|;[ \t]*)__Host-csrftoken=/.test(document.cookie) ? '__Host-csrftoken' : 'csrftoken'
  // Cookies are shared across ports. Opt in only for the configured API
  // on this same scheme and hostname, never an arbitrary absolute URL.
  if (sameHost && apiUrl.origin !== location.origin) {
    const target = new URL(api.getUri({ baseURL: config.baseURL, url: config.url }), window.location.href)
    config.withXSRFToken = target.origin === apiUrl.origin
  }
  return config
})

let refreshPromise: Promise<void> | null = null
type AuthRequest = InternalAxiosRequestConfig & { _retry?: boolean }

async function refreshAccessToken(): Promise<void> {
  await api.post('/auth/token/refresh/', null)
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
      originalRequest.url?.includes('/auth/token/')
    ) {
      throw error
    }

    originalRequest._retry = true

    if (!refreshPromise) {
      refreshPromise = refreshAccessToken().finally(() => {
        refreshPromise = null
      })
    }

    try {
      await refreshPromise
    } catch {
      throw error
    }

    // Single-attempt requests only refresh credentials for subsequent calls.
    if (originalRequest.skipAuthReplay) throw error
    return api.request(originalRequest)
  },
)
