import { createFileRoute } from '@tanstack/react-router'
import { StaffPage } from '@/features/staff'
import { permissions, requireRole } from '@/lib/permissions'

export const Route = createFileRoute('/_authenticated/staff')({
  beforeLoad: () => requireRole(permissions.adminOnly),
  component: StaffPage,
})
