import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { useAuthStore } from '@/stores/auth-store'
import type { AuthTokens } from './types'

export const api = axios.create({ baseURL: '/api/v1' })

api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().auth.accessToken
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

let refreshPromise: Promise<string | null> | null = null

async function refreshAccessToken(): Promise<string | null> {
  const { refreshToken, setSession, reset } = useAuthStore.getState().auth
  if (!refreshToken) return null
  try {
    const { data } = await axios.post<AuthTokens>('/api/v1/auth/refresh', {
      refresh_token: refreshToken,
    })
    setSession(data.access_token, data.refresh_token)
    return data.access_token
  } catch {
    reset()
    return null
  }
}

type RetriableConfig = InternalAxiosRequestConfig & { _retry?: boolean }

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as RetriableConfig | undefined
    const url = config?.url ?? ''
    const isAuthCall = url.includes('/auth/login') || url.includes('/auth/refresh')

    if (error.response?.status === 401 && config && !config._retry && !isAuthCall) {
      config._retry = true
      refreshPromise ??= refreshAccessToken().finally(() => {
        refreshPromise = null
      })
      const token = await refreshPromise
      if (token) {
        config.headers.Authorization = `Bearer ${token}`
        return api.request(config)
      }
    }

    return Promise.reject(error)
  }
)

interface ApiErrorBody {
  detail?: unknown
  error?: { code?: string; message?: string }
}

export function apiErrorMessage(error: unknown): string {
  if (error instanceof AxiosError) {
    const body = error.response?.data as ApiErrorBody | undefined
    const message = body?.error?.message
    if (typeof message === 'string' && message.length > 0) return message
    if (typeof body?.detail === 'string') return body.detail
    if (error.code === 'ERR_NETWORK') return 'Cannot reach the API server'
  }
  if (error instanceof Error) return error.message
  return 'Something went wrong'
}

export async function downloadFile(path: string, filename: string): Promise<void> {
  const response = await api.get(path, { responseType: 'blob' })
  const url = URL.createObjectURL(response.data as Blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

export function todayISO(): string {
  return new Date().toISOString().slice(0, 10)
}

export function monthStartISO(): string {
  const now = new Date()
  return new Date(now.getFullYear(), now.getMonth(), 1).toISOString().slice(0, 10)
}
