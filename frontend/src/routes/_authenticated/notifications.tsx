import { createFileRoute } from '@tanstack/react-router'
import { NotificationsPage } from '@/features/notifications'
import { permissions, requireRole } from '@/lib/permissions'

export const Route = createFileRoute('/_authenticated/notifications')({
  beforeLoad: () => requireRole(permissions.frontDesk),
  component: NotificationsPage,
})
