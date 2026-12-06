import { createFileRoute } from '@tanstack/react-router'
import { PaymentsPage } from '@/features/payments'
import { permissions, requireRole } from '@/lib/permissions'

export const Route = createFileRoute('/_authenticated/payments')({
  beforeLoad: () => requireRole(permissions.frontDesk),
  component: PaymentsPage,
})
