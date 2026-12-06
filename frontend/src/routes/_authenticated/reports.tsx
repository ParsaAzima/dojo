import { createFileRoute } from '@tanstack/react-router'
import { ReportsPage } from '@/features/reports'
import { permissions, requireRole } from '@/lib/permissions'

export const Route = createFileRoute('/_authenticated/reports')({
  beforeLoad: () => requireRole(permissions.frontDesk),
  component: ReportsPage,
})
