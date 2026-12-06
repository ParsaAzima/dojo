import { create } from 'zustand'
import { getCookie, removeCookie, setCookie } from '@/lib/cookies'
import type { Role } from '@/lib/types'

const ACCESS_TOKEN = 'dojo_access_token'
const REFRESH_TOKEN = 'dojo_refresh_token'
const USER = 'dojo_user'

export interface AuthUser {
  id: number
  email: string
  full_name: string
  role: Role
}

interface AuthState {
  auth: {
    user: AuthUser | null
    setUser: (user: AuthUser | null) => void
    accessToken: string
    refreshToken: string
    setAccessToken: (accessToken: string) => void
    setRefreshToken: (refreshToken: string) => void
    setSession: (accessToken: string, refreshToken: string) => void
    resetAccessToken: () => void
    reset: () => void
  }
}

function readCookie(name: string): string {
  const value = getCookie(name)
  if (!value) return ''
  try {
    return JSON.parse(value) as string
  } catch {
    return value
  }
}

function readUser(): AuthUser | null {
  const value = getCookie(USER)
  if (!value) return null
  try {
    const parsed = JSON.parse(decodeURIComponent(value)) as AuthUser
    return parsed && typeof parsed.id === 'number' ? parsed : null
  } catch {
    return null
  }
}

export const useAuthStore = create<AuthState>()((set) => ({
  auth: {
    user: readUser(),
    setUser: (user) => {
      if (user) setCookie(USER, encodeURIComponent(JSON.stringify(user)))
      else removeCookie(USER)
      set((state) => ({ ...state, auth: { ...state.auth, user } }))
    },
    accessToken: readCookie(ACCESS_TOKEN),
    refreshToken: readCookie(REFRESH_TOKEN),
    setAccessToken: (accessToken) => {
      setCookie(ACCESS_TOKEN, JSON.stringify(accessToken))
      set((state) => ({ ...state, auth: { ...state.auth, accessToken } }))
    },
    setRefreshToken: (refreshToken) => {
      setCookie(REFRESH_TOKEN, JSON.stringify(refreshToken))
      set((state) => ({ ...state, auth: { ...state.auth, refreshToken } }))
    },
    setSession: (accessToken, refreshToken) => {
      setCookie(ACCESS_TOKEN, JSON.stringify(accessToken))
      setCookie(REFRESH_TOKEN, JSON.stringify(refreshToken))
      set((state) => ({ ...state, auth: { ...state.auth, accessToken, refreshToken } }))
    },
    resetAccessToken: () => {
      removeCookie(ACCESS_TOKEN)
      set((state) => ({ ...state, auth: { ...state.auth, accessToken: '' } }))
    },
    reset: () => {
      removeCookie(ACCESS_TOKEN)
      removeCookie(REFRESH_TOKEN)
      removeCookie(USER)
      set((state) => ({
        ...state,
        auth: { ...state.auth, user: null, accessToken: '', refreshToken: '' },
      }))
    },
  },
}))
