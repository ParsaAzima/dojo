import { redirect } from '@tanstack/react-router'
import { useAuthStore } from '@/stores/auth-store'
import type { Role } from './types'

export const permissions = {
  /** Staff accounts, audit trail and other administrator-only screens. */
  adminOnly: ['admin'] as Role[],
  /** Front-desk operations: members, sales, check-ins, payments, finances. */
  frontDesk: ['admin', 'receptionist'] as Role[],
  /** Scheduling and class management, plus trainer-facing reports. */
  management: ['admin', 'trainer'] as Role[],
  /** Every staff role can read the shared lists. */
  staff: ['admin', 'receptionist', 'trainer'] as Role[],
}

export function can(role: Role | undefined | null, allowed: Role[]): boolean {
  return role != null && allowed.includes(role)
}

/** Route guard: throws a redirect to the 403 page when the role is not allowed. */
export function requireRole(allowed: Role[]): void {
  const role = useAuthStore.getState().auth.user?.role
  if (!can(role, allowed)) {
    throw redirect({ to: '/403' })
  }
}
