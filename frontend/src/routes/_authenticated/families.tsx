import { createFileRoute } from '@tanstack/react-router'
import { FamiliesPage } from '@/features/families'
import { permissions, requireRole } from '@/lib/permissions'

export const Route = createFileRoute('/_authenticated/families')({
  beforeLoad: () => requireRole(permissions.staff),
  component: FamiliesPage,
})
