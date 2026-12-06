import { createFileRoute } from '@tanstack/react-router'
import { BranchesPage } from '@/features/branches'
import { permissions, requireRole } from '@/lib/permissions'

export const Route = createFileRoute('/_authenticated/branches')({
  beforeLoad: () => requireRole(permissions.staff),
  component: BranchesPage,
})
