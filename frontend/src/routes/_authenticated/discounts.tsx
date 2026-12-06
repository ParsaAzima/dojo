import { createFileRoute } from '@tanstack/react-router'
import { DiscountsPage } from '@/features/discounts'
import { permissions, requireRole } from '@/lib/permissions'

export const Route = createFileRoute('/_authenticated/discounts')({
  beforeLoad: () => requireRole(permissions.frontDesk),
  component: DiscountsPage,
})
