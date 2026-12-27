import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import i18next from 'i18next'
import type { CsrfToken } from '../../types/api'

declare module 'axios' {
  interface AxiosRequestConfig {
    skipAuthReplay?: boolean
    signIn?: boolean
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

const csrfPath = '/auth/csrf/'
let csrfPromise: Promise<string> | null = null

function bootstrapCsrf(): Promise<string> {
  // Share only the in-flight GET. Sign-in rotates the secret, including
  // when another tab signs in, so never cache a resolved token.
  csrfPromise ??= api.get<CsrfToken>(csrfPath, { withXSRFToken: false })
    .then(({ data }) => {
      if (typeof data?.csrfToken !== 'string' || !data.csrfToken) throw new Error('Missing CSRF token')
      return data.csrfToken
    })
    .finally(() => { csrfPromise = null })
  return csrfPromise
}

api.interceptors.request.use(async (config) => {
  if (typeof window === 'undefined' || !config.method || ['get', 'head', 'options'].includes(config.method)) return config

  const base = new URL(API_BASE_URL, window.location.href)
  const target = new URL(api.getUri({ baseURL: config.baseURL, url: config.url }), window.location.href)
  if (target.origin !== base.origin) {
    if (config.signIn) throw new Error('Unexpected sign-in origin')
    return config
  }
  // Same-origin writes already use Axios's live cookie lookup. A trusted
  // frontend on another origin can read the masked response with CORS.
  if (config.signIn || base.origin !== window.location.origin) {
    config.withXSRFToken = false
    config.headers.set('X-CSRFToken', await bootstrapCsrf())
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
      originalRequest.signIn ||
      originalRequest.url === csrfPath ||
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
