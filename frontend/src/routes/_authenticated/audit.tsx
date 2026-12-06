import { createFileRoute } from '@tanstack/react-router'
import { AuditPage } from '@/features/audit'
import { permissions, requireRole } from '@/lib/permissions'

export const Route = createFileRoute('/_authenticated/audit')({
  beforeLoad: () => requireRole(permissions.adminOnly),
  component: AuditPage,
})
