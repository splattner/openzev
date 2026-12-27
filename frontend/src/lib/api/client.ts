import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'
import i18next from 'i18next'

declare module 'axios' {
  interface AxiosRequestConfig {
    skipAuthReplay?: boolean
  }
}

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

export const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
})

// Request-localized messages, including invitations, follow the selected app language.
api.interceptors.request.use((config) => {
  if (i18next.language && !config.headers.has('Accept-Language')) {
    config.headers.set('Accept-Language', i18next.language)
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
